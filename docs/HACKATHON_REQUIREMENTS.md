# Concordium Trusted Agents Hackathon — evidence checklist

## Submission status

The project owner reported that TrustRefund AI was submitted to the Concordium Trusted Agents Hackathon, organized by Encode Club, on 2026-12-09. The portal reportedly confirmed: “Success! Your submission has been saved.” This confirms a saved submission only; no judging, finalist, or award result is claimed. See the [submission record](HACKATHON_SUBMISSION.md).

The organizer's complete current rulebook and portal fields were not exported into this repository. The following table is a project-evidence checklist, not a certification that every official eligibility or judging criterion was satisfied.

| Project evidence area | Repository evidence | Boundary |
| --- | --- | --- |
| Concordium Testnet Agent Registry identity | [CIS-8004 token 1532, instance 12802,0, Agent Card and receipts](CONCORDIUM_IDENTITY.md) | Testnet only; public historical records, not Mainnet deployment |
| Verified by Concordium | Official verifier link in [identity evidence](CONCORDIUM_IDENTITY.md) | Agent identity is not end-user authentication or authorization |
| Concordium Agent Registry MCP | Read-only client in application code; integrated MCP smoke in the latest documented CI run | The client does not automatically sign or submit transactions |
| Cryptographic audit | [Private-event commitment design and historical RegisterData proof](CRYPTOGRAPHIC_AUDIT.md) | Only a salted commitment is anchored; the complete event and opening remain private |
| AI and reimbursement workflow | [Architecture](ARCHITECTURE.md), [synthetic scenarios](../scenarios/README.md) and evaluation documentation | Synthetic dataset and prototype scope; no production insurer or clinical decision authority |
| x402 | [Local HTTP 402 simulation](PAYMENTS.md) | No wallet, facilitator, real payment, or settlement |
| Dashboard and end-to-end presentation | [Dashboard guide](DASHBOARD.md) and [linked V2 video](HACKATHON_SUBMISSION.md) | Local synthetic browser recording; historical API/chain evidence is identified separately |

## External references

- [Concordium Developer Hub](https://www.concordium.com/build/developer)
- [Concordium agent technology](https://www.concordium.com/build/ai-agent-technology)
- [Concordium Agent Registry](https://agent-registry.concordium.com/)
- [Official Concordium dApp examples](https://github.com/Concordium/concordium-dapp-examples)

Recheck organizer instructions in the submission portal before making future claims about eligibility, format, judging or prize status. Do not infer those details from this project checklist.
