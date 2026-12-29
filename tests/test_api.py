import tempfile
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from forgehq.api import create_app
from forgehq.engine import Engine


class ApiTest(unittest.TestCase):
    token = "local-synthetic-api-test-token-000"

    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.database = Path(directory) / "test.sqlite3"
        self.auth = {"Authorization": f"Bearer {self.token}"}
        self.client = self.enterContext(self.new_client())

    def new_client(self):
        return TestClient(create_app(self.database, self.token), base_url="http://127.0.0.1")

    def create(self, name="Synthetic project", key=None, client=None, **fields):
        return (client or self.client).post(
            "/projects",
            json={"name": name, "goal": "Local simulation", **fields},
            headers={**self.auth, "Idempotency-Key": key or uuid.uuid4().hex},
        )

    def change(self, method, path, previous, body=None, key=None):
        options = {"json": body} if body is not None else {}
        return self.client.request(
            method, path,
            headers={
                **self.auth, "Idempotency-Key": key or uuid.uuid4().hex,
                "If-Match": previous.headers["etag"],
            },
            **options,
        )

    def socket(self, project_id, after=0, *, client=None, headers=None, subprotocols=None):
        return (client or self.client).websocket_connect(
            f"ws://127.0.0.1/events?project_id={project_id}&after={after}",
            headers=self.auth if headers is None else headers,
            subprotocols=subprotocols,
        )

    def test_offline_workflow_and_shared_quota_scope(self):
        project = self.create()
        path = "/projects/" + project.json()["project_id"]
        manager = project.json()["manager_id"]
        other = self.create("Other project")
        other_id = other.json()["project_id"]
        projects = self.client.get("/projects", headers=self.auth)
        self.assertEqual(len(projects.json()["projects"]), 2)
        quota = self.change("PUT", path + "/quotas/openai", project, {"remaining": 2})
        self.assertEqual(quota.status_code, 200, quota.text)
        bad = self.change("POST", path + "/tasks", quota, {
            "title": "Forbidden", "capability": "plan", "preferred": other.json()["manager_id"],
        })
        self.assertEqual(bad.status_code, 409)
        task = self.change("POST", path + "/tasks", quota, {
            "title": "Plan", "capability": "plan", "preferred": manager,
        })
        self.assertEqual(task.status_code, 201, task.text)
        task_path = f'{path}/tasks/{task.json()["task_id"]}'
        dispatch = self.change("POST", path + "/start", task)
        packet = dispatch.json()["dispatch"]
        self.assertTrue(packet["simulation"])
        usage = self.client.get(f"/accounts/usage?project_id={other_id}", headers=self.auth)
        self.assertEqual(usage.json()["quotas"][0]["remaining"], 1)
        self.assertEqual(
            self.change("PUT", f"/projects/{other_id}/pause", other, {"paused": True}).status_code,
            412,
        )
        stale = self.change("POST", task_path + "/result", dispatch, {
            "attempt": uuid.uuid4().hex, "result": "stale",
        })
        self.assertEqual(stale.status_code, 409)
        result = self.change("POST", task_path + "/result", dispatch, {
            "attempt": packet["attempt"], "result": "synthetic output marker",
        })
        self.assertEqual(result.json()["state"], "reviewing")
        review = self.change("POST", task_path + "/accept", result)
        state = self.client.get(path + "/state", headers=self.auth)
        self.assertEqual(state.json()["tasks"][0]["state"], "completed")
        self.assertEqual(review.headers["etag"], state.headers["etag"])
        self.assertNotIn("events", state.json())
        self.assertEqual(state.json()["cursor"], review.json()["cursor"])

    def test_idempotency_survives_restart_and_versions_are_enforced(self):
        key = uuid.uuid4().hex
        created = self.create(key=key)
        path = "/projects/" + created.json()["project_id"]
        mutation_key = uuid.uuid4().hex
        updated = self.change("PUT", path + "/pause", created, {"paused": True}, key=mutation_key)
        retry = self.change("PUT", path + "/pause", created, {"paused": True}, key=mutation_key)
        self.assertEqual(retry.json(), updated.json())
        conflict = self.change("PUT", path + "/pause", created, {"paused": False}, key=mutation_key)
        self.assertEqual(conflict.status_code, 409)
        stale = self.change("PUT", path + "/pause", created, {"paused": False})
        self.assertEqual(stale.status_code, 412)
        self.assertEqual(stale.headers["etag"], updated.headers["etag"])
        missing_version = self.client.put(
            path + "/pause", json={"paused": False},
            headers={**self.auth, "Idempotency-Key": uuid.uuid4().hex},
        )
        self.assertEqual(missing_version.status_code, 428)
        with self.new_client() as restarted:
            self.assertEqual(self.create(key=key, client=restarted).json(), created.json())

    def test_replay_live_tail_and_resume_after_restart(self):
        project = self.create("private project title")
        project_id = project.json()["project_id"]
        self.create("Interleaved other project")
        path = f"/projects/{project_id}"
        paused = self.change("PUT", path + "/pause", project, {"paused": True})
        with self.socket(project_id) as stream:
            replay = [stream.receive_json() for _ in range(3)]
            self.assertEqual([event["type"] for event in replay], [
                "employee.hired", "project.created", "project.paused",
            ])
            self.assertTrue(all(event["project_id"] == project_id for event in replay))
            self.assertNotIn("private project title", str(replay))
            self.assertEqual(replay[-1]["sequence"], paused.json()["cursor"])
            resumed = self.change("PUT", path + "/pause", paused, {"paused": False})
            tail = stream.receive_json()
            self.assertEqual(tail["type"], "project.resumed")
            self.assertEqual(tail["sequence"], resumed.json()["cursor"])
        with self.new_client() as restarted, self.socket(
            project_id, replay[-1]["sequence"], client=restarted,
        ) as stream:
            self.assertEqual(stream.receive_json(), tail)

    def test_unknown_cursor_requests_snapshot_and_scope_is_enforced(self):
        project = self.create()
        other = self.create("Other")
        project_id = project.json()["project_id"]
        with self.socket(project_id, other.json()["cursor"]) as stream:
            self.assertEqual(stream.receive_json(), {
                "type": "stream.resync_required",
                "project_id": project_id,
                "cursor": project.json()["cursor"],
            })
            with self.assertRaises(WebSocketDisconnect):
                stream.receive_json()
        with self.assertRaises(WebSocketDisconnect), self.socket(uuid.uuid4().hex):
            self.fail("Unknown project was accepted")

    def test_replay_crosses_batch_boundaries_in_order(self):
        project_id = self.create().json()["project_id"]
        with closing(Engine(self.database)) as engine, engine.tx():
            for _ in range(105):
                engine.event(project_id, "project.paused", secret="omit from stream")
            expected = engine.event_cursor(project_id)
        with self.socket(project_id) as stream:
            events = [stream.receive_json() for _ in range(107)]
        sequences = [event["sequence"] for event in events]
        self.assertEqual(sequences, sorted(set(sequences)))
        self.assertEqual(sequences[-1], expected)
        self.assertTrue(all("secret" not in event["redacted_payload"] for event in events))

    def test_concurrent_retries_create_one_project(self):
        key = uuid.uuid4().hex
        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(lambda _: self.create(key=key), range(2)))
        self.assertEqual([response.status_code for response in responses], [201, 201])
        self.assertEqual(responses[0].json(), responses[1].json())
        with closing(Engine(self.database)) as engine:
            self.assertEqual(engine.db.execute("SELECT count(*) FROM projects").fetchone()[0], 1)

    def test_authentication_and_strict_input(self):
        created = self.create()
        project_id = created.json()["project_id"]
        path = f"/projects/{project_id}"
        self.assertEqual(self.client.get(path + "/state").status_code, 401)
        self.assertEqual(self.create(mode="live").status_code, 422)
        self.assertEqual(self.change("PUT", path + "/pause", created, {"paused": "false"}).status_code, 422)
        self.assertEqual(self.client.get(path + "/state", headers={**self.auth, "Host": "remote.invalid"}).status_code, 400)
        for headers in ({}, {**self.auth, "Origin": "http://remote.invalid"}):
            with self.assertRaises(WebSocketDisconnect), self.socket(project_id, headers=headers):
                self.fail("Unauthorized stream was accepted")
        with self.socket(
            project_id, headers={"Origin": "http://127.0.0.1"},
            subprotocols=["forgehq.v1", f"bearer.{self.token}"],
        ) as stream:
            self.assertEqual(stream.accepted_subprotocol, "forgehq.v1")
            self.assertEqual(stream.receive_json()["project_id"], project_id)

    def test_dashboard_and_office_art_are_served_locally(self):
        dashboard = self.client.get("/")
        self.assertEqual(dashboard.status_code, 200)
        self.assertIn("/dashboard/dashboard.mjs", dashboard.text)
        self.assertEqual(self.client.get("/dashboard/dashboard.mjs").status_code, 200)
        for asset in ("office", "chatgpt", "gemini", "antigravity", "codex", "claude", "qwen"):
            art = self.client.get("/office-art/" + asset)
            self.assertEqual(art.status_code, 200)
            self.assertTrue(art.content.startswith(b"\x89PNG\r\n\x1a\n"))
        for model in ("desk", "floor", "employee"):
            asset = self.client.get("/office-model/" + model)
            self.assertEqual(asset.status_code, 200)
            self.assertEqual(asset.headers["content-type"], "model/gltf-binary")
            self.assertTrue(asset.content.startswith(b"glTF\x02\x00\x00\x00"))
