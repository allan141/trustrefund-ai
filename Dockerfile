FROM node:24-bookworm-slim AS audit_sdk
WORKDIR /audit-chain
COPY audit-chain/package.json audit-chain/package-lock.json ./
RUN npm ci --omit=dev
COPY audit-chain/receipt.mjs audit-chain/testnet.js ./

FROM python:3.11-slim

# OCR support and build tools for the BM25 stemming dependency.
RUN apt-get update && apt-get install -y --no-install-recommends \
        poppler-utils tesseract-ocr tesseract-ocr-por gcc python3-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /srv
COPY requirements.txt .
RUN python -m pip install --no-cache-dir --upgrade pip==26.3 \
    && python -m pip install --no-cache-dir -r requirements.txt
COPY app/ ./app/
COPY --from=audit_sdk /usr/local/bin/node /usr/local/bin/node
COPY --from=audit_sdk /audit-chain ./audit-chain/

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
