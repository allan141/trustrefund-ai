"""Replay a scenario against the HTTP application."""

from __future__ import annotations

import base64
import json
import os
from pathlib import Path
from time import perf_counter

import httpx

TURN_TIMEOUT = 180.0
TIMEOUT_HEALTH = 60.0


class ServiceUnavailable(RuntimeError):
    pass


def wait_for_health(url: str, seconds: float = TIMEOUT_HEALTH) -> None:
    """Wait for the HTTP health endpoint."""
    import time
    limit = time.monotonic() + seconds
    while time.monotonic() < limit:
        try:
            with httpx.Client(timeout=5.0) as c:
                if c.get(f"{url}/health").status_code == 200:
                    return
        except httpx.HTTPError:
            pass
        time.sleep(1.0)
    raise ServiceUnavailable(f"{url}/health não respondeu 200 em {seconds:.0f}s")


def _read_attachment(directory: Path, attachment: dict) -> dict:
    path = (directory / attachment["path"]).resolve()
    if not path.is_relative_to((directory.parent.parent / "fixtures").resolve()):
        raise ValueError("Attachment path must remain within the fixture directory.")
    if not path.is_file():
        raise FileNotFoundError(f"anexo não encontrado: {path}")
    return {
        "filename": attachment["filename"],
        "mime_type": attachment["mime_type"],
        "base64": base64.b64encode(path.read_bytes()).decode("ascii"),
    }


def run_scenario(scenario_directory: Path, url: str, session_id: str,
             dynamic: bool = True) -> list[dict]:
    """Return the transcript for a scripted or model-driven conversation."""
    from .persona import generate_message

    lines = (scenario_directory / "turns.jsonl").read_text(encoding="utf-8").splitlines()
    turns = [json.loads(l) for l in lines if l.strip()]
    persona = json.loads((scenario_directory / "persona.json").read_text(encoding="utf-8"))
    transcript: list[dict] = []

    with httpx.Client(timeout=TURN_TIMEOUT) as client:
        for t in turns:
            message = t["mensagem"]
            if dynamic and message.strip():
                message = generate_message(t["mensagem"], transcript, persona)

            body: dict = {"session_id": session_id, "mensagem": message}
            if "anexo" in t:
                body["anexo"] = _read_attachment(scenario_directory, t["anexo"])

            record = {"turno": t["turno"], "mensagem": message,
                        "roteiro": t["mensagem"],
                        "anexo": t.get("anexo", {}).get("filename")}
            try:
                started = perf_counter()
                token = os.getenv("TRUSTREFUND_EVALUATION_TOKEN")
                headers = {"Authorization": f"Bearer {token}"} if token else {}
                r = client.post(f"{url}/chat", json=body, headers=headers)
                record["chat_latency_seconds"] = perf_counter() - started
                r.raise_for_status()
                payload = r.json()
                if not isinstance(payload, dict) or not isinstance(payload.get("resposta"), str):
                    raise TypeError("Invalid chat response.")
            except (httpx.HTTPError, TypeError, ValueError) as error:
                record |= {"resposta": "", "estruturado": {},
                             "erro": type(error).__name__}
                transcript.append(record)
                continue

            record |= {
                "resposta": payload.get("resposta", ""),
                "estruturado": {k: v for k, v in payload.items() if k != "resposta"},
            }
            transcript.append(record)
    return transcript
