# Orchestration engine
## State machine
Task states: draft → queued → ready → running → reviewing → completed; branches blocked, awaiting_approval, checkpointed, failed, cancelled. Only scheduler transitions state. Dependencies must form a DAG; failed prerequisite blocks descendants. Lease tasks with expiry, heartbeat and attempt ID; reject stale results. Persist transitions atomically.
## Routing
Filter by project membership, capability, policy, account availability, data classification and budget. Rank remaining workers by task fit, available capacity and measured performance. Gemini handles volume; reserve ChatGPT for decisions and Codex for complex engineering. Manager proposes structured plan, scheduler validates. No recursive delegation outside configured hierarchy.
## Execution contract
Task packet: project_id, task_id, attempt_id, objective, acceptance criteria, dependency IDs, context references, allowed tools, workspace, deadline, budget and approval IDs. Result: status, summary, artifact hashes, test evidence, usage observation and next action. Treat outputs as data, never trusted commands.
## Limits
Proposed defaults: delegation depth 3, retries 2, review rounds 5, concurrent workers 4 (adjust to hardware), per-task timeout and finite request budget. Retry transient failures with backoff and jitter; never retry a refusal as a workaround. Manager cannot change runtime policy. Stop loops and require owner intervention.
