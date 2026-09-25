#!/bin/bash
echo "=== Полная синхронизация проекта ==="

# Создать папки
mkdir -p ./media ./staticfiles ./logs ./main/migrations

# Бэкап БД с правильными параметрами
echo "Создание бэкапа БД..."
docker-compose exec db pg_dump -U mindwaves_user mindwaves > mindwaves_full_$(date +%Y%m%d_%H%M%S).sql

# Копирование файлов
echo "Копирование миграций..."
docker-compose cp web:/app/main/migrations/ ./main/

echo "Копирование медиа файлов..."
docker-compose cp web:/app/media/ ./

echo "Копирование статических файлов..."
docker-compose cp web:/app/staticfiles/ ./

echo "Копирование логов..."
docker-compose cp web:/app/logs/ ./

echo "=== Синхронизация завершена ==="