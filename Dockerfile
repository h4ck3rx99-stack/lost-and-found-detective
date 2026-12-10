FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PORT=8080 \
    DATABASE_URL="sqlite:///data/app.db" \
    MEDIA_DIR="data/media"

WORKDIR /app

# Non-root user (Cloud Run security best practice)
RUN useradd --create-home --shell /usr/sbin/nologin appuser

# Runtime dependencies only (pytest/httpx live in requirements-dev.txt)
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app/ ./app/
COPY static/ ./static/
COPY seed.py ./seed.py
COPY seed_images/ ./seed_images/

RUN mkdir -p /app/data/media/private /app/data/media/public && \
    chown -R appuser:appuser /app/data

USER appuser

EXPOSE 8080

# GEMINI_API_KEY is injected at runtime from Secret Manager (--set-secrets); never baked in.
# Seed the demo campus data only when the database is empty, then serve on $PORT.
CMD ["sh", "-c", "python seed.py --if-empty; exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080} --proxy-headers --forwarded-allow-ips='*'"]
