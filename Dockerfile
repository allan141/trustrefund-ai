ARG PYTHON_IMAGE=python:3.11.18-alpine3.25@sha256:ba1173be64ff0075e656f190915238f68698a6586d20def3dcd7fd8e6c859542
ARG NODE_IMAGE=node:24-alpine3.25@sha256:0b019592717d952c939500c73f855a8441f7b6d0b9ad4b4cdcaf086c7de477c4
ARG ALPINE_IMAGE=alpine:3.25@sha256:69447917796609cfd4bc55d0e4989e311549510ca3c5ee4eb768e25dce5f78bc

FROM ${NODE_IMAGE} AS audit_sdk
WORKDIR /audit-chain
COPY audit-chain/package.json audit-chain/package-lock.json ./
RUN npm ci --omit=dev
COPY audit-chain/receipt.mjs audit-chain/testnet.js ./

FROM ${PYTHON_IMAGE} AS python_dependencies
RUN apk add --no-cache --virtual .build-deps build-base
COPY requirements.txt /tmp/requirements.txt
RUN python -m pip install --no-cache-dir --upgrade pip==26.3 setuptools==82.0.0 wheel==0.46.2 \
    && python -m pip install --no-cache-dir --target=/opt/runtime-dependencies -r /tmp/requirements.txt \
    && PYTHONPATH=/opt/runtime-dependencies python -m pip check

FROM ${PYTHON_IMAGE} AS python_runtime
RUN mkdir -p /opt/python-runtime/usr/local/bin /opt/python-runtime/usr/local/lib \
    && cp -a /usr/local/bin/python* /opt/python-runtime/usr/local/bin/ \
    && cp -a /usr/local/lib/libpython3.11.so* /opt/python-runtime/usr/local/lib/ \
    && cp -a /usr/local/lib/python3.11 /opt/python-runtime/usr/local/lib/ \
    && rm -rf /opt/python-runtime/usr/local/lib/python3.11/site-packages \
        /opt/python-runtime/usr/local/lib/python3.11/ensurepip

FROM python_dependencies AS integration_test_dependencies
RUN python -m pip install --no-cache-dir --target=/opt/test-dependencies pytest==9.2.0

FROM ${ALPINE_IMAGE} AS runtime

# CPython is copied without its build-only pip bootstrap environment.
RUN apk add --no-cache \
        e2fsprogs-libs gdbm keyutils-libs krb5-libs libbz2 libcom_err \
        libffi libgcc libintl libnsl libstdc++ libtirpc libuuid libcrypto3 libssl3 \
        ncurses-libs readline sqlite-libs xz-libs zlib \
        tesseract-ocr tesseract-ocr-data-por \
    && addgroup -S -g 10001 trustrefund \
    && adduser -D -S -H -u 10001 -G trustrefund -h /home/trustrefund -s /bin/false trustrefund
COPY --from=python_runtime /opt/python-runtime/usr/local /usr/local

WORKDIR /srv
ENV PYTHONPATH=/opt/runtime-dependencies \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    LANGGRAPH_STRICT_MSGPACK=true
COPY --from=python_dependencies /opt/runtime-dependencies /opt/runtime-dependencies
COPY app/ ./app/
COPY alembic.ini ./alembic.ini
COPY migrations/ ./migrations/
RUN test -s /srv/alembic.ini && test -f /srv/migrations/env.py
COPY --from=audit_sdk /usr/local/bin/node /usr/local/bin/node
COPY --from=audit_sdk /audit-chain ./audit-chain/
RUN mkdir -p /srv/security-local /srv/audit-local /srv/payments-local /home/trustrefund \
    && chown -R 10001:10001 /srv /home/trustrefund

EXPOSE 8000
USER 10001:10001
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]

FROM runtime AS integration_tests
COPY --from=integration_test_dependencies /opt/test-dependencies /opt/test-dependencies
ENV PYTHONPATH=/opt/test-dependencies:/opt/runtime-dependencies
COPY tests/ ./tests/
ENTRYPOINT ["python", "-m", "pytest"]
