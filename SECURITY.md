# Security

TrustRefund AI is a local demonstration. Use fictional records and a Gemini project on the free tier. Keep secrets in local environment variables or the ignored `.env`. Configure the direct key for Google's official endpoint. Avoid SDK debug logging and third-party tracing with policy or request data.

Use a local approval record that links the exact source hashes, corpus version and recipient to an actual permission decision. The record does not grant rights. Keep policy files, approval records and derived embeddings private until redistribution is separately cleared. Only load indexes created by a trusted operator.

Treat attachments and retrieved text as untrusted inputs. The demo API binds to loopback through Compose. The MCP bearer token is a development control. Public deployment requires authentication, session isolation, size limits, retention controls and operational monitoring. Keep health and identifying data out of any future on-chain event.

Report a suspected issue privately to the project maintainer with reproduction context and redacted logs. Rotate any exposed key and revoke affected access.
