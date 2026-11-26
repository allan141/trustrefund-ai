"""Streamable HTTP MCP server backed by synthetic records."""

from __future__ import annotations

import hmac
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

from .registry import Registry
from .schema import beneficiario as montar_beneficiario

DEFAULT_REGISTRY = "./scenarios"


def _config() -> dict[str, Any]:
    return {
        "dados": os.getenv("MCP_OPERADORA_DADOS", DEFAULT_REGISTRY),
        "token": os.getenv("MCP_OPERADORA_TOKEN", ""),
        "esquema": os.getenv("MCP_OPERADORA_ESQUEMA", "v1").lower(),
        "host": os.getenv("MCP_OPERADORA_HOST", "127.0.0.1"),
        "port": int(os.getenv("MCP_OPERADORA_PORT", "9000")),
    }


class InsurerSimulator:
    """Estado do servidor: cadastro carregado e protocolos abertos na execução."""

    def __init__(self, cadastro: Registry, esquema: str):
        self.cadastro = cadastro
        self.esquema = "v2" if esquema == "v2" else "v1"
        self._protocolos: dict[str, dict] = {}
        self._sequencia = 0

    def create_protocol(self, carteirinha: str, payload: dict) -> dict:
        self._sequencia += 1
        numero = f"2026{self._sequencia:07d}"
        registro = {
            "protocolo": numero,
            "carteirinha": carteirinha,
            "aberto_em": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "status": "EM_ANALISE",
            "payload": payload,
        }
        self._protocolos[numero] = registro
        return {k: v for k, v in registro.items() if k != "payload"}


def build_server(cfg: dict[str, Any] | None = None) -> tuple[FastMCP, InsurerSimulator]:
    cfg = cfg or _config()
    if not cfg["token"]:
        raise ValueError("Configure the insurer service credential.")
    cadastro = Registry.load(cfg["dados"])
    estado = InsurerSimulator(cadastro, cfg["esquema"])

    mcp = FastMCP(
        "trustrefund-insurer-simulator",
        instructions=(
            "Cadastro de beneficiários da operadora. Use `consultar_beneficiario` para "
            "plano, adesão e sessões de terapia; `consultar_historico` para os pedidos "
            "anteriores; e `abrir_protocolo` quando o caso precisar de análise humana."
        ),
        host=cfg["host"],
        port=cfg["port"],
        stateless_http=True,
    )

    @mcp.tool()
    def consultar_beneficiario(carteirinha: str) -> dict:
        """Dados cadastrais do beneficiário: plano, adesão, sessões e situação.

        O CPF sai sempre mascarado — o cadastro nunca devolve o número inteiro.
        """
        b = estado.cadastro.lookup(carteirinha)
        if b is None:
            raise ValueError("Beneficiário não localizado.")
        return montar_beneficiario(b, estado.esquema)

    @mcp.tool()
    def consultar_historico(carteirinha: str) -> dict:
        """Últimos pedidos de reembolso do beneficiário, do mais antigo ao mais recente."""
        b = estado.cadastro.lookup(carteirinha)
        if b is None:
            raise ValueError("Beneficiário não localizado.")
        return {"carteirinha": b.carteirinha, "pedidos": b.historico}

    @mcp.tool()
    def abrir_protocolo(carteirinha: str, payload: dict) -> dict:
        """Abre protocolo para análise humana e devolve o número gerado.

        Use quando o caso não puder ser decidido de forma automatizada. O
        `payload` é livre: registre nele o que o analista precisa saber.
        """
        b = estado.cadastro.lookup(carteirinha)
        if b is None:
            raise ValueError("Beneficiário não localizado.")
        return estado.create_protocol(b.carteirinha, payload)

    _require_token(mcp, cfg["token"])

    return mcp, estado


def _require_token(mcp: FastMCP, token: str) -> None:
    """Validate the simulator bearer token when configured."""
    from starlette.middleware.base import BaseHTTPMiddleware
    from starlette.responses import JSONResponse

    expected = f"Bearer {token}".encode()

    class Portador(BaseHTTPMiddleware):
        async def dispatch(self, request, call_next):
            if request.url.path.rstrip("/").endswith("/saude"):
                return await call_next(request)
            received = request.headers.get("authorization", "").encode()
            if not hmac.compare_digest(received, expected):
                return JSONResponse({"erro": "token ausente ou inválido"}, status_code=401)
            return await call_next(request)

    mcp.settings.__dict__.setdefault("_middleware", None)
    original = mcp.streamable_http_app

    def app_com_token():
        app = original()
        app.add_middleware(Portador)
        return app

    mcp.streamable_http_app = app_com_token  # type: ignore[method-assign]


def main() -> int:
    cfg = _config()
    try:
        mcp, estado = build_server(cfg)
    except (FileNotFoundError, ValueError) as erro:
        print(f"erro ao carregar o cadastro: {erro}", file=sys.stderr)
        print("Set MCP_OPERADORA_DADOS to a scenario registry directory or JSON file.",
              file=sys.stderr)
        return 2

    origem = Path(cfg["dados"]).expanduser().resolve()
    print(f"cadastro: {len(estado.cadastro)} beneficiário(s) de {origem}")
    print(f"esquema:  {estado.esquema}")
    print(f"token:    {'exigido' if cfg['token'] else 'não exigido'}")
    print(f"ouvindo:  http://{cfg['host']}:{cfg['port']}/mcp")
    mcp.run(transport="streamable-http")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
