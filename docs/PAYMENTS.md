# Agent-to-agent payments

## Feasibility decision

The official `@x402/concordium` package implements the x402 v2 HTTP flow with the Concordium `exact` scheme. The V1 in its documentation describes the sponsored Concordium transaction format. The package documents native CCD in atomic microCCD and PLTs with asset-specific precision. Testnet CCD is available through the wallet faucet under its eligibility rules. Test PLTs require issuance or distribution by an issuer. A facilitator must advertise its sponsor account through the supported-capabilities response, verify sender authorization and transaction terms, add its sponsor signature, fund the fee, broadcast, and await finality. The earlier Concordium Verify & Pay overview illustrates a different, transaction-hash-based flow. Use the official mechanism package and v2 HTTP transport as the technical references. [Official mechanism](https://github.com/x402-foundation/x402/tree/main/typescript/packages/mechanisms/concordium) · [HTTP transport](https://github.com/x402-foundation/x402/blob/main/specs/transports-v2/http.md)

Official support exists. The default x402.org facilitator does not list Concordium. A deployment-compatible, free Testnet facilitator together with an operator-only signing and submission flow was not verified in this phase. The documented SDK example signs automatically at the sender and facilitator and requires signer credentials. Under the project's manual-approval and key-handling constraints, the local implementation simulates the v2 HTTP envelope with an explicitly simulated scheme. It has no wallets, chain recipient, facilitator URL or transaction submission. A standalone CCD transfer would not demonstrate the official sponsored x402 scheme. [Facilitator network support](https://github.com/x402-foundation/x402/blob/main/docs/core-concepts/network-and-token-support.mdx)

The deployable service candidate is synthetic document fixture verification. A consumer requests a known fixture and receives a deterministic schema and required-field check. The endpoint accepts only fixture selectors. It has no access to claim adjudication, insurer protocols or patient documents.

## Local flow

Payments are disabled by default. For the host demonstration, configure `TRUSTREFUND_PAYMENTS_MODE=simulation` and `TRUSTREFUND_PAYMENTS_DB=payments-local/quotes.sqlite3`. Run the local API on `http://127.0.0.1:8000` with a supported synthetic index. The advertised resource is fixed to that origin and does not use the request's Host header.

1. Provision two credentials for different subjects in the same organization using the [credential CLI](SECURITY_ARCHITECTURE.md). Use role `consumer` with `commerce:consume` and role `commerce_approver` with `commerce:approve`.
2. Set the consumer bearer in the private client environment as `TRUSTREFUND_CONSUMER_TOKEN`. Run `python -m app.tools.commerce_demo --operation <uuid>`. The consumer requests `POST /commerce/v1/synthetic-verification` with `Idempotency-Key` and the fixture name. It receives HTTP 402 with a base64 `PAYMENT-REQUIRED` envelope.
3. The separate approver uses their bearer to send `PUT /commerce/v1/simulation/quotes/<quote-id>/approve` within 120 seconds. This is approval of a simulation, with no funds or signature. An integration test can stand in for the approver using a separate test credential.
4. Run the consumer command again with the same UUID and `--resume`. It sends the selected requirement and quote in `PAYMENT-SIGNATURE`. The response returns the deterministic report and a `PAYMENT-RESPONSE` receipt with a `sim:` identifier. The local scheme is intended for this demo client. Standard wallets and facilitators cannot settle it.

The report links the official badge for token 1532 for independent identity discovery. The badge verifies the existing Testnet identity and Agent Card. It does not attest to a local quote, represent a payment address, or prove settlement.

## Threat model and recovery

- Auth and scope checks precede quote processing. Quotes bind the organization, subject, fixture and idempotency key. A different organization cannot approve a quote or use its proof. The approver must be a different subject.
- Quotes expire. Invalid terms, wrong quote IDs and malformed envelopes cannot unlock the fixture. Verification failure leaves an approval available for retry until expiry. An expired operation needs a new key.
- A transactional compare-and-set makes the approved-to-settled transition once. Identical, authenticated retries return the same simulated receipt and deterministic result. Reusing an idempotency key with a different fixture fails. SQLite supports isolated local use; PostgreSQL supports shared quote state. The simulation never debits a balance.
- The verifier interface can be replaced independently of authentication and the quote store. A real adapter also needs persistent unique transaction IDs, durable settlement and reconciliation states, and a reviewed integration with an approved sponsor. Test finality, replay across tenants and retries after ambiguous settlement before exposing a real offer. No real payment integration is present.

Document verification, schema checks and evidence validation are future per-request offerings. Commercial deployment would require pricing and billing rules, independently verified payout identity and explicit cost controls. Phase 09 can use the local demonstration without depending on a payment facility.
