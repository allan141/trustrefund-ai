# Evaluator demonstration runbook

## Scope and safety

Use only the tracked synthetic scenarios and the independently authored `demo_corpus`. Do not select the private SaúdeMais corpus or its derived index. Model-backed retrieval requires a locally configured free-tier Gemini key and sends selected synthetic policy text to Google's API. Skip that path when provider access or quota is unavailable; do not describe a fixture response as a live model result. x402 is only a local simulation. Concordium interactions are Testnet reads; any blockchain transaction needs the owner's separate wallet review and signature.

## Suggested 8-minute walkthrough

1. Start the local stack using the password and RLS key procedure in [PostgreSQL operations](POSTGRESQL_OPERATIONS.md). Confirm `GET /health/live` and `/health/ready` before opening the dashboard at `http://localhost:8080`.
2. Sign in with a synthetic operator credential created locally using `python -m app.tools.credentials`. Never paste credentials into slides, terminal recordings, browser screenshots, chat, or GitHub. Keep the credential in a private local file and clear it after the demonstration.
3. Open the Assistant and select a synthetic scenario documented in `scenarios/README.md`. Show the answer's cited policy references and deterministic reimbursement calculation. Distinguish a live Gemini/RAG result from the deterministic Playwright fixture.
4. Show a case requiring review and switch to a separately issued analyst identity. Review the exact request and approve or reject it. Explain that the backend enforces the role and approval boundary.
5. Open Audit Trail and show a synthetic event summary, commitment, and confirmation state. The chain contains only a salted cryptographic commitment; the event and opening remain off-chain.
6. Open Agent Identity and use the public Testnet Agent Card, official badge verifier, and CCDExplorer links from [Concordium identity](CONCORDIUM_IDENTITY.md).
7. If desired, open Agent Commerce and state that the receipt and access challenge are simulated locally. No funds are charged or settled.

## Recovery and shutdown

If Gemini, Concordium, PostgreSQL, or MCP is unavailable, show the appropriate unavailable/error state and use the local deterministic frontend fixture only when clearly identified. Do not retry a wallet submission because a confirmation is delayed. Stop services with `docker compose down`; this stops containers and keeps the named database volume. Do not remove volumes as part of a demo shutdown.

There is no hosted demonstration URL at this time. The GitHub screenshot is a static capture of synthetic Overview data, not evidence that a public deployment exists.
