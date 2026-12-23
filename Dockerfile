# Build the interface. Node.js stays out of the final image
FROM node:26.15.1-alpine@sha256:5f34ae846dc28d3666d2929d94301a3cf79ca946c36f467525ee869dfb171e33 AS frontend
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# Alpine: the Debian image had HIGH vulnerabilities without a fix
FROM python:3.14.11-alpine@sha256:9d944bbbe74e157fd2489f44c5217fdf29c5edde90a11f1a99626570ae0ce193

# Don't write .pyc files, and send logs straight to the container output
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Security updates released since the base image was built
RUN apk upgrade --no-cache

# Fixed numeric IDs let Kubernetes verify that the app doesn't run as root
RUN addgroup -S -g 10001 appgroup && \
    adduser -S -D -H -h /app -u 10001 -G appgroup appuser

# Dependencies come before the code, so a code change doesn't reinstall them.
# requirements.txt has checksums, and pip refuses a package that doesn't match.
# pip itself is removed: the app doesn't need it and it bundles other packages
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt && \
    pip uninstall --yes pip

COPY app/ ./app/
COPY --from=frontend /src/app/static ./app/static/

USER 10001:10001

EXPOSE 8000

CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
