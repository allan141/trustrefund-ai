# TrustRefund AI roadmap

Updated 2026-12-09 after submission to the Concordium Trusted Agents Hackathon.

## Delivery status

| Workstream | Progress | Evidence and acceptance |
| --- | ---: | --- |
| Prototype and dashboard | Complete | LangGraph reimbursement workflow, hybrid retrieval, deterministic rules, independent approvals, PostgreSQL multi-tenant persistence, and React/TypeScript dashboard are documented in the public repository. |
| Concordium Testnet identity | Complete for Testnet | CIS-8004 token `1532`, instance `12802,0`, current Agent Card and public receipts are documented in [Concordium identity](docs/CONCORDIUM_IDENTITY.md). No Mainnet claim. |
| Registry MCP and Verified badge | Complete for read-only Testnet checks | Official Registry MCP client, Agent Card, verifier and protocol smoke evidence are documented. Beneficiary/employee authentication remains separate. |
| Cryptographic audit demonstration | Complete for the documented Testnet example | One historical owner-signed `RegisterData` commitment was verified; full event and opening stay private. See [cryptographic audit](docs/CRYPTOGRAPHIC_AUDIT.md). |
| x402 feasibility and dashboard module | Complete as local simulation | HTTP 402 envelope and receipt simulation only; no wallet, facilitator, payment, chain settlement, or financial operation. See [payments](docs/PAYMENTS.md). |
| Official hackathon submission | **100% complete** | Owner reported Encode Club portal confirmation on 2026-12-09. Public record: [Hackathon submission](docs/HACKATHON_SUBMISSION.md). No judging outcome is claimed. |
| V2 video and public documentation | Complete | English 2:51.07 video link, real synthetic-workspace captures, updated README, submission record and this roadmap are published. The MP4 and internal production files remain local. |

## Production readiness

**Production readiness: pending.** Completion of the hackathon submission does not mean the application is ready for production use.

| Gate | Status / next acceptance evidence |
| --- | --- |
| Container security | Candidate PR CI passed in [run 48457851273](https://github.com/allan141/trustrefund-ai/actions/runs/48457851273); local scans of agent, MCP, dashboard, PostgreSQL, and integration-test images report 0 HIGH, 0 CRITICAL, and 0 secret detections. Verify the post-merge `main` run via the live CI badge before closing this gate. No scanner finding was suppressed. |
| Integrated security validation | Open. Re-run authorization, tenant isolation/RLS, prompt/tool abuse, secrets, concurrency and recovery checks on a reviewed candidate build. |
| Corpus and RAG index | Open. Obtain documented processing and redistribution authority for a selected corpus, build a compatible provider/model-pinned index, and validate retrieval. Keep the legacy SaúdeMais corpus/index excluded until its rights are confirmed. |
| Azure deployment and cost | Open. Review current offer, regional quotas and total operating cost, including post-credit continuity. Get explicit owner approval before provisioning any resource. |
| Concordium Mainnet | Not started. Mainnet identity, account, deployment and transaction behavior require separate approval and security review; Testnet evidence is not Mainnet readiness. |
| Real x402 settlement | Not implemented. Identify and validate an officially compatible facilitator, test asset/network support, replay protection, accounting and manual approval before any payment experiment. |
| Regulatory and privacy review | Open. Obtain qualified review of applicable healthcare, privacy, retention, data residency and operational obligations; no legal compliance certification is claimed. |
| User pilot | Not started. Define a supervised synthetic-to-authorized-data transition, clinical/operational boundaries, support, incident response and acceptance criteria before involving real users. |
| License and redistribution | Open for third-party dependency review. The owner confirmed authorship of the bootcamp-associated application code; this is not a blanket license grant. Review dependency and system package license terms. No project-wide open-source license is granted. |

## Historical engineering phases

The repository contains implementation and validation documentation for RAG/evaluation, PostgreSQL and distributed state, identity/secrets/observability, Azure Bicep preparation, dashboard delivery, cryptographic audit, and x402 feasibility. Those records include local reports that intentionally remain outside Git. Consult the public technical guides linked from [README](README.md) for current implementation contracts and limitations.

## Release policy

No `v1.0.0` release is declared. Create a release only after production gates have been assessed against a specific version and the container scan, integrated security evidence, corpus rights, deployment cost, and operator procedures have been approved. Until then, describe this project as a hackathon prototype and decision-support demonstration.
