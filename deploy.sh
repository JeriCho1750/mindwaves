#!/usr/bin/env bash

# Скрипт для развертывания Django приложения в Docker

set -Eeuo pipefail
IFS=$'\n\t'

# ---------- Pretty output ----------
GREEN='\033[0;32m'; YELLOW='\033[1;33m'; RED='\033[0;31m'; CYAN='\033[0;36m'; NC='\033[0m'
step(){ echo -e "${CYAN}➤${NC} $1"; }
ok(){ echo -e "${GREEN}✔${NC} $1"; }
warn(){ echo -e "${YELLOW}⚠${NC} $1"; }
err(){ echo -e "${RED}✘${NC} $1"; }

on_err(){
  err "Деплой упал. Последние логи:";
  docker compose ps || true
  echo ""; docker compose logs --tail=200 || true
}
trap on_err ERR

echo -e "\n${GREEN}🚀 Начинаем развертывание MindWaves...${NC}\n"

# Проверяем наличие .env файла
if [ ! -f .env ]; then
    err ".env не найден. Скопируйте .env.production в .env и настройте переменные"; exit 1
fi

# Создаем необходимые директории
step "Создаем директории (logs, staticfiles, media)"
mkdir -p logs staticfiles media

# Останавливаем существующие контейнеры
step "Останавливаем существующие контейнеры"
docker compose down || true

# Собираем образ web (no-cache)
step "Собираем Docker образы (web)"
docker compose build --no-cache web

# Поднимаем базовые сервисы (если есть в compose): db, redis
step "Запускаем базовые сервисы (db/redis)"
docker compose up -d db redis || true

# Ждем готовность Postgres (если сервис db присутствует)
if docker compose ps | grep -q "db"; then
  step "Ожидание готовности Postgres..."
  # Пытаемся до 60 раз (около 2 минут)
  for i in {1..60}; do
    if docker compose exec -T db pg_isready -U "${POSTGRES_USER:-postgres}" -d "${POSTGRES_DB:-postgres}" >/dev/null 2>&1; then
      ok "Postgres готов"
      break
    fi
    sleep 2
    if [ "$i" -eq 60 ]; then
      warn "Не дождались явного ответа от Postgres, продолжаем..."
    fi
  done
fi

# Запускаем остальные сервисы (включая web и nginx)
step "Запускаем сервисы (web, nginx и пр.)"
docker compose up -d

# Выполняем миграции
step "Применяем миграции базы данных"
docker compose exec web python manage.py migrate

# Создаем суперпользователя (опционально)
echo -ne "${YELLOW}👤 Создать суперпользователя? (y/N): ${NC}"
read -r create_superuser || true
if [[ "${create_superuser:-n}" =~ ^[Yy]$ ]]; then
  docker compose exec web python manage.py createsuperuser || warn "Создание суперпользователя пропущено"
fi

# Собираем статические файлы
step "Собираем статические файлы"
docker compose exec web python manage.py collectstatic --noinput

# Проверяем статус
step "Статус сервисов"
docker compose ps

ok "Развертывание завершено!"
echo -e "${GREEN}🌐 Сайт:${NC} http://localhost"
echo -e "${GREEN}⚙️  Админка:${NC} http://localhost/gramm/\n"
echo "📋 Полезные команды:"
echo "  docker compose logs -f          # Просмотр логов"
echo "  docker compose exec web bash    # Подключение к контейнеру Django"
echo "  docker compose down             # Остановка всех сервисов"
echo "  docker compose up -d            # Запуск всех сервисов"