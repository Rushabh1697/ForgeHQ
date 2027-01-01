# Local simulation API and event contract

The API serves one local owner session and binds to `127.0.0.1` when started with `python -m forgehq.api`. Use `Authorization: Bearer <session-token>` on HTTP requests. The scheduler owns project scope, capability checks, shared simulated capacity, approved fallbacks, attempt leases and review. Clients advance the simulation by submitting a mock result for the active attempt.

## HTTP routes

| Method and route | Operation |
| --- | --- |
| `GET /projects` | List saved projects |
| `POST /projects` | Create a project and its manager |
| `GET /projects/{project_id}/state` | Consistent snapshot and event cursor |
| `POST /projects/{project_id}/employees` | Recruit a simulated employee into the project |
| `POST /projects/{project_id}/tasks` | Queue a task, its prerequisites, approved fallbacks, and optional local coding fields (`folder`, `file`, `model`, `test_command`, `test_image`) |
| `GET /coding/proposals` | List the 50 newest standalone coding proposals with file operations, interruption flag, and test run summary |
| `GET /coding/proposals/{review_id}` | Reopen a coding proposal with its diff, file operations, interruption flag, and persisted test history |
| `POST /coding/proposals/{review_id}/tests` | Run or re-run isolated Docker tests (`command`, optional `image`) on a standalone pending proposal |
| `GET /coding/proposals/{review_id}/tests` | List persisted test runs for a coding proposal |
| `GET /coding/test-images` | List validated local Docker images available for `--pull=never` isolated test runs |
| `PUT /projects/{project_id}/quotas/{group}` | Set simulated capacity for a group used by this project. A null value means unknown |
| `GET /accounts/usage?project_id=…` | Read simulated quotas for the project's groups |
| `POST /projects/{project_id}/start` | Recover expired attempts and dispatch at most one eligible task |
| `POST /projects/{project_id}/tasks/{task_id}/result` | Submit mock text and the active attempt ID with a completed, failed or quota-exhausted outcome |
| `POST /projects/{project_id}/tasks/{task_id}/accept` | Accept a result awaiting owner review |
| `POST /projects/{project_id}/tasks/{task_id}/cancel` | Cancel a task |
| `POST /projects/{project_id}/tasks/{task_id}/fallback` | Preapprove a named employee for a task |
| `PUT /projects/{project_id}/pause` | Pause or resume dispatch |
| `POST /projects/{project_id}/emergency-stop` | Pause dispatch and checkpoint the project's running attempts |

Every mutation requires an `Idempotency-Key`. Reuse it with the same request and headers to recover the original response after a timeout or restart. Reusing the key for a different request returns 409. Project-scoped mutations also require `If-Match` with the last project `ETag`. A missing header returns 428 and a stale one returns 412. On 412, read a fresh snapshot before issuing a new command. Snapshot and mutation responses return an ETag and the matching project cursor.

## WebSocket replay

Connect to `ws://127.0.0.1:8000/events?project_id=<id>&after=<cursor>`. A native client sends the same bearer header as HTTP. A same-origin browser client offers the `forgehq.v1` and `bearer.<session-token>` subprotocols. The server selects `forgehq.v1`.

1. Read the state snapshot and connect using its cursor to receive only later changes. Start at `after=0` to replay the full project history.
2. Apply events in order and record the last applied sequence. On disconnect, reconnect using that sequence. Replay and tailing use the same persisted SQLite log, including after process restart.
3. If the first message is `stream.resync_required`, request a fresh snapshot and reconnect from its cursor. Sequence numbers come from a shared log, so gaps between successive events for a single project are normal. Each nonzero cursor must belong to the subscribed project.

Each event carries `event_id`, `project_id`, `sequence`, `timestamp_utc`, `type`, `actor_id`, `task_id`, `payload_version` and `redacted_payload`. Actor identity is currently null. The payload includes a simulation flag and allowlisted fields such as worker IDs or simulated quota units. Project and task text, result content and attempt tokens are excluded from the stream. Shared quota changes are broadcast to each project with employees in that group.

The current API supports recruitment, task fallback approval and direct owner review. Team replacement, a generic approvals queue and provider execution endpoints remain outside this milestone.
