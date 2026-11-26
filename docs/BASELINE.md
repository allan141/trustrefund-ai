# Validation baseline

## Free-tier execution

Google lists standard free-tier text input and output for Gemini 2.5 Flash-Lite and Gemini 3.5 Flash-Lite, and standard text embeddings for Gemini Embedding and Gemini Embedding 2. Direct API defaults are `gemini-3.5-flash-lite` and `gemini-embedding-001`. Google limits access to the 2.5 family to existing active users. Free-tier data handling can include service improvement, so only send content approved for those terms. [Pricing](https://ai.google.dev/gemini-api/docs/pricing) · [Terms](https://ai.google.dev/gemini-api/docs/terms) · [Deprecations](https://ai.google.dev/gemini-api/docs/deprecations#gemini-2.5-flash-models)

Check active requests per minute, input tokens per minute and requests per day in the free-tier project before running. Limits depend on the project, model and tier. Use sequential runs and begin with the synthetic smoke test, then one scripted scenario. Record the effective quotas alongside any live run. [Rate limits](https://ai.google.dev/gemini-api/docs/rate-limits)

## Measurements

Run `python -m app.llm` for a synthetic chat and embedding smoke test. It records latency, reported chat usage and vector dimension. Run `python -m evaluation --scripted --scenario attachment_before_identification` after starting the authorized stack. Record the suite score, outcome accuracy and per-turn client latency; the evaluator excludes simulated beneficiary and judge time from chat latency. Never infer the application's total token consumption from the smoke test.

Keep fixture-based tests separate from live provider metrics. The scenario suite is distinct from the original upstream assessment. See the Phase 01 report for measured results and blockers.
