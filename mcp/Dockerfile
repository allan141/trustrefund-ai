ARG PYTHON_IMAGE=python:3.11.18-alpine3.25@sha256:ba1173be64ff0075e656f190915238f68698a6586d20def3dcd7fd8e6c859542
ARG ALPINE_IMAGE=alpine:3.25@sha256:69447917796609cfd4bc55d0e4989e311549510ca3c5ee4eb768e25dce5f78bc

FROM ${PYTHON_IMAGE} AS dependencies
WORKDIR /srv
RUN apk add --no-cache --virtual .build-deps build-base \
    && python -m venv /opt/venv
COPY mcp/requirements.txt ./requirements.txt
RUN /opt/venv/bin/python -m pip install --no-cache-dir --upgrade \
        pip==26.3 setuptools==82.0.0 wheel==0.46.2 \
    && /opt/venv/bin/python -m pip install --no-cache-dir -r requirements.txt \
    && /opt/venv/bin/python -m pip check \
    && /opt/venv/bin/python -m pip uninstall --yes pip setuptools wheel

FROM ${PYTHON_IMAGE} AS python_runtime
RUN mkdir -p /opt/python-runtime/usr/local/bin /opt/python-runtime/usr/local/lib \
    && cp -a /usr/local/bin/python* /opt/python-runtime/usr/local/bin/ \
    && cp -a /usr/local/lib/libpython3.11.so* /opt/python-runtime/usr/local/lib/ \
    && cp -a /usr/local/lib/python3.11 /opt/python-runtime/usr/local/lib/ \
    && rm -rf /opt/python-runtime/usr/local/lib/python3.11/site-packages \
        /opt/python-runtime/usr/local/lib/python3.11/ensurepip

FROM ${ALPINE_IMAGE} AS runtime
WORKDIR /srv
RUN apk add --no-cache \
        e2fsprogs-libs gdbm keyutils-libs krb5-libs libbz2 libcom_err \
        libffi libgcc libintl libnsl libstdc++ libtirpc libuuid libcrypto3 libssl3 \
        ncurses-libs readline sqlite-libs xz-libs zlib \
    && addgroup -S -g 10001 trustrefund \
    && adduser -D -S -H -u 10001 -G trustrefund -h /home/trustrefund -s /bin/false trustrefund
COPY --from=python_runtime /opt/python-runtime/usr/local /usr/local
COPY --from=dependencies /opt/venv /opt/venv
COPY mcp/insurer_simulator/ ./insurer_simulator/
COPY scenarios/ ./scenarios/
RUN mkdir -p /home/trustrefund && chown -R 10001:10001 /srv /home/trustrefund
ENV PATH="/opt/venv/bin:$PATH" \
    MCP_OPERADORA_HOST=0.0.0.0 \
    MCP_OPERADORA_PORT=9000 \
    MCP_OPERADORA_DADOS=/srv/scenarios
EXPOSE 9000
USER 10001:10001
CMD ["python", "-m", "insurer_simulator.server"]
