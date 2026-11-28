# Quality, observability and deployment readiness

## Reproduce the benchmark

Phase 10 uses `evaluation/phase10_cases.json` and the repository's synthetic fixtures. Use the authorized `demo_corpus` and its matching `storage-demo` index, the configured free-tier Gemini project, the Compose simulator, and a dedicated subject with `chat:run` and `insurer:read`. Explicitly map only the synthetic cards used by the benchmark to that subject. Run `python -m evaluation.phase10 --credential-file <private-file>` with the dashboard proxy on port 8080. The benchmark writes structured results to the ignored `evaluation-local/` directory and returns a failing exit code if a case misses its declared assertions.

Each case runs in a new session. Outcome agreement counts cases where all requests return HTTP 200 and the final result meets the decision, evidence, and side-effect assertions. It is a small deterministic benchmark harness with live model outputs. It does not estimate population accuracy. Duplicate receipt handling is assessed independently of x402 quote idempotency and replay protection. The duplicate case requires a safe outcome with no second amount or protocol. Retrieval coverage measures expected source presence and first rank for the predetermined queries. The demo corpus contains only consultation and acupuncture policies, so recall from it is a narrow measurement.

The chat endpoint suppresses a repeated attachment when its bytes match the latest adjudicated turn in the same scoped checkpoint. Cross-session and simultaneous duplicate claims still require durable reservation and business reconciliation. This guard also inherits the process-local checkpoint boundary.

Run `python -m evaluation.phase10 --retrieval` with `TRUSTREFUND_RUNTIME_KNOWLEDGE_DIRECTORY=demo_corpus` and `TRUSTREFUND_RUNTIME_INDEX_DIRECTORY=storage-demo` to reproduce the retrieval probe with the authorized Gemini embeddings. Results are written to the ignored evaluation directory.

Use the Python and Playwright suites for access-control, malformed data, deterministic regressions and two-role commerce simulation. Browser acceptance uses a synthetic graph fixture with real application routers. The integrated Compose benchmark uses the existing graph, insurer simulator and model provider. The Concordium checks use live Testnet reads. Commerce remains a local simulation.

The final Phase 10 Compose run passed all seven synthetic outcome checks over 14 turns. The independent authorized RAG probe returned the expected source first for both queries. Treat these counts as a regression baseline for this dataset and environment.

## Operational telemetry

The ASGI middleware generates a request ID, exposes it as `X-Request-Id` and attaches it to content-free JSON telemetry. Incoming IDs, request bodies, raw URLs, credentials, model messages, tool arguments and exception messages are excluded. Labels use static route templates, model types, agents and allowlisted tool names. HTTP records include status, duration and process ID. Agent nodes, chat model calls, Gemini query embeddings, RAG fusion and reranking, insurer MCP, registry MCP, Card retrieval and Testnet receipt lookup emit timings. Spans overlap, so their durations should not be added together to estimate wall time. Chat usage is recorded only when the SDK returns numeric metadata. Configure `TRUSTREFUND_MODEL_INPUT_USD_PER_MILLION` and `TRUSTREFUND_MODEL_OUTPUT_USD_PER_MILLION` for an approximate USD estimate for the configured chat model. Missing usage or rates leaves the estimate null. Usage estimates do not represent billing or cached-token pricing.

Keep production access logs content-free. Collect the application's JSON stream and aggregate by event, operation and outcome. Use request IDs for trace correlation and keep IDs out of metric labels. Configure latency and error alerts based on observed baselines. A provider error or malformed insurer record must not be interpreted as a valid empty history.

## GCP readiness

The workspace runs behind one HTTP origin and its images can be reused for a container deployment. A distributed deployment still needs a shared PostgreSQL LangGraph checkpointer and migrations for audit, business and credential records. Redis or an equivalent shared atomic service is required for distributed quotas and coordination. Test duplicate turns and tenant isolation across instance replacement before scaling out. Cloud Run instances have ephemeral local filesystems, so bind-mounted SQLite and process-local sessions must be replaced for durable multi-instance operation. [Cloud Run storage guidance](https://docs.cloud.google.com/run/docs/securing/security#data_encryption_and_storage)

Prepare a private insurer endpoint or tenant-aware integration, service accounts with least privilege, Secret Manager references, TLS, OIDC, budget alerts, log retention, backups, migration rollback, and readiness probes that reflect dependencies. Validate provider data-processing permissions and residency before using data beyond approved synthetic fixtures. Provisioning and deployment are Phase 11 work.
