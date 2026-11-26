# Insurer MCP simulator

The local service implements the insurer's eligibility, claim history, and protocol tools over streamable HTTP. Tool names and response fields follow the existing Portuguese contract. The registry and protocols are for local synthetic scenarios. Protocols are held in process memory.

From the repository root, run `docker compose up mcp`. The endpoint is `http://localhost:9000/mcp`. Compose configures a local bearer token shared with the agent. To run directly after installing `mcp/requirements.txt`, add the repository's `mcp/` directory to `PYTHONPATH` and run `python -m insurer_simulator.server`.

| Variable | Simulator behavior |
| --- | --- |
| `MCP_OPERADORA_DADOS` | Directory of scenario `persona.json` files or a JSON registry, defaults to `./scenarios` |
| `MCP_OPERADORA_TOKEN` | Optional server-side bearer token. The agent requires a configured token |
| `MCP_OPERADORA_ESQUEMA` | Eligibility payload version, `v1` or `v2` |
| `MCP_OPERADORA_HOST` | Listener, defaults to `127.0.0.1` |
| `MCP_OPERADORA_PORT` | Listener port, defaults to `9000` |

For a real insurer, configure a separately authorized service implementing the same MCP contract using `MCP_OPERADORA_URL` and `MCP_OPERADORA_TOKEN`. Compose targets the simulator.
