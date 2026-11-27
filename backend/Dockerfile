# Voxline API (FastAPI). Migrations run on start, then uvicorn serves on :8000 inside the Docker network.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .
RUN useradd --system --uid 1000 voxline && chown -R voxline /app
USER voxline

EXPOSE 8000
# One worker: the built-in housekeeping loop (refunds, expiries) must run exactly once.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips='*'"]
