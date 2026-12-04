"""Opt-in Azure Monitor exporter with application-owned, content-free spans."""

from __future__ import annotations

import os
import re


def configure_azure_monitor() -> None:
    if os.getenv("TRUSTREFUND_OTEL_ENABLED", "false").strip().lower() not in {"1", "true", "yes"}:
        return
    connection_string = os.getenv("APPLICATIONINSIGHTS_CONNECTION_STRING", "").strip()
    if not connection_string:
        raise RuntimeError("Application Insights is enabled but its connection string is missing.")
    try:
        ratio = float(os.getenv("TRUSTREFUND_OTEL_SAMPLE_RATIO", "0.1"))
    except ValueError as error:
        raise RuntimeError("TRUSTREFUND_OTEL_SAMPLE_RATIO must be between 0 and 1.") from error
    if not 0 <= ratio <= 1:
        raise RuntimeError("TRUSTREFUND_OTEL_SAMPLE_RATIO must be between 0 and 1.")
    os.environ["OTEL_TRACES_SAMPLER"] = "parentbased_traceidratio"
    os.environ["OTEL_TRACES_SAMPLER_ARG"] = str(ratio)
    try:
        from azure.monitor.opentelemetry import configure_azure_monitor as configure

        configure(
            connection_string=connection_string,
            logger_name="trustrefund.telemetry",
            sampling_ratio=ratio,
            disable_offline_storage=True,
            enable_live_metrics=False,
            enable_performance_counters=False,
            instrumentation_options={
                name: {"enabled": False}
                for name in (
                    "azure_sdk", "django", "fastapi", "flask", "httpx", "httpx2",
                    "psycopg2", "requests", "urllib", "urllib3",
                )
            },
        )
    except Exception:  # noqa: BLE001 - SDK startup errors may include secret configuration
        # The exception message may contain endpoint configuration; never log it.
        raise RuntimeError("Application Insights telemetry could not be initialized.") from None


def safe_operation(value: str) -> str:
    if not re.fullmatch(r"[a-z][a-z0-9_.-]{0,63}", value):
        return "other"
    return value
