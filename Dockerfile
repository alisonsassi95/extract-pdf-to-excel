FROM python:3.12-slim

LABEL maintainer="ailos@desenvolvedor.com"

# Dependências sistema
RUN apt-get update && apt-get install -y \
    tesseract-ocr tesseract-ocr-por tesseract-ocr-eng \
    poppler-utils \
    curl \
    && apt-get clean && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Upgrade pip + requirements (cache otimizado)
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Copia código
COPY . .

# Templates
RUN mkdir -p templates

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
