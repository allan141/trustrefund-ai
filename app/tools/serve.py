"""Run the API with an event loop supported by the PostgreSQL async driver."""

from __future__ import annotations

import asyncio
import os

import uvicorn


def main() -> None:
    if os.name == "nt":
        selector_policy = getattr(asyncio, "WindowsSelectorEventLoopPolicy", None)
        if selector_policy is None:
            raise SystemExit("Async PostgreSQL checkpoints require a SelectorEventLoop on Windows.")
        asyncio.set_event_loop_policy(selector_policy())
    uvicorn.run("app.main:app", host="127.0.0.1", port=8000)


if __name__ == "__main__":
    main()
