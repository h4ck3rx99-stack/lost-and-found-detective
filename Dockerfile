FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8080 \
    GEMINI_API_KEY="" \
    DATABASE_URL="sqlite:///data/app.db" \
    MEDIA_DIR="data/media"

WORKDIR /app

# Non-root user for Cloud Run security best practices
RUN useradd --create-home --shell /bin/bash appuser

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app/ ./app/
COPY static/ ./static/
COPY seed.py ./seed.py
COPY seed_images/ ./seed_images/

RUN mkdir -p /app/data/media/private /app/data/media/public && \
    chown -R appuser:appuser /app

USER appuser

EXPOSE 8080

# Seed on first boot when DB is empty; GEMINI_API_KEY can be injected via Cloud Run Secret Manager
CMD ["sh", "-c", "python -c \"from app.db import init_db, SessionLocal; from app.models import Item; init_db(); db = SessionLocal(); empty = db.query(Item).count() == 0; db.close(); import seed; empty and seed.seed_all()\" && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080}"]
