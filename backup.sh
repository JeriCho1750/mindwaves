#!/usr/bin/env bash

# Полный бэкап проекта MindWaves: код + .env + все Docker-тома
# Запускать из директории проекта (где лежит docker-compose.yml)

set -Eeuo pipefail
IFS=$'\n\t'

GREEN='\033[0;32m'; YELLOW='\033[1;33m'; RED='\033[0;31m'; CYAN='\033[0;36m'; NC='\033[0m'
step(){ echo -e "${CYAN}➤${NC} $1"; }
ok(){ echo -e "${GREEN}✔${NC} $1"; }
warn(){ echo -e "${YELLOW}⚠${NC} $1"; }
err(){ echo -e "${RED}✘${NC} $1"; }

if [ ! -f docker-compose.yml ]; then
    err "docker-compose.yml не найден. Запустите скрипт из директории проекта."
    exit 1
fi

TS=$(date +%Y%m%d_%H%M%S)
BACKUP_ROOT="backups/${TS}"
mkdir -p "${BACKUP_ROOT}"

echo -e "\n${GREEN}📦 Бэкап MindWaves (${TS})${NC}\n"

# ---------- 1. Дамп базы данных Postgres ----------
step "Дамп PostgreSQL (pg_dump)"
if docker compose ps db --status running | grep -q db; then
    docker compose exec -T db pg_dump -U mindwaves_user -d mindwaves --format=custom \
        > "${BACKUP_ROOT}/postgres_dump.custom" \
        || { err "pg_dump не удался"; exit 1; }
    ok "Дамп БД сохранён: ${BACKUP_ROOT}/postgres_dump.custom"
else
    warn "Контейнер db не запущен, пропускаем pg_dump"
fi

# ---------- 2. Архив тома redis_data ----------
step "Архивируем том redis_data"
docker run --rm \
    -v "$(basename "$(pwd)")_redis_data":/data \
    -v "$(pwd)/${BACKUP_ROOT}":/backup \
    alpine tar czf /backup/redis_data.tar.gz -C /data . \
    && ok "redis_data сохранён" || warn "Не удалось заархивировать redis_data (проверьте имя тома)"

# ---------- 3. Архив тома media_volume ----------
step "Архивируем том media_volume"
docker run --rm \
    -v "$(basename "$(pwd)")_media_volume":/data \
    -v "$(pwd)/${BACKUP_ROOT}":/backup \
    alpine tar czf /backup/media_volume.tar.gz -C /data . \
    && ok "media_volume сохранён" || warn "Не удалось заархивировать media_volume (проверьте имя тома)"

# ---------- 4. Архив тома static_volume ----------
step "Архивируем том static_volume"
docker run --rm \
    -v "$(basename "$(pwd)")_static_volume":/data \
    -v "$(pwd)/${BACKUP_ROOT}":/backup \
    alpine tar czf /backup/static_volume.tar.gz -C /data . \
    && ok "static_volume сохранён" || warn "Не удалось заархивировать static_volume (проверьте имя тома)"

# ---------- 5. Код проекта + .env ----------
step "Архивируем код проекта и .env"
tar czf "${BACKUP_ROOT}/project_code.tar.gz" \
    --exclude='./backups' \
    --exclude='./.git' \
    --exclude='./__pycache__' \
    --exclude='./staticfiles' \
    --exclude='./media' \
    --exclude='./logs' \
    . 2>/dev/null || true
ok "Код проекта сохранён: ${BACKUP_ROOT}/project_code.tar.gz"

echo ""
step "Содержимое папки бэкапа:"
ls -lh "${BACKUP_ROOT}"

echo ""
ok "Бэкап завершён успешно!"
echo -e "${GREEN}Папка:${NC} $(pwd)/${BACKUP_ROOT}"
echo -e "${GREEN}Общий размер:${NC} $(du -sh "${BACKUP_ROOT}" | cut -f1)"
echo ""
echo "Чтобы забрать на свой компьютер:"
echo "  rsync -avz --progress -e \"ssh -p ВАШ_ПОРТ\" $(whoami)@$(hostname -I | awk '{print $1}'):$(pwd)/${BACKUP_ROOT}/ ./${BACKUP_ROOT##*/}/"
echo ""
echo "Финальный единый архив (опционально, делайте это уже НЕ на сервере, если мало места):"
echo "  tar czf mindwaves_backup_${TS}.tar.gz -C backups ${TS}"
