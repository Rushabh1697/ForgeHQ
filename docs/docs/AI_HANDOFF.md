# AI handoff — living record
Phase 0 is open. The offline scheduler, synthetic adapters, local FastAPI service, replayable event stream and dashboard are verified on Windows. The dashboard opens directly into the 3D office driven by simulated scheduler events.

Owner: Pixel Forge. ChatGPT is the default manager, Gemini handles high-volume research, Antigravity focuses on primary development, Codex handles complex engineering, Claude Free provides selective consultation, and Qwen handles local office assistance without coding by default. The owner selects the team per project. Keep costs at zero, respect provider limits and use only approved fallbacks. Preserve state and ask for direction when no approved fallback is available.

## 2026-12-29 · Offline scheduler prototype (FH-001)

- The portable starter introduced the standard-library Python and SQLite scheduler, simulated shared quotas, project-scoped employees, immutable dependencies, capability gates, preapproved fallback, owner review, transactional events, checkpointing, leases, attempt fencing and restart recovery.
- The starter also included a read-only asset inventory and a five-task demo that simulates an Antigravity quota failure and a handoff to preapproved Codex. All demo deliverables are synthetic.

## 2026-12-29 · Workspace reconciliation and Phase 0 evidence

- Compared all 21 files in the local design docs with `ForgeHQ_docs.zip` before editing. All matched byte for byte. The prototype package, source and tests were absent from the locations checked.
- Verified installed provider CLI versions and checked the available Codex and Antigravity sign-in indicators. Reviewed official integration, billing and data-handling guidance in [Phase 0 evidence](PHASE_0_EVIDENCE.md). Account entitlements, quotas and live task execution remain unverified.
- Inspected 90 GLB containers and found 17 embedded clips per character. The CEO has a different leg hierarchy from the common motion assets. The asset findings and renderer validation criteria are recorded in the evidence file. No asset files were edited.
- Updated this handoff and the documentation index. The workspace has no Git metadata, so this checkpoint is recorded here. The reported prototype tests could not be rerun.

## 2026-12-29 · Starter merge and adapter contract (FH-002)

- Staged `ForgeHQ_Starter_v0.1.zip` separately. Imported missing package files, tests, root README and ignore rules. Compared the archive's design docs against the workspace and retained the local docs and assets. Merged the starter's historical handoff and remaining evidence items into their existing counterparts.
- The original nine tests passed before the adapter changes. The original demo persisted five completed tasks and one preapproved handoff in a fresh temporary SQLite database.
- Added an explicit adapter manifest, attempt-scoped task requests, result and usage types, and a protocol for discovery, health, submission, polling, cancellation, checkpointing and usage. The synthetic adapter supports idempotent submission and exposes unsupported operations explicitly.
- Routed the demo through the synthetic adapter. The engine still governs assignments, capacity, persisted checkpoints and review. The dispatch packet now includes the already-validated task capability. No database schema change was needed.
- The complete suite passed with 15 tests, including six adapter contract checks. The adapter-backed demo again persisted five completed tasks, one quota exhaustion and one handoff to preapproved Codex. No live integration was enabled.

## 2026-12-29 · Local API, event replay and asset review (FH-003)

- Added the [local simulation API](../../forgehq/api.py) for project state, recruitment, task dispatch and mock results, review, fallback, simulated quotas, pause, cancellation and emergency stop. The launcher binds to loopback and uses a local session token. Project mutations use an ETag and persist idempotency results in the same transaction as scheduler changes.
- Added authenticated WebSocket replay and live tailing from the SQLite event log. Clients reconnect from their last processed project cursor or fetch a snapshot when the cursor is invalid. The stream uses allowlisted payload fields. Shared quota updates now advance the stream cursor for every affected project. Documented routes and reconnect behavior in the [API and event contract](API_AND_EVENT_CONTRACTS.md).
- Installed approved, pinned API and test dependencies into the project virtual environment. All 22 tests passed, including seven API and WebSocket tests. A separate Uvicorn loopback smoke test verified delivery of an authenticated HTTP mutation over a real WebSocket.
- Inspected the office cutaway, character lineup and office layout in the local production pack. Verified the 250 manifest rows and reran the pack validator on a temporary copy. The validator checked 90 GLBs, 295 PNGs, 25 SVGs and four WAVs with zero errors or warnings. All 101 placements in the 14 × 10 m office layout resolve to model IDs. All nine zone previews are present.
- Runtime animation and walkability remain to be verified in a 3D renderer trial. Start with embedded character clips because the CEO has a different leg hierarchy. The local pack's licensing notes flag the Gemini character and star and the Clawd character for review before public or commercial redistribution.

## 2026-12-29 · Project dashboard and office trial (FH-004)

- Added a same-origin dashboard for creating and switching projects, recruiting employees, setting simulated capacity, queueing and dispatching tasks, reporting mock results, owner acceptance, pausing and emergency stop.
- The office preview combines existing voxel desk and character art into six stations. WebSocket events refresh the scheduler state to show work and review activity. The complete workforce stays visible below the scene. The trial is 2D. Renderer selection, GLB animation and navigation remain open.
- All 23 automated tests passed. An Edge browser test signed in, created a project, recruited an employee, set capacity and queued a task. A separate HTTP client dispatched it, and the dashboard showed the corresponding WebSocket activity and working portrait. The browser then reported a mock result and accepted it.
- Prepared the first commit on `main` for the empty public GitHub repository. The source tree includes only the CC0 / Pixel Forge desk and mascot previews needed for the trial. The production archive, internal references and review-flagged likenesses stay local. Gemini and Claude use the published generic portrait when their local images are absent.

## 2026-12-29 · Task controls and GLB office trial (FH-005)

- Added prerequisite selection to task creation and displayed prerequisite titles and approved fallback employees on each task. A task's fallback menu lists eligible project employees with the required capability. The scheduler continues to enforce acceptance, capability and quota rules.
- Added an opt-in Three.js 0.183.2 trial using the original wood floor, employee desk and generic mascot GLBs. The generic mascot represents the selected worker. Snapshot refreshes after WebSocket events drive the embedded idle, typing, reading and resting clips. The dashboard still starts in 2D. The original production pack remains local, with three cleared GLBs included in the repository.
- Ran all 23 automated tests and checked both JavaScript modules. In headless Edge with WebGL, verified the prerequisite gate during owner review, fallback approval through the dashboard, and dispatch to approved Codex with zero simulated capacity for the preferred Antigravity worker. The independent client's dispatch and mock result drove the selected employee's idle, typing and reading clips via the WebSocket stream.

## 2026-12-29 · Full office trial and Windows launch (FH-006)

- The Windows launcher starts the loopback API and opens the dashboard with a generated session. The dashboard removes the launch fragment from the address bar. Direct file opens display startup guidance.
- The optional 3D view loads the local nine-zone layout and batches repeated GLB meshes. Up to seven project employees have independent animation mixers. The camera can frame the office or a worker. The compact desk scene remains available on installations without the full pack.
- The 24 corridor tiles form one connected grid. The stated entry and exit share a point outside that grid. The water dispenser and coffee machine occupy tiles (10, 8) and (10, 9). The overlay flags these cells using object positions. Collision clearance and walking routes remain open.
- All 23 automated tests passed. Headless Edge opened the generated session in a temporary database, removed the launch fragment, and rendered the full layout. WebSocket events drove simultaneous idle, thinking and typing clips, then transitioned the planner to reading while the engineer continued typing. Checked overview and focus screenshots. Desktop Opera was not directly tested.

## 2026-12-29 · Main 3D office (FH-007)

- The owner chose the full 3D office as the main view. Removed the 2D scene and toggle. The dashboard loads the office automatically and keeps the camera and corridor controls. The full local pack opens in Whole office view. Installations with just the bundled GLBs use the compact 3D desk.
- The workforce and task controls remain available if 3D initialization fails. The office panel displays a setup message in that case.

## 2026-12-29 · Entrance and employee walking (FH-008)

- Opened the rear wall at the reception corridor, moved the drinks equipment and cleared the paths to review. The API serves the runtime layout in `forgehq/office-layout.json` and selected GLBs. The full 3D office now ships with the repository. Claude and Gemini use the generic worker when their local models are absent.
- `navigation.mjs` routes employees between the entrance, seven workstations and review positions. In `office-3d.mjs`, WebSocket-triggered snapshots drive arrivals, review trips, returns after acceptance and off-duty departures. Initial snapshots place employees directly at their destinations. Pause freezes movement and reduced motion skips walks.
- Headless Edge verified recruitment, review, acceptance, quota exhaustion and return to duty against a local simulation. The two Node tests in `tests/navigation.test.mjs` check connectivity and static GLB clearance. Employees can overlap on shared routes. The workforce table covers employees beyond the seven visible seats.

- All 23 Python tests and both Node tests passed. JavaScript syntax checks passed.

## Collision avoidance (FH-009)

- Added complete-route reservations with 0.8 metre clearance. Employees wait at their origin until conflicting trips finish. Separate paths can run concurrently. New hires wait out of view at the entrance. Events received during travel are applied on arrival.
- Tested opposing and crossing paths, reservation release, and seven simultaneous review trips with separation checked every frame. All 23 Python tests and four Node tests passed. JavaScript syntax checks passed. This test exercises the movement rules without a browser.
- Conservative reservations reduce corridor throughput. This remains simulation-only.

## Next task
Add Claude / Gemini authorized adapter evaluation (once account entitlements and terms are confirmed), add project-level dependency image build guidance/check, and run an end-to-end browser check of the updated `/coding` saved-proposal and test-image controls.

## Isolated project tests and in-flight cancellation (FH-015, FH-016)

- Finished and hardened [project_tests.py](../../forgehq/project_tests.py) to run optional owner-supplied JSON test commands (`test_command`) against a filtered tar snapshot of pending coding proposals inside a restricted local `python:3.12-slim` container (`--pull=never`, `--network=none`, `--read-only`, `--cap-drop=ALL`, `--security-opt=no-new-privileges`, non-root user, 512 MB RAM, 1 CPU, 64 PIDs, 60 s timeout, 32 KB output limit).
- Added shared `validate_command`, case-insensitive exclusion for secret/metadata folders and SQLite WAL/SHM/journal suffixes, `is_junction` guard for Python 3.11 compatibility, legacy single-file review fallback, Docker daemon/CLI exit code 125 reported as `unavailable`, and cancellation polling that kills and removes the container immediately.
- Added thread-safe `CancellationToken` tracking in [coding.py](../../forgehq/coding.py) and switched `OllamaAdapter` to direct loopback streaming (`stream=True`) over `http.client.HTTPConnection` with socket shutdown on cancel, preserving existing adapter signatures. Wired `cancel` and `emergency_stop` in [api.py](../../forgehq/api.py) to cancel registered active coding attempts after transaction commit.
- Fixed invalid cp1252 `0xB7` bytes in `forgehq/dashboard/dashboard.mjs` back to UTF-8 `·`, removed duplicate test output rendering in task cards, displayed configured `test_command` and exit code/note details cleanly, added client-side JSON array validation with inline notice, and bumped the dashboard script cache key in `index.html`.
- Added unit and integration tests in `tests/test_project_tests.py`, `tests/test_coding.py` (streaming response, live loopback socket cancellation, cloud/remote model rejection), and `tests/test_office_coding.py` (`test_command` validation/attachment and `emergency_stop` cancellation).
- Verified 65 Python tests (64 in sandbox plus `test_hard_link_rejected` outside the sandbox due to restricted `os.link` permissions), 4 Node tests, `node --check` on all dashboard modules, and UTF-8 validity. Docker container execution was verified via mocked subprocess tests rather than a live daemon in this environment.

## Office coding dispatch (FH-011)

- Added optional folder, file and local Ollama model fields to office tasks. Scheduler selection, prerequisites, approved fallback and capacity gates still apply. Dispatch starts generation in a background worker with a ten-minute attempt lease. The selected local model executes for the assigned employee, irrespective of the employee's provider label.
- Durable task metadata links proposals to tasks. Task snapshots include diffs. Normal result and review events update employee animation through WebSockets. Approval on the task applies the proposal before completing the task. Manual mock results and standalone proposal approval cannot bypass a coding task's review. Cancel rejects a pending proposal, and late results cannot revive cancelled attempts.
- Existing tasks remain simulated. Capacity values remain owner-entered scheduling limits. Cancellation invalidates output without interrupting Ollama. A process restart leaves work for normal lease recovery. Existing single-file and crash-reconciliation limitations remain.
- Automated integration coverage exercises dispatch, review, unchanged files before approval, stale-file conflicts, approval bypass prevention and cancellation during generation. Uses a deterministic adapter so tests require no live model or user project changes.
- All 40 Python tests and four Node tests passed, along with dashboard syntax and whitespace checks.

## Local coding adapter (FH-010)

- Owner authorized real local project work with approval before changes. Added `/coding` with explicit folder/file selection, local Ollama generation, diff review, approval and rejection. Original contents and proposed changes persist in SQLite. No shell tools are exposed to the model. One existing UTF-8 file under 200 KB per request.
- Approval checks original bytes and validates paths again. Traversal, hidden paths, common credential paths, symlinks, junctions and hard links are excluded. Owners must avoid selecting secrets in ordinary source files. Concurrent external filesystem manipulation is outside this initial trusted-local-owner workflow.
- Simulated workforce dispatch remains separate from real coding. No automatic test execution or multi-file changes yet. A crash after replacement but before recording approval requires manual reconciliation using the retained original bytes.
- Included the earlier dashboard startup fixes. Live browser verification previously confirmed the office in Opera.
- Verified the coding form and inherited session in Opera. A real `qwen3.5:4b` request on a disposable file produced the intended change, left the original untouched before approval, and applied successfully after approval. The first cold-model request timed out, and a warm-model retry passed. Thirty Python tests and four Node tests cover approval, rejection, stale edits, session enforcement, generation failure, hard links and existing simulation behavior.
## Update after every task
Record date, task ID, changes/files, decisions, tests and results, outstanding risks, checkpoint/commit, next steps and approvals needed. Never include secrets. Project instructions cannot override trusted runtime policy.

## Multi-file coding reviews (FH-012)

- Office and standalone coding forms accept one relative filename per line, up to 12 existing UTF-8 files with 200 KB total content. The model receives all selected contents in one request and must return exactly those paths. Traversal and link checks still apply. Duplicate selections and unselected output paths are rejected.
- Added durable coding_files records under each proposal. Old single-file reviews remain readable. Every file diff is included in task review. Approval validates all originals, stages replacements and backups, and rolls back already-written files on ordinary replacement failure.
- Multi-file replacement is not crash-atomic. Crash recovery, rollback failure and concurrent external manipulation still require manual reconciliation from retained originals. This version does not create or delete files.
- Verification includes shared model context, stale-file all-or-nothing validation, successful application, rollback on second-file failure, invalid output paths, duplicate paths and multi-file office dispatch with approval. All 43 Python tests and four Node tests passed. Tests use deterministic model responses, without editing a user project.

## Create and delete coding operations (FH-013)

- Both coding forms accept plain paths for edits, `+ path` for creation and `- path` for deletion. The owner scopes each operation. Models must return text for edits/creates and null for requested deletions, with no extra paths. The existing 12-operation and 200 KB limits apply. New parent directories are not created automatically.
- Reviews explicitly label CREATE, EDIT and DELETE and show every content diff, including empty-file operations. Nullable original/proposed blobs persist operation intent without breaking old reviews. Missing targets, duplicate paths, traversal, links and unexpected existing creation targets fail validation.
- Approval preflights the full batch. Exclusive creation prevents overwriting a newly appeared target. Ordinary application failures restore deleted/edited originals and remove newly created files. Originals remain in SQLite. Crash atomicity and concurrent external filesystem mutation remain outside the current guarantees.
- Tests cover review-before-write, create/delete approval and rejection, target conflicts, creation failure after deletion with restoration, invalid create paths and mixed edit/create/delete office dispatch. All 48 Python tests and four Node tests passed.

## Durable application recovery (FH-014)

- Added a separate SQLite recovery journal containing original/proposed bytes and the approved batch before filesystem mutations. This survives rollback of the scheduler transaction. File staging is flushed and fsynced. Startup snapshots detect unresolved application records without writing user files.
- Office review cards offer explicit restore/complete recovery. The standalone coding page can list interrupted changes. Recovery validates all paths and requires each current file to match the original or proposed state before any recovery write. Unknown edits fail closed. Restore returns the proposal to pending review; completion also completes the office task.
- Tests cover resumable partial replacement, restore and reapproval, completion, conflicts, unapproved-proposal rejection, and a child process exiting immediately after replacement. All 53 Python tests and four Node tests passed, plus JavaScript syntax checks.
- Keep the main database and recovery companion together. Process interruption is covered. Power-loss durability of filesystem directory metadata, storage corruption, concurrent external writers, and staging-file cleanup after hard termination remain limitations. Windows exclusive rename avoids dangling hard links for newly created files. Non-Windows creation retains the prior hard-link mechanism and may require manual handling of a hard crash between link and cleanup.

## Standalone test review and takeover (FH-017)

- Resumed from Antigravity commit 956bdb5 after confirming local main matched origin. Added explicit isolated test/re-run controls to the standalone coding page, authenticated test/history endpoints, and durable result history for pending proposals. Running tests never approves changes. Resolved or interrupted proposals are refused, and office reviews remain scheduler-managed.
- Downloaded the official python:3.12-slim image with approval and verified actual Docker execution on disposable data. Proposed code passed as a non-root user, intentional failure was reported correctly, and original files were unchanged. No user project was modified.
- Fixed a container cancellation race and blocking cross-thread closure of buffered Ollama responses. Socket cancellation now signals shutdown. Stream reading runs separately so Windows buffered reads cannot block the owner cancellation path. Deferred cleanup may last until the socket read terminates or times out; cancelled output cannot be applied.
- Verification passed 66 Python tests, four Node tests, JavaScript syntax checks and the live container smoke checks. Provider adapters beyond local Ollama remain future work. Standalone tests currently use the fixed local Python image, have no network, and cannot install project dependencies. Approval remains an explicit owner decision even after failed tests.

## Codex CLI adapter (FH-018)

- Added CodexAdapter and explicit adapter selectors to both coding forms. API model values `codex` and `codex:<model>` select the CLI. Existing scheduler assignments invoke the chosen adapter and retain review/apply, test, cancellation and recovery behavior.
- Uses the installed native Codex executable, no shell interpolation, temporary workspace, structured JSON output, read-only sandbox, ephemeral sessions and ignored user configuration. Shell, browser, apps and subagent features are disabled. Only selected contents and owner instructions are in the prompt. Existing CLI authentication is used without placing credentials in prompts.
- Four-minute timeout and cancellation kill the CLI. Failed login/quota/process results do not become proposals. This version generates complete selected-file contents and does not give Codex autonomous project shell execution.
- Verified the installed 0.179.0 CLI help and official command reference. A live synthetic-file request returned the requested edit. All 70 Python and four Node tests passed, including Codex routing through scheduler review and approval. JavaScript syntax checks passed. No actual user project was sent for the live test.
- Remaining work includes dependency-image selection, saved proposal reopening and broader provider adapters. Model/provider access and usage limits depend on the owner's Codex account.

## Antigravity CLI adapter (FH-019)

- Added AntigravityAdapter and selectors in office and standalone coding forms. `antigravity` and `antigravity:<model>` route scheduler coding tasks to the installed agy CLI. All create/edit/delete review, testing and recovery boundaries remain in ForgeHQ.
- Verified installed CLI 1.6.7 and official headless/settings documentation. Uses temporary cwd, structured-output schema, strict tool permissions, disabled non-workspace access and slash expansion, no shared-server attachment and no permission-bypass flags. Prompts contain only the selected file contents and task instructions. Existing provider authentication and provider-side conversation retention apply.
- A live synthetic-file request returned the requested edit. No user project was sent in that test. Automated coverage includes structured envelope parsing, CLI failure, pre-launch cancellation, approval-before-write and Antigravity scheduler dispatch/review/approval.
- All 75 Python tests and four Node tests passed with dashboard syntax checks. This adapter generates proposals, without autonomous shell execution. Global CLI customizations remain under the owner's Antigravity configuration; process isolation is based on strict headless permissions, not an OS container. Time/output limits and Windows process-tree termination bound the invocation.

## Persisted proposal reopening and custom test images (FH-020, FH-021)

- Took over after Codex commits `c9adeef`, `6f94b24`, and `f502b9e` (verified baseline: 74/75 Python tests in sandbox + `os.link` restriction, 4/4 Node tests).
- Added allowlisted local Docker image validation (`validate_image`, rejecting flags/spaces/metacharacters/digests mismatch), read-only `list_local_images()` (`GET /coding/test-images`), optional `image` column migration on `coding_test_config`, `test_image` on office tasks, and `image` on standalone `POST /coding/proposals/{review_id}/tests` (always with `--pull=never` and `--entrypoint=python`).
- Added `GET /coding/proposals` (50 newest standalone proposals with file ops, interruption flag, and test run summary) and `GET /coding/proposals/{review_id}` (full diff, files, interruption flag, office flag, and persisted test run history).
- Updated [coding.html](../../forgehq/dashboard/coding.html), [coding.mjs](../../forgehq/dashboard/coding.mjs), [index.html](../../forgehq/dashboard/index.html), and [dashboard.mjs](../../forgehq/dashboard/dashboard.mjs) with saved proposal browsing/reopening, local Docker image picker/refresh, `run-tests`/`approve`/`reject` guards, image/exit-code display, aligned 1000-char test argument validation, and accurate `Coding model` label.
- Added unit and API coverage in `tests/test_project_tests.py`, `tests/test_proposal_tests.py` (including restart persistence), and `tests/test_office_coding.py` (`test_image` validation/forwarding).
- Verified 79 Python tests (78 in sandbox + `test_hard_link_rejected` verified outside sandbox), 4 Node tests, `node --check` on dashboard scripts, and UTF-8 validity. Live browser visual check of the new `/coding` controls remains pending.

## Whole-folder project mode and coding UI fixes (FH-022)

- Added whole-folder project proposal mode (`scan_project`, `PROJECT_SCHEMA`, `PROJECT_SYSTEM_PROMPT`, `CodingService._propose_project`) across Ollama, Codex CLI, and Antigravity CLI adapters while keeping explicit relative file lists optional. Proposals return a `summary` and up to 20 changed/created/deleted files (300 KB total output) through the same diff review, isolated test, approval, and recovery journal flow.
- Fixed hardcoded `Ollama` error/status messages in `api.py`, `coding.html`, and `coding.mjs` to name the actually selected adapter (`Antigravity CLI`, `Codex CLI`, or `local Ollama`).
- Fixed the `/coding` page CSS grid layout bug where `<main>` was squeezed into the dashboard's 245 px sidebar column by adding `body.single-column { display: block; }` in `style.css`.
- Made file lists optional on both `/coding` (collapsed under `<details>`) and the office task form (showing `Whole folder` when empty).
- Added unit/API/adapter tests covering whole-folder scanning, mixed edit/create/delete proposals, `no_changes` handling, unscanned secret-path rejection, adapter-aware API errors, and office whole-folder dispatch.
- Verified 84 Python tests (83 in sandbox + `test_hard_link_rejected` outside sandbox), 4 Node tests, `node --check`, and UTF-8 validity.

## Whole-folder subfolder creation, wrapper filtering, and CLI diagnostics (FH-023)

- Diagnosed a real `POST /coding/proposals` 400 on `phone-talkie`: Android/Flutter boilerplate (`pubspec.lock`, `local.properties`, `gradlew`, `*.iml`) consumed the 60-file scan budget (omitting 5 real files), `selected_file(create=True)` rejected new nested subfolders (such as `apps/receiver/test/...`), and `antigravity_adapter.py` hid timeout `stderr` messages.
- Excluded lockfiles (`*.lock`, `pubspec.lock`), machine/IDE/wrapper files (`local.properties`, `gradlew`, `gradlew.bat`, `gradle-wrapper.properties`, `*.iml`, `GeneratedPluginRegistrant.java`), and prioritized core source files over platform wrapper dirs in `scan_project`.
- Added `allow_missing_parents=True` for whole-folder creates and `decide()`/`recover()` parent directory creation (with rollback cleanup of newly created empty dirs) while preserving strict manual `+ missing/child.py` rejection.
- Hardened `antigravity_adapter.py` to capture `stderr`, report explicit timeout errors, and skip non-JSON stdout lines; added server-side logging on coding 400 responses in `api.py`.
- Updated `coding.html` and `coding.mjs` to place `#status` directly below the submit button with color-coded info/error/ok styling and dynamic **Model** placeholder text (`qwen3.5:4b` for Ollama, `Optional — leave blank for CLI default` for CLI adapters).
- Verified 86 Python tests (85 in sandbox + `test_hard_link_rejected` outside sandbox), 4 Node tests, `node --check`, and `phone-talkie` scan (`57/57` files, `0` omitted).

## Saved workspaces and project studio UI (FH-025)

- Resumed from 9ec0bcd, preserving the newer saved-proposal, whole-folder generation, nested creation, test-image and progress work. Added authenticated named workspace presets storing canonical folder, adapter and model in SQLite. Re-saving a folder updates its preset.
- Redesigned the coding page with workspace navigation, separate request and review panels, clearer empty states and responsive layouts. The existing 3D office remains the main office view.
- Verified in Opera that a ForgeHQ preset with Codex saves, survives reload and restores form fields when selected. Left that preset and the running app available for the owner. No coding request or project file change was made by this UI check.
- All 87 Python tests and four Node tests passed, including workspace authorization, persistence, updates and invalid folders. JavaScript syntax checks passed. Desktop visual inspection passed; smaller-screen CSS is included but has not yet received a dedicated visual pass.
- Next UI work can cover office task cards and workforce controls, workspace removal, and filtering proposals by the selected workspace.


## Immediate file previews and visible studio jobs (FH-026)

- The studio previously awaited a synchronous proposal request and bypassed scheduler employees, so work appeared invisible. Added authenticated metadata-only file previews on workspace selection/folder change, capped at 300 entries using the existing exclusions. Previewing does not read file contents or invoke an adapter; AI context selection still happens when generation starts.
- Added authenticated asynchronous studio job start/status endpoints with SQLite-persisted queued/reading/generating/validating/ready/failed states. One studio generation runs at a time. Browser polling runs every 750 ms; sessionStorage remembers the job for reload reconnection. Server restart marks unfinished jobs interrupted and directs users to saved proposals. Existing approval, isolated tests, and recovery flows are unchanged.
- The studio uses the existing GLB 3D office and an adapter-specific bot, driven by real job state: working during generation, reviewing with a pending proposal, idle after resolution. This is a studio job visualization, not reassignment of the scheduler's existing employees. Main office task workers retain their existing event-driven behavior.
- Removed the elapsed-time completion percentage and show indeterminate activity plus elapsed time. Status is adapter lifecycle progress, not token streaming or internal model reasoning. Long adapter generation may remain in that stage until its existing timeout.
- Verified in Opera: immediate ForgeHQ file list and Codex bot selection; a separate temporary server with a fake adapter showed working, survived page reload, and changed to reviewing with the expected diff. No real provider call or approval was made during browser verification. The user's regular server remains at port 8000.
- Validation: 90 Python tests (the Windows hard-link test requires execution outside the sandbox), four Node navigation/traffic tests, and JavaScript syntax checks. New tests cover preview exclusions/bounds/no content reads, authorization, asynchronous status while generation is blocked, concurrent request rejection, approval boundary, persisted results, failure and restart interruption.
- Remaining: studio cancellation controls, per-provider output streaming where supported, multi-worker studio scheduling, and shared main-office/studio assignment UX. Previewing very large or slow network folders still depends on filesystem enumeration speed.


## One shared office and integrated project work (FH-027)

- Corrected FH-026's separate studio-office UX. The main dashboard now contains one GLB office, local project cards, file preview/task composer, diff review, tests and approval. `/coding` redirects to `/#project-work`; the old standalone HTML is only a redirect. Root HTML uses `Cache-Control: no-store` to avoid stale dashboard shells.
- Added authenticated `GET /coding/jobs` activity summaries (no file contents/diffs), retaining folder/title for new jobs and deriving pending-review status from persisted review decisions. Main-office polling shows jobs across folders and after refresh. Unchanged snapshots do not rebuild interactive activity cards/camera options.
- Shared worker composition reuses an idle employee with the matching provider, otherwise adds a provider coding bot. Scheduled running/reviewing employees are never overwritten. The association is visual; standalone jobs do not acquire scheduler assignments, consume simulated quotas, or become covered by scheduler pause/stop. UI labels that control scope explicitly as scheduled tasks. Coding generation still has its existing timeout; standalone cancellation remains follow-up work.
- Redesigned the dashboard with a compact navigation rail, collapsed project creation, smaller headings, project cards, side-by-side task and review panels, collapsed file listing, and a shared live-activity area. Scoped coding busy controls to project work so camera/navigation and scheduler controls remain usable. Reentrant review actions are guarded while generation is active.
- Verified desktop layout in Opera. An isolated fake-adapter task in the main dashboard showed the real office canvas using `walk`, then `type`; refresh retained the running job, completion changed it to awaiting approval and displayed the diff in the same dashboard. The temporary source file remained unchanged. No real AI provider was invoked for this smoke test. Normal server is left running on port 8000.
- Validation: 91 Python tests (90 passed in sandbox; the hard-link test passed separately outside it), six Node tests, JS syntax and diff checks. Added assertions for cross-folder worker aggregation, working-over-review priority, idle-employee reuse without mutation or overriding a scheduled worker, activity authorization/approval resolution, redirect and unique DOM IDs/single office.
- Remaining UX: dedicated mobile visual pass, cancellation for standalone jobs, clearer true scheduler assignment from saved-folder tasks, and persisted activity history/pagination beyond the latest 50 jobs.
