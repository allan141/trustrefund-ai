FROM python:3.11-slim
WORKDIR /srv
COPY requirements.txt .
RUN python -m pip install --no-cache-dir --upgrade pip==26.3 \
    && python -m pip install --no-cache-dir -r requirements.txt
COPY insurer_simulator/ ./insurer_simulator/
RUN groupadd --gid 10001 trustrefund \
    && useradd --uid 10001 --gid trustrefund --create-home --home-dir /home/trustrefund --shell /usr/sbin/nologin trustrefund \
    && chown -R 10001:10001 /srv /home/trustrefund
ENV MCP_OPERADORA_HOST=0.0.0.0 \
    MCP_OPERADORA_PORT=9000 \
    MCP_OPERADORA_DADOS=/data
EXPOSE 9000
USER 10001:10001
CMD ["python", "-m", "insurer_simulator.server"]
