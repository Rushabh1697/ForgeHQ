# Provider research and Phase 0 evidence plan
Status: preliminary, not a completed current legal or technical audit. Official references below are starting points; verify current terms, regional eligibility, actual installed CLI versions, authentication and commercial rights before enabling each adapter.
- OpenAI consumer terms: https://openai.com/policies/terms-of-use/ ; Codex documentation: https://developers.openai.com/codex/ . Verify noninteractive subscription authentication, usage reporting, and whether manager workloads are authorized. ChatGPT web subscription is not an API entitlement.
- Gemini API terms: https://ai.google.dev/gemini-api/terms ; rate limits: https://ai.google.dev/gemini-api/docs/rate-limits . Verify free tier, data use, project billing and separate consumer entitlements. Antigravity CLI/SDK availability and permitted automation remain unverified.
- Anthropic consumer terms: https://www.anthropic.com/legal/consumer-terms . Claude Free is manual only until an authorized programmatic route is established.
- Ollama: https://docs.ollama.com/ . Verify installed Qwen model tag and model license locally.
- Orchestration references: https://docs.langchain.com/oss/python/langgraph/overview ; https://modelcontextprotocol.io/ . Evaluate durable execution, typed handoffs, isolation and tool authorization; frameworks do not confer provider access.
## Evidence record per adapter
Record source URL, retrieval date, exact relevant provision, supported version, account tier, auth method, permitted usage, quota visibility, data policy, commercial restrictions, test results and owner sign-off. Unknowns block automation. Recheck on provider/version changes and periodically before releases.
