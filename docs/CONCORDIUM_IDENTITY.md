# Concordium Testnet identity

TrustRefund AI has an active public identity on Concordium Testnet. The supervisor coordinates the workflow. Triage, document processing and policy retrieval are internal components with distinct responsibilities. They do not currently have separate deployable identities.

## Verified Testnet registration

| Evidence | Value |
| --- | --- |
| Registry and entrypoint | `12802,0` · `CIS-8004.register` |
| Token ID and registry status at verification | `1532` · `Active` |
| Owner account | `3UicG1GAQtP4QVsY5ine35QtkjtUftom3JcsxoCTDB2T7kqawd` |
| Finalized transaction | [11db2d1f…61764d on CCDExplorer Testnet](https://ccdexplorer.io/testnet/transaction/11db2d1fb5f67a3f209cb93b63215c68770dc633f17308adb302576f9b61764d) |
| Registration block and fee | `8e6d4387525ead474b964cb894aab2e428cbd8565501ede72e8435a21f7629ab` · 20.007427 Testnet CCD |
| Finalized Agent Card update | [CIS-8004.setAgentURI on CCDExplorer Testnet](https://ccdexplorer.io/testnet/transaction/2a6758c59ac6d3c68b861abe33c197a2d3f55cbfef7523273a8ca11718421fdc) |
| Update block and fee | `aae33ec5a35605f9e790c64b68437136c66722381bd1c125c32bc5c1f18484d7` · 15.776159 Testnet CCD |
| Agent Card | [Current anchored card (2,543 bytes)](https://trustrefund-identity.allancavalcante141.workers.dev/badge-v1/agent-card.json) |
| Agent Card SHA-256 | `720bb41f7f40cbe513394ea746668e756c259d588bd9bb1c73b0c545fb5c4212` |
| Canonical badge address | `ccd:4221332d34e1694168c2a0c0b3fd0f27/cis-2:JyP9YeEngjHhvMPUu2xn9` |
| Badge verification | [Official Testnet verifier](https://agent-registry-mcp.concordium.com/v1/check-badge/JyP9YeEngjHhvMPUu2xn9?network=testnet) |

The official Testnet node returned the CIS-2 mint event for token `1532` and the `URIUpdated` event for the owner-signed Card update. Both transactions transferred 0 CCD to the contract. The official verifier returned `badge_valid: true` with an empty issues list.

Use the token ID, owner, current Agent Card URL and SHA-256 from this table for the four `TRUSTREFUND_AGENT_*` deployment pins. [Official badge verification](https://docs.concordium.com/en/mainnet/technical-reference/agent-registry/concordium-badge.html)

## Prepare a card and an unsigned registration

1. Install Concordium Wallet for Web, select Testnet, create a test identity and account using the Testnet identity provider, then select **Activity → Request CCD** for faucet funds. Keep the signing key in the wallet. Record only the public account address. [Official wallet and faucet setup](https://docs.concordium.com/en/mainnet/tutorials/setup-env.html)
2. For public hosting, create a free static project with Direct Upload and reserve its production HTTPS origin. Cloudflare Pages is one option that accepts a directory of static files without connecting a Git repository. Choose a stable path for the Agent Card. Publish only the generated card under that path after authorizing its release. [Direct Upload](https://developers.cloudflare.com/pages/get-started/direct-upload/) · [Free plan limits](https://developers.cloudflare.com/pages/platform/limits/)
3. Run `python -m app.tools.agent_cards --owner "$owner" --uri "$uri"` with the public account and exact final URL. The official builder returns a pre-mint card. Publish its exact bytes and retain the printed SHA-256. `python -m app.tools.agent_cards` without options prepares a local draft with no account, badge or URL.
4. Run `python -m app.tools.agent_registration --owner "$owner" --uri "$uri" --card identity-local/0.4.0/agent-card.json --sha256 "$hash"`. The tool checks local versus hosted bytes, the pinned Testnet contract, the sender and the exact serialized register parameters. It writes an unsigned handoff under `identity-local/`.
5. In a compatible external wallet connector, prepare an **Update contract** request using the handoff's sender, instance `12802,0`, receive name `CIS-8004.register`, raw bytes decoded from `parameter_hex`, suggested energy and zero transfer amount. Confirm the wallet is on Testnet and review the request before selecting **Sign & Submit**. The application exports a handoff file. It currently has no wallet UI or automatic broadcast.
6. After finalization, obtain the token ID from the mint result and retain the finalized transaction hash and Testnet explorer link from the wallet. Resolve the token with the Registry MCP and verify its active status, owner, URI and hash. To attach the token-specific badge, generate the new card version with `build_agent_badge`, host the exact new bytes and use an externally signed `setAgentURI` update to anchor the new hash. Recheck the badge, the hosted bytes and the active registry record. [Registry integration](https://docs.concordium.com/en/mainnet/how-to/integrations/agent-registry.html) · [Badge lifecycle](https://docs.concordium.com/en/mainnet/technical-reference/agent-registry/concordium-badge.html)

## Sensitive operations

Automatic insurer protocol creation requires an active Testnet identity that matches the four deployment pins in `.env.example`. The service checks the official registry and hashes the actual hosted card bytes before calling the insurer MCP. Missing pins, unavailable services, revoked or absent agents, and mismatched identity or bytes block automatic protocol creation. The pins authorize the deployed agent. Beneficiary authentication and application authorization remain separate concerns.
