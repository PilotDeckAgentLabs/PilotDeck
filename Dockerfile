# Stage 1: Build Vue 3 frontend
FROM node:22-alpine AS frontend-builder
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# Stage 2: Lightweight Python + SQLite runtime
FROM python:3.12-slim
WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PM_PORT=8689 \
    PM_DEBUG=0 \
    PM_DB_FILE=/app/data/pm.db

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY server/ ./server/
COPY pilotdeck-skill/SKILL.md ./pilotdeck-skill/
COPY pilotdeck-skill/scripts/*.py ./pilotdeck-skill/scripts/
COPY pilotdeck-skill/references/*.md ./pilotdeck-skill/references/
COPY --from=frontend-builder /app/frontend/dist ./frontend/dist

RUN mkdir -p /app/data
VOLUME ["/app/data"]
EXPOSE 8689

HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8689/api/meta', timeout=3)" || exit 1

CMD ["python", "server/main.py"]
