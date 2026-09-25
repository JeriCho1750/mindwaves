# Use optimized Python image pinned to Debian 12 (bookworm) for stability and speed
FROM python:3.13.7-slim-bookworm

# Install required runtime tools including procps for healthcheck
RUN apt-get update && apt-get install -y --no-install-recommends \
    netcat-openbsd \
    curl \
    procps \
    && rm -rf /var/lib/apt/lists/*

# Create user for Django
RUN useradd --create-home --shell /bin/bash django

# Set working directory
WORKDIR /app

# Copy requirements file
COPY requirements.txt .

# Upgrade pip tooling for Python 3.13 wheels and then install dependencies
RUN python -m pip install --upgrade pip setuptools wheel \
    && pip install --no-cache-dir -r requirements.txt

# Copy project files
COPY --chown=django:django . .

# Create necessary directories
RUN mkdir -p /app/staticfiles /app/media /app/logs

# Create entrypoint scripts
COPY docker-entrypoint.sh /app/docker-entrypoint.sh
COPY analytics-cron-entrypoint.sh /app/analytics-cron-entrypoint.sh
RUN chmod +x /app/docker-entrypoint.sh /app/analytics-cron-entrypoint.sh

# Set permissions
RUN chown -R django:django /app/staticfiles /app/media /app/logs

# Switch to django user
USER django

# Expose port
EXPOSE 8000

# Set entrypoint
ENTRYPOINT ["/app/docker-entrypoint.sh"]

# Run Gunicorn with optimized settings for large uploads
CMD ["gunicorn", "--bind", "0.0.0.0:8000", "--workers", "3", "--worker-class", "gthread", "--threads", "4", "--timeout", "300", "--graceful-timeout", "300", "--max-requests", "1000", "--max-requests-jitter", "100", "--worker-tmp-dir", "/dev/shm", "mindwaves.wsgi:application"]