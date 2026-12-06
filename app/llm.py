"""Configuration and adapters for Gemini-compatible model services."""

from __future__ import annotations

import os
import re
from pathlib import Path
from time import perf_counter

CHAT_MODEL = "gemini-3.5-flash-lite"
EMBEDDING_MODEL = "gemini-embedding-001"
EMBEDDING_DIMENSIONS = 1536
ROOT = Path(__file__).resolve().parents[1]
GEMINI_ENDPOINT = "https://generativelanguage.googleapis.com"


class ModelConfigurationError(RuntimeError):
    pass


class ModelUnavailable(RuntimeError):
    pass


def _timeout_seconds(name: str, default: int) -> int:
    try:
        timeout = int(os.getenv(name, str(default)))
    except ValueError as error:
        raise ModelConfigurationError(f"{name} must be an integer between 1 and 120.") from error
    if not 1 <= timeout <= 120:
        raise ModelConfigurationError(f"{name} must be an integer between 1 and 120.")
    return timeout


def load_environment() -> None:
    env = ROOT / ".env"
    if not env.is_file():
        return
    for line in env.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.lstrip().startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def model_settings() -> tuple[str, str]:
    load_environment()
    from app.secrets import SecretUnavailable, configured_secret

    try:
        key = configured_secret("GEMINI_API_KEY")
    except SecretUnavailable:
        key = None
    endpoint = os.getenv("GEMINI_BASE_URL")
    if not key or not key.strip():
        raise ModelConfigurationError("Set GEMINI_API_KEY in the environment or .env.")
    base_url = re.sub(r"/v1(beta)?$", "", (endpoint or GEMINI_ENDPOINT).strip().rstrip("/"))
    if base_url != GEMINI_ENDPOINT:
        raise ModelConfigurationError("GEMINI_API_KEY is restricted to the official Gemini endpoint.")
    return base_url, key.strip()


def chat_model_name() -> str:
    return os.getenv("GEMINI_CHAT_MODEL", CHAT_MODEL)


def _embedding_backend() -> str:
    backend = os.getenv("TRUSTREFUND_EMBEDDING_BACKEND", "gemini").strip().lower()
    if backend not in {"gemini", "synthetic-test"}:
        raise ModelConfigurationError("TRUSTREFUND_EMBEDDING_BACKEND must be gemini or synthetic-test.")
    if backend == "synthetic-test" and os.getenv("TRUSTREFUND_ENVIRONMENT") != "test":
        raise ModelConfigurationError("Synthetic embeddings are available only when TRUSTREFUND_ENVIRONMENT=test.")
    return backend


def embedding_provider_name() -> str:
    if _embedding_backend() == "synthetic-test":
        return "trustrefund.synthetic-hash-test"
    return GEMINI_ENDPOINT


def embedding_model_name() -> str:
    if _embedding_backend() == "synthetic-test":
        return "hash-bucket-1536-v1"
    return os.getenv("GEMINI_EMBEDDING_MODEL", EMBEDDING_MODEL).removeprefix("models/")


def create_llm(**options):
    from langchain_google_genai import ChatGoogleGenerativeAI

    from app.telemetry import ModelTelemetry

    endpoint, key = model_settings()
    return ChatGoogleGenerativeAI(
        model=chat_model_name(), google_api_key=key, base_url=endpoint,
        timeout=options.pop("timeout", _timeout_seconds("TRUSTREFUND_GEMINI_TIMEOUT_SECONDS", 30)),
        max_retries=options.pop("max_retries", 2),
        callbacks=[*options.pop("callbacks", []), ModelTelemetry()],
        vertexai=False,
        temperature=options.pop("temperature", 0), **options,
    )


def create_embeddings(**options):
    if _embedding_backend() == "synthetic-test":
        if options:
            raise ModelConfigurationError("Synthetic test embeddings do not accept provider-specific options.")
        from app.rag.synthetic_embeddings import DeterministicTestEmbeddings

        return DeterministicTestEmbeddings(dimensions=EMBEDDING_DIMENSIONS)

    from langchain_google_genai import GoogleGenerativeAIEmbeddings

    endpoint, key = model_settings()
    return GoogleGenerativeAIEmbeddings(
        model=f"models/{embedding_model_name()}", google_api_key=key, base_url=endpoint,
        output_dimensionality=options.pop("output_dimensionality", EMBEDDING_DIMENSIONS),
        client_args=options.pop(
            "client_args", {"timeout": float(_timeout_seconds("TRUSTREFUND_GEMINI_TIMEOUT_SECONDS", 30))},
        ),
        vertexai=False,
        **options,
    )


def create_llamaindex_llm(**options):
    from llama_index.llms.google_genai import GoogleGenAI

    endpoint, key = model_settings()
    return GoogleGenAI(
        model=chat_model_name(), api_key=key, http_options={"base_url": endpoint}, **options,
    )


def create_llamaindex_embeddings(**options):
    from llama_index.embeddings.google_genai import GoogleGenAIEmbedding

    endpoint, key = model_settings()
    return GoogleGenAIEmbedding(
        model_name=embedding_model_name(), api_key=key, http_options={"base_url": endpoint}, **options,
    )


def main() -> None:
    try:
        endpoint, _ = model_settings()
        if endpoint != GEMINI_ENDPOINT:
            raise ModelConfigurationError("The smoke test requires a direct Gemini key.")
        started = perf_counter()
        reply = create_llm().invoke("Reply with ready.")
        print("Chat latency seconds:", round(perf_counter() - started, 3))
        print("Chat token usage:", reply.usage_metadata)
        started = perf_counter()
        vector = create_embeddings().embed_query("synthetic health check")
        if len(vector) != EMBEDDING_DIMENSIONS:
            raise RuntimeError("Unexpected embedding dimension.")
        print("Embedding dimensions:", len(vector))
        print("Embedding latency seconds:", round(perf_counter() - started, 3))
    except ModelConfigurationError as error:
        raise SystemExit(str(error)) from None
    except Exception as error:  # noqa: BLE001 - CLI smoke errors report only a type, never key/request details
        raise SystemExit(f"Gemini smoke test failed ({type(error).__name__}).") from None


if __name__ == "__main__":
    main()
