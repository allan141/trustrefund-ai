FROM python:3.11-slim
WORKDIR /srv
COPY requirements.txt .
RUN python -m pip install --no-cache-dir --upgrade pip==26.3 \
    && python -m pip install --no-cache-dir -r requirements.txt
COPY insurer_simulator/ ./insurer_simulator/
ENV MCP_OPERADORA_HOST=0.0.0.0 \
    MCP_OPERADORA_PORT=9000 \
    MCP_OPERADORA_DADOS=/data
EXPOSE 9000
CMD ["python", "-m", "insurer_simulator.server"]
