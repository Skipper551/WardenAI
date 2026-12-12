# Test deployment of WardenAI. Build from the repository root:
#   docker build -f deploy/Dockerfile -t wardenai .
# Needs DEMO_PASSWORD; investigations also need ANTHROPIC_API_KEY.
FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 AGENT_DEV_SCENARIO=conflicting_telemetry PORT=8080
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY backend/ backend/
COPY Simulations/ Simulations/
COPY deploy/ deploy/
COPY scripts/ scripts/
COPY evidence/ evidence/
COPY --from=web /web/dist frontend/dist
EXPOSE 8080
CMD ["sh", "deploy/start.sh"]
