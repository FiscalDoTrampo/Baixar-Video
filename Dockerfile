FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Dependências do sistema: FFmpeg para corte/conversão e pacotes-base para Playwright/Chromium.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ffmpeg \
        curl \
        ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN python -m pip install --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

# Instala o Chromium usado pelo Playwright e as dependências Linux necessárias.
RUN python -m playwright install --with-deps chromium

COPY . .
RUN mkdir -p /app/downloads && chmod -R 777 /app/downloads

EXPOSE 8501

# Render fornece a porta pública pela variável PORT.
CMD streamlit run app.py --server.address=0.0.0.0 --server.port=${PORT:-8501} --server.headless=true --browser.gatherUsageStats=false --server.fileWatcherType=none
