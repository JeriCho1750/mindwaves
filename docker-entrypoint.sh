#!/bin/bash
set -e

# Function to wait for database
wait_for_db() {
    echo "Waiting for database..."
    while ! nc -z $DB_HOST $DB_PORT; do
        sleep 1
    done
    echo "Database is ready!"
}

# Wait for database
wait_for_db

mkdir -p /app/media
mkdir -p /app/media/articles

if [ "$(id -u)" = "0" ]; then
    chown -R django:django /app/media || true
    chmod -R u+rwX,g+rwX /app/media || true
    cmd=$(printf '%q ' "$@")
    exec su -s /bin/bash django -c "$cmd"
fi

chmod -R u+rwX,g+rwX /app/media || true

echo "Starting Django application..."
exec "$@"