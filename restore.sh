#!/usr/bin/env bash

# Восстановление проекта MindWaves из бэкапа, созданного backup.sh
# Принимает ЛИБО архив (mindwaves_backup_20260925_113700.tar.gz),
# ЛИБО папку напрямую (backups/20260925_113700/ или распакованную куда угодно)
# Использование: ./restore.sh <архив.tar.gz | путь_к_папке>

set -Eeuo pipefail
IFS=$'\n\t'

GREEN='\033[0;32m'; YELLOW='\033[1;33m'; RED='\033[0;31m'; CYAN='\033[0;36m'; NC='\033[0m'
step(){ echo -e "${CYAN}➤${NC} $1"; }
ok(){ echo -e "${GREEN}✔${NC} $1"; }
warn(){ echo -e "${YELLOW}⚠${NC} $1"; }
err(){ echo -e "${RED}✘${NC} $1"; }

if [ $# -lt 1 ]; then
    err "Использование: $0 <архив.tar.gz | путь_к_папке_бэкапа>"
    exit 1
fi

SOURCE="$1"
if [ ! -e "${SOURCE}" ]; then
    err "Не найдено: ${SOURCE}"
    exit 1
fi

if [ ! -f docker-compose.yml ]; then
    err "docker-compose.yml не найден. Запустите скрипт из директории проекта."
    exit 1
fi

echo -e "\n${YELLOW}⚠ ВНИМАНИЕ: восстановление перезапишет текущую БД, media, static и redis-данные.${NC}"
echo -ne "${YELLOW}Продолжить? (y/N): ${NC}"
read -r confirm || true
if [[ ! "${confirm:-n}" =~ ^[Yy]$ ]]; then
    warn "Отменено пользователем"
    exit 0
fi

WORK_DIR=$(mktemp -d)
trap 'rm -rf "${WORK_DIR}"' EXIT

if [ -d "${SOURCE}" ]; then
    step "Источник — папка, используем как есть"
    INNER_DIR="${SOURCE}"
else
    step "Распаковываем архив во временную директорию"
    tar xzf "${SOURCE}" -C "${WORK_DIR}"
    INNER_DIR=$(find "${WORK_DIR}" -mindepth 1 -maxdepth 1 -type d)
fi

# Находим папку с таймстампом внутри архива (backups/<TS>/...)
INNER_DIR=$(find "${WORK_DIR}" -mindepth 1 -maxdepth 1 -type d)
if [ -z "${INNER_DIR}" ]; then
    err "Не удалось найти содержимое бэкапа"
    exit 1
fi
ok "Источник данных: ${INNER_DIR}"

# ---------- 1. Код проекта ----------
if [ -f "${INNER_DIR}/project_code.tar.gz" ]; then
    step "Восстанавливаем код проекта"
    tar xzf "${INNER_DIR}/project_code.tar.gz" -C .
    ok "Код проекта восстановлен"
else
    warn "project_code.tar.gz не найден в архиве, пропускаем"
fi

# ---------- 2. Поднимаем db и redis перед восстановлением данных ----------
step "Запускаем db и redis"
docker compose up -d db redis

step "Ждём готовности Postgres..."
for i in {1..60}; do
    if docker compose exec -T db pg_isready -U mindwaves_user -d mindwaves >/dev/null 2>&1; then
        ok "Postgres готов"
        break
    fi
    sleep 2
    if [ "$i" -eq 60 ]; then
        err "Postgres не поднялся, прерываем"
        exit 1
    fi
done

# ---------- 3. Восстановление БД ----------
if [ -f "${INNER_DIR}/postgres_dump.custom" ]; then
    step "Восстанавливаем базу данных (pg_restore --clean)"
    docker compose exec -T db pg_restore -U mindwaves_user -d mindwaves --clean --if-exists \
        < "${INNER_DIR}/postgres_dump.custom" \
        || warn "pg_restore завершился с предупреждениями (это может быть нормально при --clean на пустой БД)"
    ok "База данных восстановлена"
else
    warn "postgres_dump.custom не найден в архиве, пропускаем восстановление БД"
fi

# ---------- 4. Восстановление тома redis_data ----------
if [ -f "${INNER_DIR}/redis_data.tar.gz" ]; then
    step "Восстанавливаем том redis_data"
    docker compose stop redis
    docker run --rm \
        -v "$(basename "$(pwd)")_redis_data":/data \
        -v "${INNER_DIR}":/backup \
        alpine sh -c "rm -rf /data/* && tar xzf /backup/redis_data.tar.gz -C /data"
    docker compose up -d redis
    ok "redis_data восстановлен"
else
    warn "redis_data.tar.gz не найден в архиве, пропускаем"
fi

# ---------- 5. Восстановление тома media_volume ----------
if [ -f "${INNER_DIR}/media_volume.tar.gz" ]; then
    step "Восстанавливаем том media_volume"
    docker run --rm \
        -v "$(basename "$(pwd)")_media_volume":/data \
        -v "${INNER_DIR}":/backup \
        alpine sh -c "rm -rf /data/* && tar xzf /backup/media_volume.tar.gz -C /data"
    ok "media_volume восстановлен"
else
    warn "media_volume.tar.gz не найден в архиве, пропускаем"
fi

# ---------- 6. Восстановление тома static_volume ----------
if [ -f "${INNER_DIR}/static_volume.tar.gz" ]; then
    step "Восстанавливаем том static_volume"
    docker run --rm \
        -v "$(basename "$(pwd)")_static_volume":/data \
        -v "${INNER_DIR}":/backup \
        alpine sh -c "rm -rf /data/* && tar xzf /backup/static_volume.tar.gz -C /data"
    ok "static_volume восстановлен"
else
    warn "static_volume.tar.gz не найден в архиве, пропускаем"
fi

# ---------- 7. Поднимаем остальные сервисы ----------
step "Запускаем все сервисы"
docker compose up -d

echo ""
ok "Восстановление завершено!"
echo -e "${GREEN}Проверьте статус:${NC} docker compose ps"
echo -e "${GREEN}Логи:${NC} docker compose logs -f"
