FROM python:3.14-slim

# Prevent Python from creating .pyc files
ENV PYTHONDONTWRITEBYTECODE=1

#Python logs 
ENV PYTHONUNBUFFERED=1

# Set the application working directory
WORKDIR /app

# Create an unprivileged application user
RUN groupadd --system appgroup && \
    useradd --system --gid appgroup --home-dir /app appuser

# Copy production dependencies first for Docker layer caching
COPY requirements.txt .

# Install application dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy the application source code
COPY app/ ./app/

# Switch to non-root user
USER appuser

# Document the application port
EXPOSE 8000

# Start FastAPI through Uvicorn
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]