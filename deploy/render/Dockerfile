# Voxline as ONE web service (for Render's free plan): Next.js on $PORT, FastAPI on 127.0.0.1:8000 behind it.
# Build context is the repository root (see render.yaml).

FROM node:20-bookworm-slim AS web
WORKDIR /app/frontend
ENV NEXT_TELEMETRY_DISABLED=1 BACKEND_URL=http://127.0.0.1:8000
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.13-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 BACKEND_URL=http://127.0.0.1:8000 \
    NODE_OPTIONS=--max-old-space-size=256
RUN apt-get update && apt-get install -y --no-install-recommends libstdc++6 && rm -rf /var/lib/apt/lists/*
COPY --from=web /usr/local/bin/node /usr/local/bin/node

WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
RUN pip install -r backend/requirements.txt
COPY backend/ backend/
# Dev dependencies stay: `next start` needs TypeScript to read next.config.ts.
COPY --from=web /app/frontend/package.json /app/frontend/next.config.ts frontend/
COPY --from=web /app/frontend/node_modules frontend/node_modules
COPY --from=web /app/frontend/.next frontend/.next
COPY --from=web /app/frontend/public frontend/public
COPY deploy/render/start.sh start.sh

RUN useradd --system --uid 1000 --create-home voxline && chown -R voxline /app
USER voxline
EXPOSE 10000
CMD ["bash", "/app/start.sh"]
