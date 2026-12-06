FROM python:3.11-slim-trixie
WORKDIR /srv
COPY mcp/requirements.txt ./requirements.txt
RUN python -m pip install --no-cache-dir --upgrade \
        pip==26.3 setuptools==82.0.0 wheel==0.46.2 jaraco.context==6.1.0 \
    && python -m pip install --no-cache-dir -r requirements.txt \
    && apt-get update && apt-get upgrade -y && rm -rf /var/lib/apt/lists/* \
    && if [ -d /usr/local/lib/python3.11/ensurepip/_bundled ]; then \
        find /usr/local/lib/python3.11/ensurepip/_bundled -maxdepth 1 -type f \
            -name 'setuptools-70.3.0*.whl' -delete; \
    fi
COPY mcp/insurer_simulator/ ./insurer_simulator/
COPY scenarios/ ./scenarios/
RUN groupadd --gid 10001 trustrefund \
    && useradd --uid 10001 --gid trustrefund --create-home --home-dir /home/trustrefund --shell /usr/sbin/nologin trustrefund \
    && chown -R 10001:10001 /srv /home/trustrefund
ENV MCP_OPERADORA_HOST=0.0.0.0 \
    MCP_OPERADORA_PORT=9000 \
    MCP_OPERADORA_DADOS=/srv/scenarios
EXPOSE 9000
USER 10001:10001
CMD ["python", "-m", "insurer_simulator.server"]
