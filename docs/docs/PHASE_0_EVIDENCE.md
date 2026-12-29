# Phase 0 evidence

Checked 2026-12-29 on Windows. Phase 0 remains open pending account-specific verification and owner approval. Local sign-in status indicates the CLI's reported authentication state. It does not establish plan, active allowance, authorized data classes or approval to run models.

## Workspace and test status

All 21 entries in the downloaded `ForgeHQ_docs.zip` matched the local design documents before this update. The workspace contained no application source or prototype test suite. Searches in the workspace, local projects, Downloads, Desktop, Documents, attachments and available temporary and OneDrive locations did not find the starter ZIP, the backend entry point or its tests. Python 3.12.10, Node.js 26.14.0 and npm 11.21.3 are available.

Subsequent starter import reproduced all nine original tests and the five-task simulation on this machine. The synthetic adapter contract now has six additional tests. No provider prompts, billing changes or installations were performed.

## Provider checks

| Employee and route | Local observation | Official documentation and remaining gate |
| --- | --- | --- |
| ChatGPT manager | Manager integration and entitlement unverified | Keep manual handoff as the baseline. Consumer terms restrict programmatic extraction. A supported Codex route requires its own review for manager workloads. [OpenAI Terms of Use](https://openai.com/policies/terms-of-use/) |
| Codex CLI | 0.179.0. `codex login status` reported ChatGPT sign-in. | OpenAI documents `codex exec` for scripted runs and points to account usage settings and interactive `/status` for limits. Confirm plan, allowed workload and data classes, and cost controls before approval. Treat quota telemetry as unknown until a supported source is verified for this account. [Non-interactive mode](https://learn.chatgpt.com/docs/non-interactive-mode), [Codex plan and usage](https://help.openai.com/en/articles/11369540-using-codex-with-your-chatgpt-plan) |
| Gemini research | Legacy `gemini` command was absent from PATH. Google AI plan and manual access were unverified. | Google identifies Antigravity as the successor to Gemini CLI. Keep manual research as the baseline until a supported account path is verified. If both roles later use the same Antigravity account and allowance, map them to the same quota group. [Gemini CLI migration](https://geminicli.com/) |
| Gemini Developer API | Project, billing and key status unverified. | API limits are per project. Under the unpaid-service terms, Google can use submitted content for product improvement and human reviewers may see it. Keep this route disabled pending approved data handling and a verified zero-spend setup. [API terms](https://aistudio.google.com/docs/terms), [rate limits](https://aistudio.google.com/docs/rate-limits) |
| Antigravity CLI | 1.6.5. `agy login --status` reported signed out. | Google's terms permit headless use through the unmodified official harness, including from another tool, subject to the applicable account terms. Google documents `agy usage --json` for supported account types. Confirm plan, telemetry and data settings, and verify AI-credit fallback is off before activation. [Antigravity terms](https://antigravity.google/terms/), [quota command](https://antigravity.google/docs/cli/commands/usage/), [credit controls](https://antigravity.google/docs/cli/credits/) |
| Claude Free | Claude Code 2.1.353 is installed. Account access was unverified. | Keep the Free role manual. The Claude Code quickstart lists eligible subscriptions, Console and supported provider accounts. Anthropic's consumer terms limit automated access to expressly permitted routes. [Claude Code quickstart](https://code.claude.com/docs/en/quickstart), [consumer terms](https://www.anthropic.com/legal/consumer-terms) |
| Qwen on Ollama | Client 0.40.25. Found a local `qwen3.5:4b` manifest. The Windows auto-start attempt returned access denied and the loopback tags endpoint refused the connection. | The published tag lists Apache 2.0. Verify the local model and its license, then test a loopback-only Ollama instance in local-only mode with one synthetic office task after approval. Restrict Qwen to non-coding duties by default. [Published model](https://ollama.com/library/qwen3.5%3A4b), [Ollama local-only mode](https://docs.ollama.com/faq) |

## Office asset inspection

- All 90 GLBs passed glTF 2 container header, length, chunk and JSON checks. The set includes eight characters, 17 shared motions and 65 modular office pieces and accessories. These checks cover file structure, with visual rendering and licensing still to be verified.
- Each character includes 17 embedded motions driven by named nodes. The clip names match the motion manifest, shared track counts match their declarations, and embedded channels reference valid node and sampler indices. The CEO model lacks the shared rear-leg targets `leg_bl` and `leg_br` used by `walk`, `sit_down`, `stand_up`, `type` and `carry_walk`. Use the embedded clips for the first renderer trial to avoid binding those shared tracks to the CEO.
- The first inspection found an empty `assets/rooms` folder. The completed pack now includes a 14 × 10 m room layout, a cutaway, a top-down blueprint and all nine zone previews. The 101 placements reference 38 model IDs, all present in the manifest. The pack validator ran on a temporary copy and reported zero errors and warnings. The renderer decision remains open pending a trial that plays an embedded clip in response to a backend event.

## Remaining release gates from the starter

- Confirm account eligibility, actual allowances, geographic availability and the data treatment for the intended workloads. Review applicable privacy obligations before processing client data.
- Verify sandbox isolation, credential storage, approval enforcement and cancellation with the approved runtime before enabling live work. Obtain owner approval for live calls or cloud data transfers and verify the INR 0 spending ceiling.
- Verify commercial and redistribution rights for the intended release, including assets, models and dependencies. [Asset licensing policy](ASSET_LICENSING.md), [OWASP AI Agent Security Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/AI_Agent_Security_Cheat_Sheet.html)
