FROM node:26.15.1-alpine AS frontend

WORKDIR /src/frontend

COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund

COPY frontend/ ./
RUN npm run build

# The Debian image had HIGH vulnerabilities without a fix
FROM python:3.14.11-alpine

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Security updates released after the base image
RUN apk upgrade --no-cache

# Kubernetes needs numeric IDs to check that the user isn't root
RUN addgroup -S -g 10001 appgroup && \
    adduser -S -D -H -h /app -u 10001 -G appgroup appuser

# The app doesn't need pip, which bundles packages of its own
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt && \
    pip uninstall --yes pip

COPY app/ ./app/
COPY --from=frontend /src/app/static ./app/static/

USER 10001:10001

EXPOSE 8000

CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
