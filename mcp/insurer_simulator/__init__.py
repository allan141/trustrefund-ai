"""In-memory insurer simulator for synthetic development data."""

from .registry import Beneficiary, Registry  # noqa: F401


def __getattr__(name: str):
    if name in {"InsurerSimulator", "build_server"}:
        from .server import InsurerSimulator, build_server

        return {"InsurerSimulator": InsurerSimulator, "build_server": build_server}[name]
    raise AttributeError(name)
