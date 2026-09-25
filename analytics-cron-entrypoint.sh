#!/bin/bash
set -e

echo "=== MindWaves Analytics Cron Setup ==="

# Function to wait for database
wait_for_db() {
    echo "Waiting for database..."
    while ! nc -z $DB_HOST $DB_PORT; do
        sleep 1
    done
    echo "Database is ready!"
}

# Function to wait for web service
wait_for_web() {
    echo "Waiting for web service..."
    while ! curl -f http://web:8000/health/ > /dev/null 2>&1; do
        sleep 5
    done
    echo "Web service is ready!"
}

# Wait for dependencies
wait_for_db
wait_for_web

# Create logs directory if it doesn't exist
mkdir -p /app/logs

# Setup Python-based scheduler (replaces system cron)
echo "Setting up Python-based analytics scheduler..."
echo "Scheduled tasks:"
echo "  - Daily statistics update: 8:55 AM"
echo "  - Daily analytics report: 9:00 AM"
echo "  - Weekly cleanup: Sunday 2:00 AM"
echo "  - Telegram bot test: Monday 8:00 AM"

# Create initial log entry
echo "$(date): Analytics cron service started" >> /app/logs/analytics_cron.log

# Skip Telegram test on startup to avoid spam
# Test is scheduled in Python scheduler for Monday 8:00 AM
echo "Skipping startup Telegram test (scheduled in Python scheduler)"

echo "=== Analytics Scheduler Service Ready ==="

# Make scheduler executable
chmod +x /app/analytics_scheduler.py

# Start Python-based scheduler
exec python /app/analytics_scheduler.py
