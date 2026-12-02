# JARVIS: one image for every process (api / worker / scheduler).
# Build the web app
FROM node:22-slim AS web
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-fund --no-audit
COPY frontend/ ./
RUN npm run build

# Python runtime
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 JARVIS_FRONTEND_DIST=/app/frontend/dist
WORKDIR /app/backend
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/jarvis ./jarvis
COPY --from=web /app/frontend/dist /app/frontend/dist
RUN useradd --create-home --uid 10001 jarvis
USER jarvis
EXPOSE 8000
# Default: the API. Override the command to run `python -m jarvis.worker` or `python -m jarvis.scheduler`.
CMD ["sh", "-c", "exec uvicorn --factory jarvis.api.app:app_factory --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
