# System architecture
Proposed stack: Tauri + React/TypeScript, Phaser 2.5D, Python/FastAPI sidecar, SQLite WAL, WebSocket events, Ollama and authorized adapters. Custom deterministic scheduler first; evaluate LangGraph only if needed. No cloud backend required.
```mermaid
flowchart TD
 UI[Office and professional UI] --> API[Local authenticated API]
 API --> S[Scheduler and state store]
 S --> M[Manager adapter]
 M --> S
 S --> P[Policy and quota gateway]
 P --> W[Isolated worker adapters]
 W --> S
 S --> E[Event stream]
 E --> UI
```
Bind sidecar to loopback with per-launch secret; validate origin and IPC commands; no arbitrary shell IPC. All manager calls also pass gateway (diagram simplified). Separate trusted control plane from untrusted model outputs. Persist state before dispatch; transactional outbox delivers ordered events; reconcile on restart. Git worktrees isolate changes but are not security sandboxes. Use restricted processes or containers with explicit mounts and egress controls. UI remains responsive when inference stalls.
