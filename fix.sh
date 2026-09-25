#!/usr/bin/env bash

set -Eeuo pipefail
IFS=$'\n\t'

# ---------- Pretty output ----------
GREEN='\033[0;32m'; YELLOW='\033[1;33m'; RED='\033[0;31m'; CYAN='\033[0;36m'; NC='\033[0m'
step(){ echo -e "${CYAN}➤${NC} $1"; }
ok(){ echo -e "${GREEN}✔${NC} $1"; }
warn(){ echo -e "${YELLOW}⚠${NC} $1"; }
err(){ echo -e "${RED}✘${NC} $1"; }

trap 'err "Произошла ошибка. См. вывод выше."' ERR

echo -e "\n${GREEN}🔧 Фикс Docker окружения...${NC}\n"

# Останавливаем контейнеры
step "Останавливаем контейнеры (remove orphans)"
docker compose down --remove-orphans || true

# Чистим кеш Docker
step "Очищаем Docker кеш (images/containers/networks)"
docker builder prune -f >/dev/null || true
ok "Кеш очищен"

# Подтягиваем образы сервисов из compose (если описаны)
step "Подтягиваем базовые образы (compose pull)"
docker compose pull || true

# Явно подтягиваем базовый образ python (bookworm)
step "Подтягиваем базовый образ python:3.11-slim-bookworm"
docker pull python:3.13.7-slim-bookworm >/dev/null || true

# Проверка .env
step "Проверяем .env"
if [ ! -f .env ]; then
  warn ".env не найден — создаю из .env.production"
  cp .env.production .env
  warn "Отредактируйте .env перед деплоем"
  exit 1
fi

# Простая проверка содержания .env
if grep -q "[[:space:]]$" .env; then
  warn "В .env найдены пробелы в конце строк — это может ломать парсинг"
fi

ok "Готово. Запустите ${YELLOW}./deploy.sh${NC} для сборки и запуска."

# Optional: immediately run deploy
echo -ne "${YELLOW}▶ Запустить деплой сейчас? (y/N): ${NC}"
read -r run_now || true
if [[ "${run_now:-n}" =~ ^[Yy]$ ]]; then
  if [ -x ./deploy.sh ]; then
    step "Запускаю ./deploy.sh"
    ./deploy.sh || err "deploy.sh завершился с ошибкой"
  else
    warn "deploy.sh не найден или не исполняемый"
  fi
fi