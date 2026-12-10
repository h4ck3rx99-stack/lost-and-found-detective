FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000

WORKDIR /app

# Create non-root user early
RUN useradd --create-home --shell /bin/bash appuser

COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

COPY . .

RUN mkdir -p /app/data/media/private /app/data/media/public /app/seed_images && \
    chown -R appuser:appuser /app

USER appuser

EXPOSE 8000

CMD ["sh", "-c", "python -c \"from app.db import init_db, SessionLocal; from app.models import Item; init_db(); db = SessionLocal(); empty = db.query(Item).count() == 0; db.close(); import seed; empty and seed.seed_all()\" && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
