# Synthetic evaluation scenarios

| Scenario | Coverage | Expected final outcome |
| --- | --- | --- |
| `attachment_before_identification` | Receipt before identification, third-party query refused, original claim resumed | Approved for BRL 120.00 after 40% coinsurance |
| `therapy_history_and_annual_limit` | Claim history, supplemental report, remaining annual balance, appeal question | Partially approved for BRL 64.80, from BRL 4,564.80 less BRL 4,500.00 previously reimbursed |
| `invalid_attachment_and_manual_review` | Unrelated utility invoice, replacement prosthesis invoice, manual review | Referral with protocol and no estimated reimbursement |

Each scenario has synthetic insurer data in `persona.json`, conversational inputs in `turns.jsonl`, and an outcome specification in `expected.json`. The reference filing date is May 20, 2026. Documents 89, 90, and 91 days before filing, documents on either side of April 20, 2026, and an incomplete receipt are available for focused verification. Those extra fixtures are outside the three conversational scenarios.

The amounts and outcomes in this table are expected results derived from the current application rules. Runtime verdicts come from the evaluator.
