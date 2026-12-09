# Hackathon submission record

## Submission status

| Field | Record |
| --- | --- |
| Project | TrustRefund AI |
| Hackathon | Concordium Trusted Agents Hackathon |
| Organizer | Encode Club |
| Submitted | 2026-12-09, as reported by the project owner |
| Status | Submitted |
| Portal confirmation | The owner reported the portal message: “Success! Your submission has been saved.” |
| Judging result | Not available; no finalist, award, or acceptance claim is made |

The confirmation is owner-reported and is not a portal export or independent verification. This document records the submission, not a judging outcome.

## Public project materials

- Repository: [allan141/trustrefund-ai](https://github.com/allan141/trustrefund-ai)
- English demo video V2: [Google Drive](https://drive.google.com/file/d/1dVSRl8PcbHcRHAxY5VkRK3_H79N07zNW/view?usp=sharing)
- Video thumbnail: [docs/images/demo-thumbnail-v2.jpg](images/demo-thumbnail-v2.jpg)
- Current Concordium Testnet Agent Card: [badge-v1/agent-card.json](https://trustrefund-identity.allancavalcante141.workers.dev/badge-v1/agent-card.json)
- Official badge check: [Verified by Concordium Testnet verifier](https://agent-registry-mcp.concordium.com/v1/check-badge/JyP9YeEngjHhvMPUu2xn9?network=testnet)

The public Google Drive link was checked read-only during the documentation preparation. The V2 video is 171.07 seconds (2:51.07), Full HD 1920×1080, H.264 with AAC audio and burned-in English captions. Its local MP4 is intentionally not versioned in this repository.

## Project description

TrustRefund AI is a Portuguese-language reimbursement decision-support prototype. Its FastAPI backend coordinates a LangGraph workflow with hybrid policy retrieval, deterministic eligibility and calculation rules, synthetic insurer MCP tools, independent human approval, tenant-aware persistence, and a private cryptographic audit trail. It provides a dashboard for claims, approvals, agent identity, audit evidence, and a clearly labeled local x402 simulation.

This summary is the repository's public description, not a verbatim copy of the portal's Submission Details fields. The exact form contents were not supplied for comparison.

## Concordium components and evidence

- **CIS-8004 Agent Registry:** token `1532`, contract instance `12802,0`, Concordium Testnet.
- **Public Agent Card:** the card linked above; recorded size 2,543 bytes and SHA-256 `720bb41f7f40cbe513394ea746668e756c259d588bd9bb1c73b0c545fb5c4212`.
- **Verified by Concordium:** linked official Testnet badge verifier. The badge asserts the agent identity and Card association; it is not beneficiary authentication or employee authorization.
- **Registry MCP:** the application has a read-only client for the official Concordium Agent Registry MCP endpoint. The latest recorded CI integrated protocol smoke passed.
- **Cryptographic audit:** one historical, owner-signed `RegisterData` Testnet transaction anchors a salted commitment for a synthetic audit event. The event and opening remain private.

Public receipts: [CIS-8004 registration](https://ccdexplorer.io/testnet/transaction/11db2d1fb5f67a3f209cb93b63215c68770dc633f17308adb302576f9b61764d), [Agent Card URI update](https://ccdexplorer.io/testnet/transaction/2a6758c59ac6d3c68b861abe33c197a2d3f55cbfef7523273a8ca11718421fdc), and [audit RegisterData commitment](https://ccdexplorer.io/testnet/transaction/f851f5713f4d9855b09091d44119e54499d1c9ceffef45b752a8c5c66d81b73c). The public Agent Card and badge verifier returned successful read-only HTTP responses when checked during this documentation update. No blockchain transaction was created for this documentation release.

## Demonstration evidence boundaries

The dashboard footage is a real recording of a local authenticated browser session with synthetic workspace data. It shows Overview, claims, identity, commerce, audit, and approvals. It does not show an AI Assistant capture. The browser recording was read-only; it did not submit an approval, payment, or blockchain transaction.

The narrated BRL 200.00 receipt and BRL 120.00 deterministic result with policy references, cross-beneficiary refusal, and a separate human approval are historical synthetic API demonstrations documented in the local V2 production notes. They were not executed as part of the recorded browser session. The video presents Concordium registration, URI update, badge, and audit anchor as historical Testnet evidence, not actions performed during recording. x402 is only a local HTTP challenge/receipt simulation and has no payment, wallet, facilitator, or settlement.

## Components and limitations

The implemented project components include FastAPI, LangGraph, hybrid RAG, Gemini as a configured external model provider, a synthetic insurer MCP service, deterministic reimbursement rules, human approval controls, PostgreSQL tenant isolation, Concordium Testnet CIS-8004 and Registry MCP read checks, and a React/TypeScript dashboard. The CI RAG fixture uses deterministic synthetic test embeddings, not Gemini. External Gemini use requires a configured operator key and an authorized corpus.

Not claimed as implemented: Concordium Mainnet, Concordium ID/Verify and Access, Protocol-Level Tokens, sponsored transactions, live x402 settlement, a public production service, or automatic blockchain signing.

Production gates remain: remediate container findings; complete integrated security validation; establish a corpus/index with explicit processing rights; verify Azure costs and configuration before any deployment; perform regulatory and privacy review; validate Mainnet separately if authorized; verify a real x402 facilitator before offering settlement; and run an approved pilot with real users only after those gates.

## Technical evidence

The initial documentation commit `219296730b234a2c52a9a6d6683425c2e20102de` was checked in [TrustRefund CI run 48429898787](https://github.com/allan141/trustrefund-ai/actions/runs/48429898787) on 2026-12-09. Python tests, frontend/browser checks, Bicep, and the integration checks through MCP passed. The run failed at Trivy container scanning: 77 findings (76 HIGH, 1 CRITICAL) in the agent image. See [the detailed README validation table](../README.md#validation-status) and [the integrated job log](https://github.com/allan141/trustrefund-ai/actions/runs/48429898787/job/148753373019). These results describe that run only and are not a re-run of the current checkout.
