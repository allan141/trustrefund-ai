FROM node:24-bookworm-slim AS audit_sdk
WORKDIR /audit-chain
COPY audit-chain/package.json audit-chain/package-lock.json ./
RUN npm ci --omit=dev
COPY audit-chain/receipt.mjs audit-chain/testnet.js ./

FROM python:3.11-slim-trixie AS python_dependencies
RUN apt-get update && apt-get upgrade -y \
    && apt-get install -y --no-install-recommends gcc python3-dev \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.txt /tmp/requirements.txt
RUN python -m venv /opt/venv \
    && /opt/venv/bin/python -m pip install --no-cache-dir --upgrade pip==26.3 \
    && /opt/venv/bin/python -m pip install --no-cache-dir -r /tmp/requirements.txt \
    && /opt/venv/bin/python -m pip install --no-cache-dir \
        setuptools==82.0.0 wheel==0.46.2 jaraco.context==6.1.0

FROM python:3.11-slim-trixie AS runtime

# OCR runtime support. Compiler and headers remain in the dependency build stage.
RUN apt-get update && apt-get upgrade -y \
    && apt-get install -y --no-install-recommends \
        tesseract-ocr tesseract-ocr-por \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 trustrefund \
    && useradd --uid 10001 --gid trustrefund --create-home --home-dir /home/trustrefund --shell /usr/sbin/nologin trustrefund \
    && python -m pip install --no-cache-dir --upgrade \
        pip==26.3 setuptools==82.0.0 wheel==0.46.2 jaraco.context==6.1.0 \
    && if [ -d /usr/local/lib/python3.11/ensurepip/_bundled ]; then \
        find /usr/local/lib/python3.11/ensurepip/_bundled -maxdepth 1 -type f \
            -name 'setuptools-70.3.0*.whl' -delete; \
    fi

WORKDIR /srv
ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    LANGGRAPH_STRICT_MSGPACK=true
COPY --from=python_dependencies /opt/venv /opt/venv
RUN find /opt/venv -type f \
        \( -name 'setuptools-70.3.0*.whl' -o -path '*/setuptools-70.3.0.dist-info/*' \) -delete \
    && find /opt/venv -depth -type d -name 'setuptools-70.3.0.dist-info' -exec rm -rf {} +
COPY app/ ./app/
COPY alembic.ini ./alembic.ini
COPY migrations/ ./migrations/
RUN test -s /srv/alembic.ini && test -f /srv/migrations/env.py
COPY --from=audit_sdk /usr/local/bin/node /usr/local/bin/node
COPY --from=audit_sdk /audit-chain ./audit-chain/
RUN mkdir -p /srv/security-local /srv/audit-local /srv/payments-local \
    && chown -R 10001:10001 /srv /home/trustrefund

EXPOSE 8000
USER 10001:10001
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]

FROM python:3.11-slim-trixie AS integration_tests
COPY --from=python_dependencies /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
WORKDIR /srv
RUN python -m pip install --no-cache-dir pytest==9.2.0
COPY app/ ./app/
COPY migrations/ ./migrations/
COPY tests/ ./tests/
USER 10001:10001
ENTRYPOINT ["python", "-m", "pytest"]
