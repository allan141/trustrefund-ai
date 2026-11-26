# Architecture

FastAPI accepts Portuguese chat and attachment payloads behind tenant-scoped authorization. LangGraph coordinates triage, document extraction, policy retrieval, and a deterministic reimbursement calculation or escalation. In-memory checkpoints are scoped by organization and subject. The existing HTTP and MCP field names are preserved.

| Component | Role | Status |
| --- | --- | --- |
| Gemini Developer API | Chat, structured extraction, policy reasoning, embeddings and evaluation judge | Real external integration, live verification pending |
| LlamaIndex and BM25 | Dense and lexical search fused by reciprocal rank fusion and reranked deterministically | Local runtime, authorized production-size rebuild pending |
| Insurer MCP | Eligibility, claim history and approved protocol operations | Private local simulator |
| Concordium | Agent trust and cryptographic audit | Token 1532 and a finalized synthetic audit proof on Testnet |
| Dashboard and x402 | Demonstration and optional settlement | Planned |

The index and corpus are mounted separately. Runtime validates the provider, model, dimensions, document hashes and corpus version before enabling policy retrieval. Model-proposed citation identifiers are checked against retrieved text. This validates textual support for an identifier; semantic entailment and effective-date accuracy require benchmark evidence.

See the [security architecture](SECURITY_ARCHITECTURE.md) and [cryptographic audit trail](CRYPTOGRAPHIC_AUDIT.md) for access boundaries, storage and approval workflows.
