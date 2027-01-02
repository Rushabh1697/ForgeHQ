# ForgeHQ — offline engineering starter

## Local coding with approval

Choose **Work on a local project** in the dashboard. Enter an absolute project folder, pick an adapter (`Local Ollama`, `Codex CLI`, or `Antigravity CLI`), optionally enter a model, and describe the requested change. By default ForgeHQ scans safe text files across the folder (excluding hidden files, `.git`, `node_modules`, `.venv`, lockfiles, secrets, and binaries) and returns a reviewable multi-file proposal (`CREATE` / `EDIT` / `DELETE`). You can optionally expand **Limit to specific files** to restrict the request to explicit relative paths. Nothing is written until you approve. Approval checks every affected file before writing. Any intervening edit blocks the whole change set. Reviews and original contents are retained in the local database.

The office task form also accepts a folder, file list and local model. Assign an employee, set scheduling capacity and queue the task. Dispatch invokes the local model, and the employee enters review when the proposal is ready. Review the diff on the task card and choose **Approve and apply changes**, or cancel to reject. Employee provider names are office roles for this workflow. The explicitly selected Ollama model performs the work. Capacity is an owner-set scheduling limit, not measured model usage.

The adapter edits up to 12 file operations per request, with a 200 KB combined input and output limit and does not execute commands or run generated code directly. Cancellation and emergency stop signal the active coding attempt, close the streaming Ollama socket, and kill any running test container. Interrupted attempts expire after ten minutes and require dispatch again. Use version control for your project. Files are staged before replacement. A normal write failure triggers rollback of files already replaced. Multi-file application is not crash-atomic. A process crash, failed rollback or concurrent external filesystem changes require manual reconciliation using the originals retained in the review database.

## Isolated project tests

Office coding tasks accept an optional **Test command as JSON arguments** (for example `["python","-m","unittest","discover"]`) and an optional **Local Docker test image** (default `python:3.12-slim`). Custom images must already exist locally and provide `python` on `PATH`. After generating a pending proposal, ForgeHQ sends a filtered snapshot (excluding hidden files, common secret folders, `.pem`/`.key`/`.pfx` and SQLite database/WAL files) with the proposed changes applied into a restricted container (`--pull=never`, `--network=none`, `--read-only`, `--cap-drop=ALL`, `--security-opt=no-new-privileges`, memory/CPU/PID limits, non-root user, 60 s timeout, 32 KB output limit). Test results appear on the task review card before approval. Your project folder remains unchanged until you approve. If Docker or the local image is unavailable, the task enters review with status `unavailable`.

This is a **simulation-only** foundation for Pixel Forge's AI office. It has no network calls, actual AI execution, real quota measurements, provider credentials, UI, desktop shell or 3D office. Every output in its demo is explicitly fake. This is not yet production-ready.

## Requirements
The scheduler and demo use Python 3.10+ and the standard library. The local API and its tests use Python 3.11+ and the pinned API dependencies. Neither mode requires paid services.

## Run on Windows
From the project root in PowerShell:
```powershell
python -m unittest discover -s tests -p test_engine.py -v
py -m forgehq.demo --db forgehq_demo.sqlite3
```
Choose a fresh name each demo run; the CLI refuses to overwrite an existing demo database.
The demo creates ChatGPT manager, Gemini research, Antigravity and Codex engineers, Claude review, Qwen documentation. It queues five tasks, simulates quota exhaustion, checkpoints, hands off to a preapproved worker, accepts results and persists events to SQLite. Each task must pass review before its dependents can run.

## Asset inventory (read-only)
```powershell
py -m forgehq.assets "C:\Users\rusha\projects\app\ForgeHQ\assets"
```
Prints file paths and sizes as JSON; no source asset modifications or visual/geometry validation. You may redirect stdout into a separate manifest draft.

## Project structure
- `forgehq/engine.py` — core deterministic scheduler and SQLite state
- `forgehq/adapters.py` — provider contract and synthetic adapter used by the demo
- `forgehq/api.py` — authenticated loopback API and replayable WebSocket events
- `forgehq/demo.py` — simulated demo runner
- `forgehq/assets.py` — asset inventory
- `tests/` — dependency, quota, failover, isolation and recovery checks
- [Project documentation](docs/docs/README.md) — design baseline, Phase 0 evidence and handoff

## Current boundaries
Simulation capacity units are artificial and do not reflect actual subscriptions. Group IDs conservatively share model-provider allowances across all projects in a database (one simulated account per provider). The owner alone is assumed to call the engine, which is not yet a security boundary for untrusted processes. No live endpoints, no worker tool execution and no untrusted subprocesses. The manager is a record and role, not an autonomous planner. The demo explicitly creates tasks and mock results. No real manager failover, recruitment UI, artifact validation, dependency mutation, per-model quotas or distributed execution. Restart recovery requires calling recover_expired or emergency_stop. Lease retry is bounded to 3 attempts. Existing project folders are not overwritten by this package.

## Provider adapter contract

The demo passes each scheduled attempt to an offline fake adapter through the provider contract. The contract covers discovery, health, submission, polling, cancellation, checkpoints and usage. The scheduler records simulated capacity, checkpoints, handoffs and owner review in SQLite. The fake adapter reports unsupported operations explicitly. See [Phase 0 evidence](docs/docs/PHASE_0_EVIDENCE.md) for live provider approval requirements.

## Local API

After setup on Windows, double-click **Start ForgeHQ.cmd** in the project folder. Keep the terminal open while using the dashboard. The launcher starts the server and opens an authenticated session in your default browser. Opening the HTML file directly displays launch guidance.

Run from the project root in PowerShell. Use the approved project virtual environment if it already exists.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-test.txt
$env:FORGEHQ_SESSION_TOKEN = (.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))")
.\.venv\Scripts\python.exe -m forgehq.api --db forgehq_api.sqlite3
```

Open the [dashboard](http://127.0.0.1:8000/) and enter the token generated above. Create a project, recruit employees, and set simulated capacity for their account groups. When queuing a task, select any earlier tasks that must be accepted first. Use **Approve fallback** to authorize an eligible employee for a task. Dispatch work to see the assigned employee's office status change. Use **Report simulated result** and **Accept result** to finish the task.

### 3D office

With Node.js and npm available, install the pinned renderer with `npm ci --ignore-scripts`, then start or restart the local API. Each project opens directly in 3D in a WebGL 2 browser. Three.js, models, and events are served locally.

The default 3D view loads the nine-zone office and animates up to seven employees independently. Choose **Whole office** or follow an employee with the camera. **Show corridors** highlights the main aisles. The blue threshold marks the entrance by reception.

New hires walk in from reception. Workers take results to review and return to their desks after acceptance. Off-duty employees leave through the entrance and return when capacity is restored. Movement follows simulated scheduler state. Pausing freezes movement, and reduced motion places workers directly at their destinations.

The runtime layout is in `forgehq/office-layout.json`. The repository includes the floor, furniture and character models required by the scene. Gemini and Claude use the generic mascot when their local models are absent. The production pack and internal reference images stay local.

The service also exposes its [OpenAPI schema](http://127.0.0.1:8000/openapi.json). Send the session token as an HTTP bearer credential. See the [API and event contract](docs/docs/API_AND_EVENT_CONTRACTS.md) for idempotency, version checks and the WebSocket reconnect flow.

Run the Python suite with `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v`. After installing Three.js, run `node --test tests/navigation.test.mjs` to check route connectivity and clearance against the GLB models.

For coding tasks, use a plain path to edit, `+ src/new.py` to create, or `- src/old.py` to delete. Include a space after the prefix. Each create/delete operation is labeled in the review, including empty files. Creation requires an absent target and an existing parent folder. Deletion requires an existing file whose contents still match the reviewed original. Models must return exactly the requested paths and operation types. Approval covers the entire batch. Originals of deleted files remain in the local review database for recovery.

## Interrupted changes

Approved batches are recorded in a separate durable recovery database before file writes. After restarting, interrupted office tasks display **Restore original files** and **Approve recovery and complete**, alongside the reviewed diff. The standalone coding page has **Find interrupted changes**. Recovery never starts automatically and checks the full batch before writing. If a file differs from both its original and proposed content, resolve that conflict manually first. Restore returns the proposal to pending review. Completing recovery marks the proposal applied and completes its office task.

Keep the main database and its `.recovery.sqlite3` companion together. Recovery handles process interruption and is itself resumable. It does not guarantee atomic filesystem transactions during power loss, protect against concurrent external writers, or remove every temporary staging file left by a hard crash. Retained original contents support manual recovery if storage is damaged.

On the standalone coding page, generate a proposal, enter test arguments as a JSON array and an optional local Docker test image, then choose **Run or re-run isolated tests**. Use **Load saved proposals** to browse and reopen persisted proposals with their diffs and test histories across restarts. Results remain visible before approval and are stored per proposal. Test success does not apply changes. The selected local image must contain `python` and the dependencies your test command needs. The runner does not download images or install dependencies automatically.

## Codex employees

Choose **Codex CLI** in the coding task form or standalone coding page. Leave Model blank to use the CLI default, or supply a Codex model name. API callers use `codex` or `codex:<model>` in the model field. Install and sign in to Codex CLI first. Selected contents and instructions are sent through your Codex account and may consume its usage allowance.

The adapter invokes Codex 0.179-compatible structured-output flags in a temporary workspace with a read-only sandbox, user config ignored, and shell, browser, connectors and subagents disabled. It returns proposed content into the existing multi-file review, test and recovery flow. It does not run an autonomous shell-editing session. Approval still controls writes to your project. Cancellation terminates the CLI process, and requests time out after four minutes.

## Antigravity employees

Choose **Antigravity CLI** in either coding form. Leave Model blank for the CLI default or enter an Antigravity model name. API callers use `antigravity` or `antigravity:<model>`. Install `agy` and sign in first. Selected contents and task instructions are sent through that account and use its quota.

The adapter uses Antigravity 1.6.7-compatible headless structured output in a temporary workspace with strict tool permissions, outside-workspace access disabled, slash expansion disabled and no shared server attachment. No tool approvals are granted. It returns proposals through the same review, test and recovery workflow. This is proposal generation rather than an autonomous shell-editing session. CLI account configuration, global customizations and conversation retention remain managed by Antigravity. Timeout/cancellation terminates the launched process tree on Windows.

The Project studio page now includes saved workspace presets. Enter a workspace name, folder and preferred adapter, then choose **Save workspace**. Select its project card next time to restore those choices. Presets are stored locally and do not start agents or send files. Existing saved proposals remain available in the review panel.


Project work now lives inside the main dashboard at `/#project-work`; old `/coding` links redirect there. Select a saved project or enter a local folder to preview filenames, then start a coding task. The existing main 3D office shows coding activity from all folders alongside scheduled employees. An idle matching-provider employee is reused visually; otherwise a provider coding bot appears. This visual association does not change scheduler task assignments or quotas. Review pending changes from Live activity or the review panel before applying them. Reloading reconnects to a running job.
