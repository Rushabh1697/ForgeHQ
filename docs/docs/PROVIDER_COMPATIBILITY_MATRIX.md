# Provider compatibility matrix
| Employee | Intended connection | Initial status | Work |
|---|---|---|---|
| ChatGPT Plus | Manual manager handoff; authorized automation if verified | Blocked for unattended use | Decisions, planning, review |
| Gemini Pro | Manual or supported subscription adapter | Verify | Research, analysis, planning |
| Gemini API | Official free-tier API, separate entitlement | Verify cost and data terms | High-volume eligible tasks |
| Antigravity | Official installed CLI if supported | Verify | Primary coding/testing |
| Codex | Official CLI if account and workload permitted | Verify | Advanced coding/debugging |
| Claude Free | Manual handoff | Manual only | Short reviews, simple planning |
| Qwen 4B | Local Ollama API | Verify installed model | Summaries, classification, logs; no coding |

Adapter manifest: provider, model, auth mode, account/quota group, capability flags, allowed data classes, cost ceiling, evidence version, health and telemetry support. Implement discover, health, submit, poll, cancel, checkpoint and usage methods; unsupported operations return explicit unsupported status. Never fabricate telemetry. Manual handoffs display a sanitized packet and accept pasted output with provenance.
