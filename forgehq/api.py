"""Loopback API for the offline scheduler and its durable event log."""

import argparse
import asyncio
import hashlib
import json
import os
import secrets
import sqlite3
import threading
import webbrowser
from contextlib import asynccontextmanager, closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Callable, Literal

from fastapi import (
    APIRouter, Depends, FastAPI, HTTPException, Query, Request, WebSocket,
    WebSocketDisconnect,
)
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.staticfiles import StaticFiles

from .engine import Engine, PolicyError, make_json

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Detail = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
Identifier = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]
Cursor = Annotated[int, Query(ge=0, le=2**63 - 1)]
Provider = Literal["ChatGPT", "Gemini", "Antigravity", "Codex", "Claude", "Qwen"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class ProjectInput(Input):
    name: Text
    goal: Detail
    manager_provider: Provider = "ChatGPT"


class EmployeeInput(Input):
    name: Text
    provider: Provider
    role: Text
    manager: Identifier | None = None
    capabilities: list[Text] | None = Field(default=None, min_length=1, max_length=12)


class TaskInput(Input):
    title: Text
    capability: Text
    preferred: Identifier
    dependencies: list[Identifier] = Field(default_factory=list, max_length=100)
    fallbacks: list[Identifier] = Field(default_factory=list, max_length=24)
    criteria: Detail = "Owner reviews result"
    folder: Text | None = None
    file: Detail | None = None
    model: Text | None = None
    test_command: list[Annotated[str, StringConstraints(max_length=1000)]] | None = None
    test_image: Text | None = None


class QuotaInput(Input):
    remaining: int | None = Field(ge=0, le=2**63 - 1)


class ResultInput(Input):
    attempt: Identifier
    result: str = Field(max_length=20000)
    outcome: Literal["completed", "failed", "quota_exhausted"] = "completed"


class FallbackInput(Input):
    employee: Identifier


class PauseInput(Input):
    paused: bool


EVENT_PAYLOAD_FIELDS = {
    "project.created": ("manager",),
    "employee.hired": ("employee", "provider"),
    "quota.changed": ("group", "remaining"),
    "quota.exhausted": ("group",),
    "task.queued": ("preferred", "fallbacks"),
    "task.started": ("employee",),
    "task.handoff": ("employee", "previous"),
    "approval.granted": ("employee",),
}


def event_envelope(row: sqlite3.Row) -> dict:
    payload = json.loads(row["payload"])
    fields = EVENT_PAYLOAD_FIELDS.get(row["kind"], ())
    return {
        "event_id": f'{row["project"]}:{row["seq"]}',
        "project_id": row["project"],
        "sequence": row["seq"],
        "timestamp_utc": datetime.fromtimestamp(row["at"], timezone.utc).isoformat(),
        "type": row["kind"],
        "actor_id": None,
        "task_id": row["task"],
        "payload_version": 1,
        "redacted_payload": {
            **{key: payload[key] for key in fields if key in payload}, "simulation": not row["kind"].startswith("coding.")
        },
    }


def create_app(database: str | Path, token: str) -> FastAPI:
    if len(token) < 32 or not token.isascii() or not all(c.isalnum() or c in "-_" for c in token):
        raise ValueError("Use a generated URL-safe local session token (at least 32 characters)")
    database = Path(database).resolve()

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        with closing(Engine(database)) as engine:
            engine.db.execute("""
                CREATE TABLE IF NOT EXISTS api_requests (
                    idempotency_key TEXT PRIMARY KEY,
                    fingerprint TEXT NOT NULL,
                    response TEXT NOT NULL
                )
            """)
        yield

    app = FastAPI(title="ForgeHQ Local Simulation", lifespan=lifespan, docs_url=None, redoc_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
    dashboard = Path(__file__).with_name("dashboard")
    root = Path(__file__).resolve().parent.parent
    assets = root / "assets"
    previews = assets / "previews"
    app.mount("/dashboard", StaticFiles(directory=dashboard), name="dashboard")
    three = root / "node_modules" / "three"
    if (three / "build").is_dir() and (three / "examples/jsm").is_dir():
        app.mount("/office-three/build", StaticFiles(directory=three / "build"), name="three-build")
        app.mount("/office-three/addons", StaticFiles(directory=three / "examples/jsm"), name="three-addons")

    @app.get("/", include_in_schema=False)
    def dashboard_page():
        return FileResponse(dashboard / "index.html", headers={"Cache-Control": "no-store"})

    @app.get("/office-art/{asset}", include_in_schema=False)
    def office_art(asset: Literal["office", "chatgpt", "gemini", "antigravity", "codex", "claude", "qwen"]):
        filename = "desk_employee.png" if asset == "office" else f"char_{asset}_idle.png"
        path = previews / filename
        if asset in {"gemini", "claude"} and not path.is_file():
            path = previews / "char_generic_idle.png"
        return FileResponse(path, media_type="image/png")

    layout_path = Path(__file__).with_name("office-layout.json")
    layout = json.loads(layout_path.read_text(encoding="utf-8"))
    models = {
        "floor": assets / "flooring/floor_wood.glb",
        "desk": assets / "furniture/desk_employee.glb",
        "employee": assets / "characters/generic/char_generic.glb",
    }
    if layout:
        required = {item["asset_id"] for item in layout["objects"]}
        required.update("floor_" + zone["floor"] for zone in layout["zones"])
        for folder in ("furniture", "equipment", "flooring", "building", "decorations", "characters", "accessories"):
            for path in (assets / folder).rglob("*.glb"):
                if path.stem in required and path.resolve().is_relative_to(assets.resolve()):
                    models[path.stem] = path

    @app.get("/office-layout", include_in_schema=False)
    def office_layout():
        return {"layout": layout, "models": sorted(models)}

    @app.get("/office-model/{model}", include_in_schema=False)
    def office_model(model: str):
        if model not in models:
            raise HTTPException(404, "Unknown office model")
        return FileResponse(models[model], media_type="model/gltf-binary")

    bearer = HTTPBearer(auto_error=False)

    def authorize(
        credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    ) -> None:
        if credentials is None or not secrets.compare_digest(credentials.credentials.encode(), token.encode()):
            raise HTTPException(401, "Local session required", headers={"WWW-Authenticate": "Bearer"})

    router = APIRouter(dependencies=[Depends(authorize)])
    from .coding import CodingCancelled, CodingService, adapter_label
    coding = CodingService(database)
    with closing(sqlite3.connect(database)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS task_coding (task TEXT PRIMARY KEY, folder TEXT, file TEXT, model TEXT, review TEXT, attempt TEXT)")
        db.execute('CREATE TABLE IF NOT EXISTS coding_test_config (task TEXT PRIMARY KEY, command TEXT, image TEXT)')
        columns = {row[1] for row in db.execute('PRAGMA table_info(coding_test_config)').fetchall()}
        if 'image' not in columns:
            db.execute('ALTER TABLE coding_test_config ADD COLUMN image TEXT')
        db.execute('CREATE TABLE IF NOT EXISTS coding_test_results (review TEXT PRIMARY KEY, result TEXT)')
    jobs = set()
    jobs_lock = threading.Lock()

    def run_coding(dispatch):
        task = dispatch['task']
        attempt = dispatch['attempt']
        token = coding.register_attempt(attempt)
        selected_model = ''
        try:
            with coding.active_token(token):
                token.check()
                with closing(Engine(database, initialize=False)) as engine:
                    config = engine.db.execute('SELECT * FROM task_coding WHERE task=?', (task,)).fetchone()
                    if not config:
                        return
                selected_model = config['model']
                review = coding.propose(config['folder'], config['file'], dispatch['title'] + '\n' + dispatch['criteria'], selected_model)
                if not review.get('id'):
                    raise ValueError(review.get('summary') or 'Adapter returned no file changes')
                token.check()
                with closing(sqlite3.connect(database)) as db:
                    test_config = db.execute('SELECT command, image FROM coding_test_config WHERE task=?', (task,)).fetchone()
                if test_config:
                    from .project_tests import run_tests
                    try:
                        kwargs = {'cancel_event': token.event}
                        if test_config[1]:
                            kwargs['image'] = test_config[1]
                        test_result = run_tests(database, review['id'], json.loads(test_config[0]), **kwargs)
                    except Exception as error:
                        test_result = {'status': 'unavailable', 'output': str(error)}
                    token.check()
                    with closing(sqlite3.connect(database)) as db, db:
                        db.execute('INSERT OR REPLACE INTO coding_test_results VALUES(?,?)', (review['id'], json.dumps(test_result)))
                token.check()
                with closing(Engine(database, initialize=False)) as engine, engine.tx():
                    engine.apply_result(dispatch['project'], task, attempt, 'Local coding proposal ready for approval')
                    engine.db.execute('UPDATE task_coding SET review=?,attempt=? WHERE task=?', (review['id'], attempt, task))
                    engine.event(dispatch['project'], 'coding.reviewing', task, simulation=False)
        except CodingCancelled:
            return
        except Exception:
            if token.is_set:
                return
            with closing(Engine(database, initialize=False)) as engine:
                try:
                    engine.apply_result(dispatch['project'], task, attempt, f'Coding failed or was interrupted. Check {adapter_label(selected_model)} and the selected project folder.', outcome='failed')
                except PolicyError:
                    pass
        finally:
            coding.finish_attempt(attempt)
            with jobs_lock:
                jobs.discard(attempt)


    class CodingInput(BaseModel):
        folder: str
        name: str = ''
        instruction: str
        model: str

    class ProposalTestInput(Input):
        command: list[Annotated[str, StringConstraints(max_length=1000)]] = Field(min_length=1, max_length=30)
        image: Text | None = None

    with closing(sqlite3.connect(database)) as db, db:
        db.execute('CREATE TABLE IF NOT EXISTS proposal_test_runs (id INTEGER PRIMARY KEY AUTOINCREMENT, review TEXT, result TEXT, at TEXT DEFAULT CURRENT_TIMESTAMP)')

    def proposal_files(db: sqlite3.Connection, review_id: str, fallback_row) -> list[dict]:
        rows = db.execute('SELECT name,before,after FROM coding_files WHERE review=? ORDER BY name', (review_id,)).fetchall()
        if not rows:
            rows = [fallback_row]
        return [
            {'name': name, 'operation': 'create' if before is None else 'delete' if after is None else 'edit'}
            for name, before, after in rows
        ]

    @router.get('/coding/test-images')
    def coding_test_images():
        from .project_tests import list_local_images
        return list_local_images()

    @router.get('/coding/proposals')
    def list_proposals():
        with closing(sqlite3.connect(database)) as db:
            rows = db.execute(
                """
                SELECT r.id, r.folder, r.name, r.before, r.after, r.status
                FROM coding_reviews r
                WHERE NOT EXISTS (SELECT 1 FROM task_coding tc WHERE tc.review = r.id)
                ORDER BY r.rowid DESC
                LIMIT 50
                """
            ).fetchall()
            items = []
            for review_id, folder, name, before, after, status in rows:
                runs = db.execute(
                    'SELECT result FROM proposal_test_runs WHERE review=? ORDER BY id DESC',
                    (review_id,),
                ).fetchall()
                last_status = json.loads(runs[0][0]).get('status') if runs else None
                items.append({
                    'id': review_id,
                    'folder': folder,
                    'status': status,
                    'files': proposal_files(db, review_id, (name, before, after)),
                    'interrupted': coding.interrupted(review_id, db),
                    'test_count': len(runs),
                    'last_test_status': last_status,
                })
            return items

    @router.get('/coding/proposals/{review_id}')
    def get_proposal(review_id: Identifier):
        with closing(sqlite3.connect(database)) as db:
            row = db.execute(
                'SELECT id, folder, name, before, after, status FROM coding_reviews WHERE id=?',
                (review_id,),
            ).fetchone()
            if not row:
                raise HTTPException(404, 'Proposal not found')
            _, folder, name, before, after, status = row
            office_task = bool(db.execute('SELECT 1 FROM task_coding WHERE review=?', (review_id,)).fetchone())
            if office_task:
                saved = db.execute('SELECT result FROM coding_test_results WHERE review=?', (review_id,)).fetchone()
                tests = [json.loads(saved[0])] if saved else []
            else:
                runs = db.execute(
                    'SELECT id, result, at FROM proposal_test_runs WHERE review=? ORDER BY id DESC LIMIT 20',
                    (review_id,),
                ).fetchall()
                tests = [dict(run_id=run_id, at=at, **json.loads(result)) for run_id, result, at in runs]
            return {
                'id': review_id,
                'folder': folder,
                'status': status,
                'diff': coding.diff(review_id, db),
                'files': proposal_files(db, review_id, (name, before, after)),
                'interrupted': coding.interrupted(review_id, db),
                'office_task': office_task,
                'tests': tests,
                'simulation': False,
            }

    @router.post('/coding/proposals/{review_id}/tests')
    def test_proposal(review_id: Identifier, body: ProposalTestInput):
        from .project_tests import run_tests, validate_command, validate_image
        try:
            validate_command(body.command)
            selected_image = validate_image(body.image)
        except ValueError as error:
            raise HTTPException(400, str(error)) from error
        with coding.lock:
            with closing(sqlite3.connect(database)) as db:
                row = db.execute('SELECT status FROM coding_reviews WHERE id=?', (review_id,)).fetchone()
                if not row:
                    raise HTTPException(404, 'Proposal not found')
                if row[0] != 'pending' or coding.interrupted(review_id):
                    raise HTTPException(409, 'Tests require a pending proposal without interrupted changes')
                if db.execute('SELECT 1 FROM task_coding WHERE review=?', (review_id,)).fetchone():
                    raise HTTPException(409, 'Office task tests are managed by the scheduler')
            try:
                result = run_tests(database, review_id, body.command, image=selected_image)
            except ValueError as error:
                raise HTTPException(409, str(error)) from error
        with closing(sqlite3.connect(database)) as db, db:
            cursor = db.execute('INSERT INTO proposal_test_runs(review,result) VALUES(?,?)', (review_id, json.dumps(result)))
            result['run_id'] = cursor.lastrowid
        return result

    @router.get('/coding/proposals/{review_id}/tests')
    def proposal_test_history(review_id: Identifier):
        with closing(sqlite3.connect(database)) as db:
            if not db.execute('SELECT 1 FROM coding_reviews WHERE id=?', (review_id,)).fetchone():
                raise HTTPException(404, 'Proposal not found')
            rows = db.execute('SELECT id,result,at FROM proposal_test_runs WHERE review=? ORDER BY id DESC LIMIT 20', (review_id,)).fetchall()
            return [dict(run_id=row[0], at=row[2], **json.loads(row[1])) for row in rows]

    class CodingDecision(BaseModel):
        approve: bool

    class WorkspaceInput(Input):
        name: Text
        folder: Detail
        adapter: Literal['ollama', 'codex', 'antigravity'] = 'ollama'
        model: Text | None = None

    with closing(sqlite3.connect(database)) as db, db:
        db.execute('CREATE TABLE IF NOT EXISTS coding_workspaces (folder TEXT PRIMARY KEY, name TEXT, adapter TEXT, model TEXT)')

    @router.get('/coding/workspaces')
    def list_workspaces():
        with closing(sqlite3.connect(database)) as db:
            db.row_factory = sqlite3.Row
            return [dict(row) for row in db.execute('SELECT * FROM coding_workspaces ORDER BY name COLLATE NOCASE')]

    @router.post('/coding/workspaces')
    def save_workspace(body: WorkspaceInput):
        folder = Path(body.folder)
        if not folder.is_absolute() or not folder.is_dir():
            raise HTTPException(400, 'Choose an existing absolute project folder')
        folder = str(folder.resolve())
        with closing(sqlite3.connect(database)) as db, db:
            db.execute('INSERT INTO coding_workspaces VALUES(?,?,?,?) ON CONFLICT(folder) DO UPDATE SET name=excluded.name,adapter=excluded.adapter,model=excluded.model', (folder, body.name, body.adapter, body.model or ''))
        return {'folder': folder, 'name': body.name, 'adapter': body.adapter, 'model': body.model or ''}

    @app.get('/coding')
    def coding_page():
        return RedirectResponse('/#project-work', status_code=307)

    from .studio_jobs import StudioJobs
    studio_jobs = StudioJobs(coding)

    class FolderInput(Input):
        folder: Detail

    @router.post('/coding/files')
    def coding_files(body: FolderInput):
        from .coding import scan_project
        try:
            scan = scan_project(body.folder, preview_only=True)
            return {'files': scan['tree'], 'truncated': scan['truncated']}
        except (ValueError, OSError) as error:
            raise HTTPException(400, str(error)) from error

    @router.post('/coding/jobs', status_code=202)
    def start_studio_job(body: CodingInput):
        try:
            return studio_jobs.start(body)
        except ValueError as error:
            raise HTTPException(409, str(error)) from error

    @router.get('/coding/jobs')
    def studio_activity():
        return studio_jobs.activity()

    @router.get('/coding/jobs/{job_id}')
    def studio_job(job_id: str):
        try:
            return studio_jobs.get(job_id)
        except KeyError as error:
            raise HTTPException(404, 'Job not found') from error

    @router.post('/coding/proposals')
    def coding_proposal(body: CodingInput):
        try:
            return coding.propose(body.folder, body.name, body.instruction, body.model)
        except Exception as error:
            label = adapter_label(body.model)
            message = f'Could not generate proposal with {label}. Check the project folder, instruction, and adapter setup. {error}'
            print(f'[ForgeHQ coding error] {message}', flush=True)
            raise HTTPException(400, message) from error

    @router.post('/coding/proposals/{review_id}')
    def coding_decision(review_id: str, body: CodingDecision):
        try:
            with closing(sqlite3.connect(database)) as db:
                if db.execute('SELECT 1 FROM task_coding WHERE review=?', (review_id,)).fetchone():
                    raise ValueError('Review this proposal from its office task')
            return coding.decide(review_id, body.approve)
        except ValueError as error:
            raise HTTPException(409, str(error)) from error

    @router.get('/coding/recovery')
    def recovery_list():
        with closing(sqlite3.connect(database)) as db:
            rows = db.execute("SELECT id FROM coding_reviews WHERE status='pending'").fetchall()
            return [{'id': row[0], 'diff': coding.diff(row[0])} for row in rows if coding.interrupted(row[0])]

    @router.post('/coding/proposals/{review_id}/recover')
    def recover_proposal(review_id: str, body: CodingDecision):
        with closing(sqlite3.connect(database)) as db:
            if db.execute('SELECT 1 FROM task_coding WHERE review=?', (review_id,)).fetchone():
                raise HTTPException(409, 'Recover this proposal from its office task')
        try:
            return coding.recover(review_id, 'finish' if body.approve else 'restore')
        except ValueError as error:
            raise HTTPException(409, str(error)) from error

    def require_project(engine: Engine, project_id: str) -> None:
        try:
            engine.project(project_id)
        except PolicyError as exc:
            raise HTTPException(404, "Project not found") from exc

    def snapshot(engine: Engine, project_id: str) -> dict:
        state = engine.snapshot(project_id, include_events=False)
        for task in state['tasks']:
            config = engine.db.execute('SELECT * FROM task_coding WHERE task=?', (task['id'],)).fetchone()
            if config:
                task['coding'] = dict(config)
                test_config = engine.db.execute('SELECT command, image FROM coding_test_config WHERE task=?', (task['id'],)).fetchone()
                if test_config:
                    task['coding']['test_command'] = json.loads(test_config[0])
                    if test_config[1]:
                        task['coding']['test_image'] = test_config[1]
                if config['review']:
                    task['diff'] = coding.diff(config['review'], engine.db)
                    task['recovery'] = coding.interrupted(config['review'], engine.db)
                    result = engine.db.execute('SELECT result FROM coding_test_results WHERE review=?', (config['review'],)).fetchone()
                    task['tests'] = json.loads(result[0]) if result else ({'status': 'pending'} if test_config else {'status': 'not requested'})
        state["cursor"] = engine.event_cursor(project_id)
        return state

    def mutate(
        request: Request,
        action: Callable[[Engine], dict],
        *,
        project_id: str | None = None,
        body: Input | None = None,
        status: int = 200,
    ) -> JSONResponse:
        key = request.headers.get("Idempotency-Key", "")
        if not 1 <= len(key) <= 128 or not key.isascii() or not key.isprintable() or key != key.strip():
            raise HTTPException(400, "Supply an Idempotency-Key of 1 to 128 visible ASCII characters")
        version = request.headers.get("If-Match")
        fingerprint = hashlib.sha256(make_json([
            request.method, request.url.path, version,
            body.model_dump(mode="json") if body is not None else None,
        ]).encode()).hexdigest()
        with closing(Engine(database, initialize=False)) as engine, engine.tx():
            saved = engine.db.execute(
                "SELECT fingerprint, response FROM api_requests WHERE idempotency_key=?", (key,)
            ).fetchone()
            if saved is not None:
                if saved["fingerprint"] != fingerprint:
                    raise HTTPException(409, "Idempotency-Key already used for another request")
                result = json.loads(saved["response"])
            else:
                if project_id is not None:
                    require_project(engine, project_id)
                    current = f'"{engine.event_cursor(project_id)}"'
                    if version is None:
                        raise HTTPException(428, "Supply the project ETag in If-Match")
                    if version != current:
                        raise HTTPException(412, "Project changed", headers={"ETag": current})
                result = action(engine)
                changed_project = project_id or result["project_id"]
                result.update(simulation=True, cursor=engine.event_cursor(changed_project))
                engine.db.execute(
                    "INSERT INTO api_requests VALUES(?,?,?)", (key, fingerprint, make_json(result))
                )
        return JSONResponse(result, status_code=status, headers={"ETag": f'"{result["cursor"]}"'})

    @app.exception_handler(PolicyError)
    async def policy_error(_request: Request, error: PolicyError) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=409)

    @app.exception_handler(sqlite3.IntegrityError)
    async def integrity_error(_request: Request, _error: sqlite3.IntegrityError) -> JSONResponse:
        return JSONResponse({"detail": "Operation conflicts with existing scheduler data"}, status_code=409)

    @router.post("/projects", status_code=201)
    def create_project(request: Request, body: ProjectInput):
        def action(engine: Engine) -> dict:
            project, manager = engine.create_project(**body.model_dump())
            return {"project_id": project, "manager_id": manager}

        return mutate(request, action, body=body, status=201)

    @router.get("/projects")
    def list_projects():
        with closing(Engine(database, initialize=False)) as engine:
            rows = engine.db.execute("SELECT * FROM projects ORDER BY rowid").fetchall()
        return {"simulation": True, "projects": [dict(row) for row in rows]}

    @router.get("/projects/{project_id}/state")
    def project_state(project_id: Identifier):
        with closing(Engine(database, initialize=False)) as engine:
            engine.db.execute("BEGIN")
            require_project(engine, project_id)
            state = snapshot(engine, project_id)
        return JSONResponse(state, headers={"ETag": f'"{state["cursor"]}"'})

    @router.post("/projects/{project_id}/employees", status_code=201)
    def hire(request: Request, project_id: Identifier, body: EmployeeInput):
        return mutate(
            request, lambda engine: {"employee_id": engine.hire(project_id, **body.model_dump())},
            project_id=project_id, body=body, status=201,
        )

    @router.post("/projects/{project_id}/tasks", status_code=201)
    def add_task(request: Request, project_id: Identifier, body: TaskInput):
        def action(engine):
            data = body.model_dump()
            test_command = data.pop('test_command')
            test_image = data.pop('test_image')
            folder, file, model = (data.pop(key) for key in ('folder', 'file', 'model'))
            if any((folder, file, model)):
                from .coding import scan_project, selections
                if not all((folder, model)):
                    raise HTTPException(400, 'Provide project folder and coding adapter/model together')
                try:
                    if file:
                        selections(folder, file)
                    else:
                        scan_project(folder)
                except ValueError as error:
                    raise HTTPException(400, str(error)) from error
            task = engine.add_task(project_id, **data)
            if folder:
                engine.db.execute('INSERT INTO task_coding(task,folder,file,model) VALUES(?,?,?,?)', (task, folder, file or '', model))
            if test_image is not None:
                if not folder:
                    raise HTTPException(400, 'Tests require a coding task')
                if test_command is None:
                    raise HTTPException(400, 'Provide a test command with the test image')
            if test_command is not None:
                if not folder:
                    raise HTTPException(400, 'Tests require a coding task')
                from .project_tests import validate_command, validate_image
                try:
                    validate_command(test_command)
                    validated_image = validate_image(test_image) if test_image is not None else None
                except ValueError as error:
                    raise HTTPException(400, str(error)) from error
                engine.db.execute('INSERT INTO coding_test_config(task,command,image) VALUES(?,?,?)', (task, json.dumps(test_command), validated_image))
            return {'task_id': task}
        return mutate(
            request, action,
            project_id=project_id, body=body, status=201,
        )

    @router.get("/accounts/usage")
    def usage(project_id: Annotated[Identifier, Query()]):
        with closing(Engine(database, initialize=False)) as engine:
            engine.db.execute("BEGIN")
            require_project(engine, project_id)
            return {"simulation": True, "quotas": snapshot(engine, project_id)["quotas"]}

    @router.put("/projects/{project_id}/quotas/{group}")
    def set_quota(request: Request, project_id: Identifier, group: Text, body: QuotaInput):
        def action(engine: Engine) -> dict:
            if engine.db.execute(
                "SELECT 1 FROM employees WHERE project=? AND group_id=?", (project_id, group)
            ).fetchone() is None:
                raise HTTPException(404, "Quota group not found in project")
            engine.set_quota(group, body.remaining)
            return {"group": group, "remaining": body.remaining}

        return mutate(request, action, project_id=project_id, body=body)

    @router.post("/projects/{project_id}/start")
    def start(request: Request, project_id: Identifier):
        def action(engine: Engine) -> dict:
            engine.recover_expired(project_id)
            dispatch = engine.dispatch(project_id, lease_seconds=600)
            if dispatch and engine.db.execute('SELECT 1 FROM task_coding WHERE task=?', (dispatch['task'],)).fetchone():
                dispatch['simulation'] = False
                engine.event(project_id, 'coding.started', dispatch['task'], simulation=False)
            return {"dispatch": dispatch}

        response = mutate(request, action, project_id=project_id)
        dispatch = json.loads(response.body).get('dispatch')
        if dispatch:
            with jobs_lock, closing(Engine(database, initialize=False)) as engine:
                current = engine.task(project_id, dispatch['task'])
                if engine.db.execute('SELECT 1 FROM task_coding WHERE task=?', (dispatch['task'],)).fetchone() and current['state'] == 'running' and current['attempt'] == dispatch['attempt'] and dispatch['attempt'] not in jobs:
                    coding.register_attempt(dispatch['attempt'])
                    jobs.add(dispatch['attempt'])
                    threading.Thread(target=run_coding, args=(dispatch,), daemon=True).start()
        return response

    @router.post("/projects/{project_id}/tasks/{task_id}/result")
    def result(request: Request, project_id: Identifier, task_id: Identifier, body: ResultInput):
        def action(engine: Engine) -> dict:
            if engine.db.execute('SELECT 1 FROM task_coding WHERE task=?', (task_id,)).fetchone():
                raise HTTPException(409, 'Coding results are supplied by the adapter')
            engine.apply_result(project_id, task_id, **body.model_dump())
            return {"state": engine.task(project_id, task_id)["state"]}

        return mutate(request, action, project_id=project_id, body=body)

    @router.post("/projects/{project_id}/tasks/{task_id}/accept")
    def accept(request: Request, project_id: Identifier, task_id: Identifier):
        def action(engine: Engine) -> dict:
            config = engine.db.execute('SELECT review FROM task_coding WHERE task=?', (task_id,)).fetchone()
            if config:
                if engine.project(project_id)['paused'] or engine.task(project_id, task_id)['state'] != 'reviewing' or not config['review']:
                    raise HTTPException(409, 'Coding task is not ready for approval')
                try:
                    coding.decide(config['review'], True, connection=engine.db)
                except ValueError as error:
                    raise HTTPException(409, str(error)) from error
            engine.accept(project_id, task_id)
            return {"state": "completed"}

        return mutate(request, action, project_id=project_id)

    class RecoveryInput(Input):
        direction: Literal['finish', 'restore']

    @router.post('/projects/{project_id}/tasks/{task_id}/recover')
    def recover_task(request: Request, project_id: Identifier, task_id: Identifier, body: RecoveryInput):
        def action(engine):
            task = engine.task(project_id, task_id)
            config = engine.db.execute('SELECT review FROM task_coding WHERE task=?', (task_id,)).fetchone()
            if not config or not config['review'] or task['state'] != 'reviewing':
                raise HTTPException(409, 'Task is not awaiting recovery')
            if body.direction == 'finish' and engine.project(project_id)['paused']:
                raise HTTPException(409, 'Resume the project before completing changes')
            try:
                result = coding.recover(config['review'], body.direction, engine.db)
            except ValueError as error:
                raise HTTPException(409, str(error)) from error
            if body.direction == 'finish':
                engine.accept(project_id, task_id)
            engine.event(project_id, 'coding.recovered', task_id, direction=body.direction, simulation=False)
            return result
        return mutate(request, action, project_id=project_id, body=body)

    @router.post("/projects/{project_id}/tasks/{task_id}/cancel")
    def cancel(request: Request, project_id: Identifier, task_id: Identifier):
        cancelled_attempts = []

        def action(engine: Engine) -> dict:
            config = engine.db.execute('SELECT review FROM task_coding WHERE task=?', (task_id,)).fetchone()
            task = engine.task(project_id, task_id)
            if config and task['state'] == 'running' and task['attempt']:
                cancelled_attempts.append(task['attempt'])
            if config and config['review'] and task['state'] == 'reviewing':
                coding.decide(config['review'], False, connection=engine.db)
            engine.cancel(project_id, task_id)
            return {"state": "cancelled"}

        response = mutate(request, action, project_id=project_id)
        for attempt in cancelled_attempts:
            coding.cancel_attempt(attempt)
        return response

    @router.post("/projects/{project_id}/tasks/{task_id}/fallback")
    def fallback(request: Request, project_id: Identifier, task_id: Identifier, body: FallbackInput):
        def action(engine: Engine) -> dict:
            engine.approve_fallback(project_id, task_id, body.employee)
            return {"approved_employee": body.employee}

        return mutate(request, action, project_id=project_id, body=body)

    @router.put("/projects/{project_id}/pause")
    def pause(request: Request, project_id: Identifier, body: PauseInput):
        def action(engine: Engine) -> dict:
            engine.pause(project_id, body.paused)
            return {"paused": body.paused}

        return mutate(request, action, project_id=project_id, body=body)

    @router.post("/projects/{project_id}/emergency-stop")
    def emergency_stop(request: Request, project_id: Identifier):
        stopped_attempts = []

        def action(engine: Engine) -> dict:
            rows = engine.db.execute(
                "SELECT t.attempt FROM tasks t JOIN task_coding c ON c.task=t.id WHERE t.project=? AND t.state='running' AND t.attempt IS NOT NULL",
                (project_id,),
            ).fetchall()
            stopped_attempts.extend(row[0] for row in rows)
            engine.emergency_stop(project_id)
            return {"paused": True}

        response = mutate(request, action, project_id=project_id)
        for attempt in stopped_attempts:
            coding.cancel_attempt(attempt)
        return response

    def check_cursor(project_id: str, after: int) -> tuple[bool, int]:
        with closing(Engine(database, initialize=False)) as engine:
            engine.db.execute("BEGIN")
            engine.project(project_id)
            return engine.has_event_cursor(project_id, after), engine.event_cursor(project_id)

    def event_batch(project_id: str, after: int) -> list[dict]:
        with closing(Engine(database, initialize=False)) as engine:
            return [event_envelope(row) for row in engine.events_after(project_id, after)]

    @app.websocket("/events")
    async def events(websocket: WebSocket, project_id: Annotated[Identifier, Query()], after: Cursor = 0):
        origin = websocket.headers.get("origin")
        host = websocket.headers.get("host")
        offered = websocket.scope["subprotocols"]
        authorization = websocket.headers.get("authorization", "")
        scheme, _, supplied = authorization.partition(" ")
        protocol = None
        if not authorization and "forgehq.v1" in offered:
            supplied = next((value[7:] for value in offered if value.startswith("bearer.")), "")
            scheme, protocol = "bearer", "forgehq.v1"
        if (
            (origin is not None and origin != f"http://{host}")
            or scheme.lower() != "bearer"
            or not secrets.compare_digest(supplied.encode(), token.encode())
        ):
            await websocket.close(code=1008)
            return
        try:
            valid, latest = await asyncio.to_thread(check_cursor, project_id, after)
        except PolicyError:
            await websocket.close(code=1008)
            return
        await websocket.accept(subprotocol=protocol)
        try:
            if not valid:
                await websocket.send_json({
                    "type": "stream.resync_required", "project_id": project_id, "cursor": latest
                })
                await websocket.close(code=1008)
                return
            while True:
                batch = await asyncio.to_thread(event_batch, project_id, after)
                for event in batch:
                    await websocket.send_json(event)
                    after = event["sequence"]
                if len(batch) == 100:
                    continue
                try:
                    message = await asyncio.wait_for(websocket.receive(), timeout=0.2)
                except asyncio.TimeoutError:
                    continue
                if message["type"] != "websocket.disconnect":
                    await websocket.close(code=1008)
                return
        except WebSocketDisconnect:
            return

    app.include_router(router)
    return app


if __name__ == "__main__":
    import uvicorn

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path("forgehq_api.sqlite3"))
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--open", action="store_true", help="Open a local dashboard session in the default browser")
    args = parser.parse_args()
    token = os.environ.get("FORGEHQ_SESSION_TOKEN", "")
    if args.open and not token:
        token = secrets.token_urlsafe(32)
    try:
        application = create_app(args.db, token)
    except ValueError as error:
        parser.error(str(error))
    server = uvicorn.Server(
        uvicorn.Config(application, host="127.0.0.1", port=args.port, proxy_headers=False)
    )
    finished = threading.Event()
    if args.open:
        url = f"http://127.0.0.1:{args.port}/"

        def open_when_ready():
            while not finished.wait(0.05):
                if server.started:
                    print(f"ForgeHQ is ready at {url}", flush=True)
                    if not webbrowser.open(f"{url}#session={token}"):
                        print("Could not open the browser. Restart without --open using your session token.", flush=True)
                    return

        threading.Thread(target=open_when_ready, daemon=True).start()
    try:
        server.run()
    finally:
        finished.set()
