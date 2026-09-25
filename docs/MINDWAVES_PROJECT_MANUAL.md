# 📖 MindWaves Project - Полное руководство

## 📑 Содержание

1. [🚀 Быстрый старт](#быстрый-старт)
2. [🐳 Docker и развертывание](#docker-и-развертывание)
3. [🗄️ Управление базой данных](#управление-базой-данных)
4. [📁 Синхронизация файлов](#синхронизация-файлов)
5. [🔧 Django команды](#django-команды)
6. [🔐 Права доступа](#права-доступа)
7. [📦 Массовая загрузка цитат](#массовая-загрузка-цитат)
8. [📊 SEO мониторинг](#seo-мониторинг)
9. [🛠️ Устранение неполадок](#устранение-неполадок)
10. [📋 Полезные команды](#полезные-команды)

---

## 🚀 Быстрый старт

### Структура проекта
```
/opt/1panel/docker/mindwaves/
├── docker-compose.yml          # Конфигурация Docker
├── dockerfile                  # Образ Django приложения
├── .env                       # Переменные окружения (production)
├── .env.production            # Шаблон переменных
├── fix.sh                     # Скрипт исправления Docker окружения
├── deploy.sh                  # Скрипт развертывания
├── main/                      # Django приложение
├── media/                     # Загруженные файлы
├── staticfiles/               # Статические файлы
├── logs/                      # Логи приложения
└── scripts/                   # Утилиты и скрипты
```

### Первый запуск
```bash
cd /opt/1panel/docker/mindwaves

# 1. Исправить Docker окружение
./fix.sh

# 2. Развернуть проект
./deploy.sh
```

---

## 🐳 Docker и развертывание

### Скрипт fix.sh
Исправляет проблемы Docker окружения:
- Останавливает контейнеры
- Очищает кеш Docker
- Подтягивает образы
- Проверяет .env файл

```bash
./fix.sh
```

### Скрипт deploy.sh
Полное развертывание проекта:
- Создает необходимые директории
- Собирает Docker образы
- Запускает сервисы
- Применяет миграции
- Собирает статические файлы

```bash
./deploy.sh
```

### Управление контейнерами
```bash
# Запустить все сервисы
docker-compose up -d

# Остановить все сервисы
docker-compose down

# Перезапустить конкретный сервис
docker-compose restart web
docker-compose restart db

# Посмотреть статус
docker-compose ps

# Логи сервисов
docker-compose logs -f web
docker-compose logs -f db
```

---

## 🗄️ Управление базой данных

### Параметры подключения
- **Пользователь**: `mindwaves_user`
- **База данных**: `mindwaves`
- **Пароль**: указан в `.env`

### Создание бэкапа
```bash
# Обычный бэкап
docker-compose exec db pg_dump -U mindwaves_user mindwaves > mindwaves_backup_$(date +%Y%m%d_%H%M%S).sql

# Сжатый бэкап
docker-compose exec db pg_dump -U mindwaves_user mindwaves | gzip > mindwaves_backup_$(date +%Y%m%d_%H%M%S).sql.gz
```

### Восстановление из бэкапа
```bash
# Восстановить в существующую БД
docker-compose exec -T db psql -U mindwaves_user -d mindwaves < mindwaves_backup_20250104_120000.sql

# Пересоздать БД и восстановить
docker-compose exec db psql -U mindwaves_user -c "DROP DATABASE IF EXISTS mindwaves;"
docker-compose exec db psql -U mindwaves_user -c "CREATE DATABASE mindwaves;"
docker-compose exec -T db psql -U mindwaves_user -d mindwaves < mindwaves_backup_20250104_120000.sql

# Восстановить из сжатого бэкапа
gunzip -c mindwaves_backup_20250104_120000.sql.gz | docker-compose exec -T db psql -U mindwaves_user -d mindwaves
```

### Подключение к БД
```bash
# Подключиться к PostgreSQL
docker-compose exec db psql -U mindwaves_user mindwaves

# Посмотреть список баз данных
docker-compose exec db psql -U mindwaves_user -l

# Посмотреть пользователей
docker-compose exec db psql -U mindwaves_user -c "\du"
```

---

## 📁 Синхронизация файлов

### Копирование из контейнера на хост
```bash
# Миграции Django
docker-compose cp web:/app/main/migrations/ ./main/

# Медиа файлы (загрузки пользователей)
docker-compose cp web:/app/media/ ./

# Статические файлы
docker-compose cp web:/app/staticfiles/ ./

# Логи приложения
docker-compose cp web:/app/logs/ ./

# Конкретные папки медиа
docker-compose cp web:/app/media/backgrounds/ ./media/
docker-compose cp web:/app/media/videos/ ./media/
docker-compose cp web:/app/media/gallery/ ./media/
docker-compose cp web:/app/media/quote_images/ ./media/
```

### Автоматическая синхронизация

#### Скрипт full_sync.sh (готовый)
Уже существующий скрипт для полной синхронизации:
```bash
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
```

Запуск:
```bash
chmod +x full_sync.sh
./full_sync.sh
```

#### Альтернативный скрипт sync_from_container.sh
Для создания дополнительного скрипта с другим именованием бэкапов:
```bash
#!/bin/bash
echo "=== Синхронизация файлов из контейнера ==="

# Создать папки если не существуют
mkdir -p ./media ./staticfiles ./logs ./main/migrations

# Бэкап БД
echo "Создание бэкапа БД..."
docker-compose exec db pg_dump -U mindwaves_user mindwaves > mindwaves_sync_$(date +%Y%m%d_%H%M%S).sql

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
```

```bash
chmod +x sync_from_container.sh
./sync_from_container.sh
```

---

## 🔧 Django команды

### Миграции
```bash
# Создать новые миграции
docker-compose exec web python manage.py makemigrations

# Применить миграции
docker-compose exec web python manage.py migrate

# Посмотреть статус миграций
docker-compose exec web python manage.py showmigrations

# Скопировать созданные миграции на хост
docker-compose cp web:/app/main/migrations/ ./main/
```

### Статические файлы
```bash
# Собрать статические файлы
docker-compose exec web python manage.py collectstatic --noinput

# Скопировать на хост
docker-compose cp web:/app/staticfiles/ ./
```

### Администрирование
```bash
# Создать суперпользователя
docker-compose exec web python manage.py createsuperuser

# Django shell
docker-compose exec web python manage.py shell

# Очистить кэш
docker-compose exec web python manage.py clear_cache
```

### Войти в контейнер
```bash
# Bash в Django контейнере
docker-compose exec web bash

# Bash в PostgreSQL контейнере
docker-compose exec db bash
```

---

## 🔐 Права доступа

### Установка правильных прав
```bash
# 1. Назначить владельца всему проекту
sudo chown -R jrdeb:jrdeb /opt/1panel/docker/mindwaves

# 2. Базовые права: директории 755, файлы 644
sudo find /opt/1panel/docker/mindwaves -type d -exec chmod 755 {} +
sudo find /opt/1panel/docker/mindwaves -type f -exec chmod 644 {} +

# 3. Исполняемые файлы: все .sh скрипты + manage.py
sudo chmod 755 /opt/1panel/docker/mindwaves/analytics-cron-entrypoint.sh
sudo chmod 755 /opt/1panel/docker/mindwaves/deploy.sh
sudo chmod 755 /opt/1panel/docker/mindwaves/docker-entrypoint.sh
sudo chmod 755 /opt/1panel/docker/mindwaves/fix.sh
sudo chmod 755 /opt/1panel/docker/mindwaves/manage.py

# 4. Папки для записи приложением: 775 + setgid для наследования группы
sudo chmod 775 /opt/1panel/docker/mindwaves/logs
sudo chmod 775 /opt/1panel/docker/mindwaves/media
sudo chmod 775 /opt/1panel/docker/mindwaves/staticfiles
sudo find /opt/1panel/docker/mindwaves/logs -type d -exec chmod g+s {} +
sudo find /opt/1panel/docker/mindwaves/media -type d -exec chmod g+s {} +
sudo find /opt/1panel/docker/mindwaves/staticfiles -type d -exec chmod g+s {} +

# 5. Подпапки media/ тоже 775 (для загрузки файлов)
sudo chmod -R 775 /opt/1panel/docker/mindwaves/media/backgrounds
sudo chmod -R 775 /opt/1panel/docker/mindwaves/media/gallery
sudo chmod -R 775 /opt/1panel/docker/mindwaves/media/quote_images
sudo chmod -R 775 /opt/1panel/docker/mindwaves/media/videos

# 6. Конфиги окружения: только владелец читает (содержат пароли)
sudo chmod 600 /opt/1panel/docker/mindwaves/.env
sudo chmod 600 /opt/1panel/docker/mindwaves/.env.production
sudo chmod 600 /opt/1panel/docker/mindwaves/1panel.env

# 7. __pycache__ папки: 755 (стандартно для Python)
sudo find /opt/1panel/docker/mindwaves -name "__pycache__" -type d -exec chmod 755 {} +
```

### Скрипт для автоматической установки прав
Создайте `fix_permissions.sh`:
```bash
#!/bin/bash
echo "🔐 Установка правильных прав доступа..."

PROJECT_PATH="/opt/1panel/docker/mindwaves"

# Владелец
sudo chown -R jrdeb:jrdeb $PROJECT_PATH

# Базовые права
sudo find $PROJECT_PATH -type d -exec chmod 755 {} +
sudo find $PROJECT_PATH -type f -exec chmod 644 {} +

# Исполняемые файлы
sudo chmod 755 $PROJECT_PATH/*.sh
sudo chmod 755 $PROJECT_PATH/manage.py

# Папки для записи
sudo chmod 775 $PROJECT_PATH/{logs,media,staticfiles}
sudo find $PROJECT_PATH/{logs,media,staticfiles} -type d -exec chmod g+s {} +

# Подпапки media
sudo chmod -R 775 $PROJECT_PATH/media/{backgrounds,gallery,quote_images,videos}

# Конфиги
sudo chmod 600 $PROJECT_PATH/.env*

# Python кеш
sudo find $PROJECT_PATH -name "__pycache__" -type d -exec chmod 755 {} +

echo "✅ Права доступа установлены"
```

---

## 📦 Массовая загрузка цитат

### Доступ к функции
1. Войдите в админку Django: `http://localhost/gramm/`
2. Перейдите в раздел "💬 Quotes with Images"
3. Нажмите кнопку "Bulk Upload"

### Форматы данных

#### JSON формат (рекомендуется)
```json
[
  {
    "title": "Inspiration 1",
    "quote_text": "Life is beautiful and full of possibilities",
    "author": "John Doe",
    "font_family": "serif",
    "font_size": 28,
    "text_color": "#333333",
    "image_filename": "wallhaven-wyxep7.webp"
  },
  {
    "title": "Motivation 2",
    "quote_text": "Never give up on your dreams",
    "author": "Jane Smith",
    "font_family": "sans-serif",
    "font_size": 32,
    "text_color": "#ffffff",
    "image_filename": "wallhaven-d557ym.webp"
  }
]
```

#### CSV формат
```csv
TITLE|QUOTE_TEXT|AUTHOR|FONT_FAMILY|FONT_SIZE|TEXT_COLOR|IMAGE_FILENAME
"Inspiration 1"|"Life is beautiful and full of possibilities"|John Doe|serif|28|#333333|wallhaven-wyxep7.webp
"Motivation 2"|"Never give up on your dreams"|Jane Smith|sans-serif|32|#ffffff|wallhaven-d557ym.webp
```

### Поля данных
| Поле | Обязательное | Описание | Пример |
|------|--------------|----------|---------|
| TITLE | ✅ | Заголовок цитаты | "Inspiration 1" |
| QUOTE_TEXT | ✅ | Текст цитаты | "Life is beautiful" |
| AUTHOR | ❌ | Автор цитаты | "John Doe" |
| FONT_FAMILY | ❌ | Шрифт | serif, sans-serif, cursive, monospace |
| FONT_SIZE | ❌ | Размер шрифта (16-48) | 28 |
| TEXT_COLOR | ❌ | Цвет текста (hex) | #333333 |
| IMAGE_FILENAME | ❌ | Имя файла изображения | image1.webp |

### Примеры файлов
В папке `docs/` есть готовые примеры:
- `example_quotes.json` - Пример JSON формата
- `example_quotes.csv` - Пример CSV формата

### Рекомендации по изображениям
- **Формат**: WebP (рекомендуется), JPG, PNG
- **Размер**: минимум 800x600px
- **Качество**: высокое разрешение для четкости текста
- **Контрастность**: проверяйте читаемость текста на фоне

---

## 📊 SEO мониторинг

### Скрипт seo_monitor.py
Автоматический мониторинг SEO метрик сайта:

```bash
# Запустить SEO мониторинг
docker-compose exec web python /app/scripts/seo_monitor.py
```

### Функции мониторинга
- **Проверка здоровья сайта**: доступность страниц, время ответа
- **SEO элементы**: title, meta description, Open Graph, структурированные данные
- **Аналитика**: статистика посещений, популярные страницы
- **Индексация Google**: проверка присутствия в поисковой выдаче
- **Рекомендации**: автоматические советы по улучшению

### Отчеты
Скрипт создает JSON отчеты с временными метками:
```
seo_report_20250104_120000.json
```

### Ключевые фразы для мониторинга
- inspirational quotes
- mental health quotes
- mindfulness quotes
- healing words
- positive thinking quotes
- mental wellness
- self-care quotes
- motivational quotes

---

## 🛠️ Устранение неполадок

### Проблемы с Docker
```bash
# Полная перезагрузка окружения
./fix.sh
./deploy.sh

# Очистка всех Docker данных (ОСТОРОЖНО!)
docker system prune -a --volumes

# Пересборка без кеша
docker-compose build --no-cache
```

### Проблемы с базой данных
```bash
# Проверить подключение к БД
docker-compose exec db pg_isready -U mindwaves_user -d mindwaves

# Посмотреть логи БД
docker-compose logs db

# Пересоздать БД (ОСТОРОЖНО!)
docker-compose exec db psql -U mindwaves_user -c "DROP DATABASE mindwaves; CREATE DATABASE mindwaves;"
docker-compose exec web python manage.py migrate
```

### Проблемы с правами доступа
```bash
# Исправить права доступа
./fix_permissions.sh

# Проверить владельца файлов
ls -la /opt/1panel/docker/mindwaves/
```

### Проблемы с миграциями
```bash
# Посмотреть статус миграций
docker-compose exec web python manage.py showmigrations

# Откатить миграцию
docker-compose exec web python manage.py migrate main 0001

# Применить конкретную миграцию
docker-compose exec web python manage.py migrate main 0002
```

---

## 📋 Полезные команды

### Быстрые команды
```bash
# Полная синхронизация (БД + файлы)
docker-compose exec db pg_dump -U mindwaves_user mindwaves > backup_$(date +%Y%m%d_%H%M%S).sql && \
docker-compose cp web:/app/main/migrations/ ./main/ && \
docker-compose cp web:/app/media/ ./ && \
docker-compose cp web:/app/logs/ ./

# Перезапуск всех сервисов
docker-compose down && docker-compose up -d

# Просмотр логов в реальном времени
docker-compose logs -f web db

# Очистка логов Docker
docker system prune -f
```

### Мониторинг системы
```bash
# Использование ресурсов контейнерами
docker stats

# Размер образов
docker images

# Использование дискового пространства
docker system df

# Активные контейнеры
docker ps -a
```

### Резервное копирование
```bash
# Создать полный бэкап проекта
BACKUP_DIR="mindwaves_backup_$(date +%Y%m%d_%H%M%S)"
mkdir $BACKUP_DIR

# БД
docker-compose exec db pg_dump -U mindwaves_user mindwaves > $BACKUP_DIR/database.sql

# Файлы
docker-compose cp web:/app/media/ $BACKUP_DIR/
docker-compose cp web:/app/staticfiles/ $BACKUP_DIR/
docker-compose cp web:/app/main/migrations/ $BACKUP_DIR/migrations/
docker-compose cp web:/app/logs/ $BACKUP_DIR/

# Конфиги
cp .env* $BACKUP_DIR/
cp docker-compose.yml $BACKUP_DIR/

echo "Бэкап создан в $BACKUP_DIR"
```

### Обновление проекта
```bash
# 1. Создать бэкап
./sync_from_container.sh

# 2. Остановить сервисы
docker-compose down

# 3. Обновить код
git pull origin main

# 4. Пересобрать и запустить
./deploy.sh

# 5. Проверить статус
docker-compose ps
```

---

## 🔗 Полезные ссылки

- **Сайт**: http://localhost
- **Админка**: http://localhost/gramm/
- **Логи**: `docker-compose logs -f web`
- **Мониторинг**: `docker stats`

---

## 📞 Поддержка

При возникновении проблем:
1. Проверьте логи: `docker-compose logs web db`
2. Убедитесь в правильности прав доступа
3. Попробуйте `./fix.sh` и `./deploy.sh`
4. Создайте бэкап перед внесением изменений

---

*Последнее обновление: $(date +%Y-%m-%d)*
