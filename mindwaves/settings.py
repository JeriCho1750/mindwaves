import os
import dj_database_url
from decouple import config
from pathlib import Path
from django.utils.translation import gettext_lazy as _
from django.core.cache import cache
from django.core.cache.backends.redis import RedisCache

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = config('SECRET_KEY', default='django-insecure-change-me')
DEBUG = config('DEBUG', default=False, cast=bool)
ADMIN_URL = config('ADMIN_URL', default='admin')

# Allowed hosts for production and Docker
ALLOWED_HOSTS = config('ALLOWED_HOSTS', default='localhost,127.0.0.1,web').split(',')

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'main',
    'game.apps.GameConfig',
    'django.contrib.sitemaps',
    'django_ckeditor_5',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',  # Static files in production
    'django.contrib.sessions.middleware.SessionMiddleware',
    # NOTE: LocaleMiddleware must be after SessionMiddleware and before CommonMiddleware
    'django.middleware.locale.LocaleMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'main.middleware.AnalyticsMiddleware',  # Visitor analytics
]

ROOT_URLCONF = 'mindwaves.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'main.context_processors.guide_asset',
            ],
        },
    },
]

WSGI_APPLICATION = 'mindwaves.wsgi.application'

# Database configuration
if config('DB_HOST', default=None):
    # PostgreSQL (container/production)
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.postgresql',
            'NAME': config('DB_NAME', default='mindwaves'),
            'USER': config('DB_USER', default='mindwaves_user'),
            'PASSWORD': config('DB_PASSWORD'),
            'HOST': config('DB_HOST', default='db'),
            'PORT': config('DB_PORT', default='5432'),
            # Keep DB connections open for reuse (seconds)
            'CONN_MAX_AGE': config('DB_CONN_MAX_AGE', default=60, cast=int),
        }
    }
else:
    # SQLite for development
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
            # Persistent connection pool for SQLite is noop, but keep uniformity
            'CONN_MAX_AGE': config('DB_CONN_MAX_AGE', default=60, cast=int),
        }
    }

# Redis cache settings
REDIS_URL = config('REDIS_URL', default='redis://localhost:6379/0')

# Rate limiting settings
RATELIMIT_ENABLE = True
RATELIMIT_USE_CACHE = 'default'
RATELIMIT_KEY_PREFIX = 'ratelimit'

# Security settings
SECURE_BROWSER_XSS_FILTER = True
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = 'DENY'
SECURE_REFERRER_POLICY = 'strict-origin-when-cross-origin'

# Session settings
SESSION_COOKIE_AGE = config('SESSION_COOKIE_AGE', default=3600, cast=int)  # seconds
# Avoid writing session row on every request (major perf win)
SESSION_SAVE_EVERY_REQUEST = False
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
# Store sessions in cache+DB backend to reduce DB hits and speed up lookups
SESSION_ENGINE = 'django.contrib.sessions.backends.cached_db'

# File upload settings
# Increase limits to allow larger batch uploads via admin
DATA_UPLOAD_MAX_NUMBER_FILES = 1000  # legacy/custom var (kept for compatibility)
DATA_UPLOAD_MAX_NUMBER_FIELDS = 20000  # Django guard for total POST fields (incl. repeated file keys)
DATA_UPLOAD_MAX_MEMORY_SIZE = 104857600  # 100MB
FILE_UPLOAD_MAX_MEMORY_SIZE = 104857600  # 100MB

# Cache settings
CACHES = {
    'default': {
        'BACKEND': 'django_redis.cache.RedisCache',
        'LOCATION': REDIS_URL,
        'OPTIONS': {
            'CLIENT_CLASS': 'django_redis.client.DefaultClient',
            'SOCKET_CONNECT_TIMEOUT': 5,
            'SOCKET_TIMEOUT': 5,
            'RETRY_ON_TIMEOUT': True,
            'MAX_CONNECTIONS': 1000,
            'CONNECTION_POOL_KWARGS': {'max_connections': 100}
        }
    }
}

# DeepL translation settings
DEEPL_ENABLED = config('DEEPL_ENABLED', default=True, cast=bool)
DEEPL_API_KEY = config('DEEPL_API_KEY', default='')
DEEPL_API_KEYS = config('DEEPL_API_KEYS', default='')
DEEPL_DAILY_CHAR_BUDGET = config('DEEPL_DAILY_CHAR_BUDGET', default=500000, cast=int)
DEEPL_REQUEST_TIMEOUT = config('DEEPL_REQUEST_TIMEOUT', default=30, cast=int)
DEEPL_PHASE1_START_UTC = config('DEEPL_PHASE1_START_UTC', default='')
DEEPL_PHASE1_DAYS = config('DEEPL_PHASE1_DAYS', default=30, cast=int)
DEEPL_PHASE1_DAILY_BUDGET = config('DEEPL_PHASE1_DAILY_BUDGET', default=1000000, cast=int)
DEEPL_PHASE2_DAILY_BUDGET = config('DEEPL_PHASE2_DAILY_BUDGET', default=50000, cast=int)
DEEPL_MONTHLY_CHAR_BUDGET = config('DEEPL_MONTHLY_CHAR_BUDGET', default=0, cast=int)

INDEXNOW_ENABLED = config('INDEXNOW_ENABLED', default=False, cast=bool)
INDEXNOW_KEY = config('INDEXNOW_KEY', default='')
INDEXNOW_HOST = config('INDEXNOW_HOST', default='')

# Groq fallback (OpenAI-compatible) — used only if HF fails/unavailable
GROQ_API_KEY = config('GROQ_API_KEY', default='')
GROQ_ENABLED = config('GROQ_ENABLED', default=True, cast=bool)
GROQ_API_KEYS = config('GROQ_API_KEYS', default='')
# Order models by current availability (per diagnostics) — gemma2-9b-it responds 200
GROQ_MODELS = [
    'llama-3.3-70b-versatile',
]
GROQ_REQUEST_TIMEOUT = config('GROQ_REQUEST_TIMEOUT', default=60, cast=int)
GROQ_PRIORITY_LANGS = config('GROQ_PRIORITY_LANGS', default='de,fr,es,it,pt,nl,pl,uk').split(',')
GROQ_ONLY_ENABLED = config('GROQ_ONLY_ENABLED', default=False, cast=bool)
# Optional multi-key rotation
GROQ_API_KEYS = config('GROQ_API_KEYS', default='')
GROQ_MAX_CHUNK_CHARS = 4500

# Accounts rotation and health cache
ACCOUNT_BACKOFF_SECONDS = config('ACCOUNT_BACKOFF_SECONDS', default=900, cast=int)  # 15 min
ACCOUNT_RATE_DELAY_SECONDS = config('ACCOUNT_RATE_DELAY_SECONDS', default=2, cast=int)
GROQ_GLOBAL_RATE_DELAY_SECONDS = config('GROQ_GLOBAL_RATE_DELAY_SECONDS', default=2, cast=float)
DEEPL_456_COOLDOWN_SECONDS = config('DEEPL_456_COOLDOWN_SECONDS', default=900, cast=int) # 15 min
GROQ_429_BACKOFF_BASE_SECONDS = config('GROQ_429_BACKOFF_BASE_SECONDS', default=60, cast=int)
GROQ_429_BACKOFF_MAX_SECONDS = config('GROQ_429_BACKOFF_MAX_SECONDS', default=900, cast=int)
MODEL_HEALTH_TTL_SECONDS = config('MODEL_HEALTH_TTL_SECONDS', default=900, cast=int)  # 15 min

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]

LANGUAGE_CODE = 'en'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True

# Supported languages (ru removed per request)
LANGUAGES = (
    ('en', _('English')),
    ('de', _('German')),
    ('fr', _('French')),
    ('es', _('Spanish')),
    ('it', _('Italian')),
    ('pt', _('Portuguese')),
    ('nl', _('Dutch')),
    ('pl', _('Polish')),
    ('uk', _('Ukrainian')),
)

# Locale directories for gettext (.po/.mo)
LOCALE_PATHS = [
    BASE_DIR / 'locale',
]

# Static files
STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
STATICFILES_DIRS = [BASE_DIR / 'static'] if (BASE_DIR / 'static').exists() else []
# Enable hashed filenames + gzip/brotli with WhiteNoise and immutable caching on Nginx
STATICFILES_STORAGE = 'whitenoise.storage.CompressedManifestStaticFilesStorage'

# Media files
MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

# CKEditor 5 (django_ckeditor_5)
CKEDITOR_5_CUSTOM_CDN = '/static/vendor/ckeditor5/ckeditor5.js'
CKEDITOR_5_FILE_STORAGE = 'django.core.files.storage.FileSystemStorage'
CKEDITOR_5_UPLOADS_PATH = 'uploads/'
CKEDITOR_5_ALLOW_ALL_FILE_TYPES = True
CKEDITOR_5_IMAGE_BACKEND = 'pillow'
CKEDITOR_5_CONFIGS = {
    'default': {
        'toolbar': [
            'heading', '|', 'bold', 'italic', 'link', 'bulletedList', 'numberedList', 'blockQuote',
            '|', 'insertTable', 'imageUpload', 'mediaEmbed', 'undo', 'redo'
        ],
        'heading': {
            'options': [
                {'model': 'paragraph', 'title': 'Paragraph', 'class': 'ck-heading_paragraph'},
                {'model': 'heading1', 'view': 'h1', 'title': 'Heading 1', 'class': 'ck-heading_heading1'},
                {'model': 'heading2', 'view': 'h2', 'title': 'Heading 2', 'class': 'ck-heading_heading2'},
                {'model': 'heading3', 'view': 'h3', 'title': 'Heading 3', 'class': 'ck-heading_heading3'},
            ]
        },
        'height': 300,
        'mediaEmbed': {'previewsInData': True}
    },
    'article': {
        'toolbar': [
            'heading', '|', 'bold', 'italic', 'underline', 'strikethrough', 'code', 'link',
            '|', 'alignment', 'bulletedList', 'numberedList', 'outdent', 'indent', 'blockQuote',
            '|', 'codeBlock', 'highlight', 'horizontalLine', 'removeFormat',
            '|', 'insertTable', 'imageUpload', 'imageInsert', 'mediaEmbed', 'htmlEmbed', 'sourceEditing',
            '|', 'findAndReplace', 'undo', 'redo'
        ],
        'heading': {
            'options': [
                {'model': 'paragraph', 'title': 'Paragraph', 'class': 'ck-heading_paragraph'},
                {'model': 'heading1', 'view': 'h1', 'title': 'Heading 1', 'class': 'ck-heading_heading1'},
                {'model': 'heading2', 'view': 'h2', 'title': 'Heading 2', 'class': 'ck-heading_heading2'},
                {'model': 'heading3', 'view': 'h3', 'title': 'Heading 3', 'class': 'ck-heading_heading3'},
                {'model': 'heading4', 'view': 'h4', 'title': 'Heading 4', 'class': 'ck-heading_heading4'},
            ]
        },
        'image': {
            'toolbar': [
                'imageTextAlternative', 'toggleImageCaption', '|',
                'imageStyle:inline', 'imageStyle:block', 'imageStyle:side', '|',
                'resizeImage'
            ],
            'styles': ['inline', 'block', 'side']
        },
        'table': {'contentToolbar': ['tableColumn', 'tableRow', 'mergeTableCells']},
        'highlight': {
            'options': [
                {'model': 'yellowMarker', 'class': 'marker-yellow', 'title': 'Yellow marker', 'color': 'var(--ck-highlight-marker-yellow)', 'type': 'marker'},
                {'model': 'greenMarker', 'class': 'marker-green', 'title': 'Green marker', 'color': 'var(--ck-highlight-marker-green)', 'type': 'marker'},
                {'model': 'pinkMarker', 'class': 'marker-pink', 'title': 'Pink marker', 'color': 'var(--ck-highlight-marker-pink)', 'type': 'marker'},
                {'model': 'blueMarker', 'class': 'marker-blue', 'title': 'Blue marker', 'color': 'var(--ck-highlight-marker-blue)', 'type': 'marker'},
                {'model': 'redPen', 'class': 'pen-red', 'title': 'Red pen', 'color': 'var(--ck-highlight-pen-red)', 'type': 'pen'},
                {'model': 'greenPen', 'class': 'pen-green', 'title': 'Green pen', 'color': 'var(--ck-highlight-pen-green)', 'type': 'pen'}
            ]
        },
        'codeBlock': {
            'languages': [
                {'language': 'plaintext', 'label': 'Plain text'},
                {'language': 'javascript', 'label': 'JavaScript'},
                {'language': 'typescript', 'label': 'TypeScript'},
                {'language': 'java', 'label': 'Java'},
                {'language': 'python', 'label': 'Python'},
                {'language': 'go', 'label': 'Go'},
                {'language': 'c', 'label': 'C'},
                {'language': 'cpp', 'label': 'C++'},
                {'language': 'csharp', 'label': 'C#'},
                {'language': 'ruby', 'label': 'Ruby'},
                {'language': 'php', 'label': 'PHP'},
                {'language': 'bash', 'label': 'Bash'},
                {'language': 'json', 'label': 'JSON'},
                {'language': 'yaml', 'label': 'YAML'},
                {'language': 'markdown', 'label': 'Markdown'}
            ]
        },
        'alignment': {'options': ['left', 'center', 'right', 'justify']},
        'mediaEmbed': {'previewsInData': True},
        'height': 480,
        'removePlugins': [
            'ExportPdf', 'ExportWord', 'AIAssistant',
            'RealTimeCollaborativeComments', 'RealTimeCollaborativeTrackChanges', 'RealTimeCollaboration',
            'PresenceList', 'Comments', 'TrackChanges', 'RevisionHistory',
            'Pagination', 'WProofreader', 'MathType'
        ],
    }
}

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# ===== TRANSLATION PROVIDERS (optional) =====
# Improve quality/limits via env or .env
MYMEMORY_EMAIL = config('MYMEMORY_EMAIL', default='')
LIBRETRANSLATE_URL = config('LIBRETRANSLATE_URL', default='')
LIBRETRANSLATE_API_KEY = config('LIBRETRANSLATE_API_KEY', default='')

# CSRF trusted origins (global base; can be extended in prod block below)
CSRF_TRUSTED_ORIGINS = [
    'http://localhost',
    'http://localhost:8080',
    'http://127.0.0.1',
    'http://127.0.0.1:8080',
    'https://mindwaves.live',
    'https://www.mindwaves.live',
    'https://mindwaves.life',
    'https://www.mindwaves.life',
    'http://mindwaves.life',
    'http://www.mindwaves.life',
]

# Allow extra CSRF origins from env (comma-separated)
extra_csrf = config('EXTRA_CSRF_ORIGINS', default='')
if extra_csrf:
    CSRF_TRUSTED_ORIGINS += [o.strip() for o in extra_csrf.split(',') if o.strip()]

# Production security overrides (for Cloudflare Tunnel + Nginx proxy)
if not DEBUG:
    # Ensure www host exists
    if 'www.mindwaves.live' not in ALLOWED_HOSTS:
        ALLOWED_HOSTS.append('www.mindwaves.live')

    if 'mindwaves.live' not in ALLOWED_HOSTS:
        ALLOWED_HOSTS.append('mindwaves.live')

    server_ip = config('SERVER_IP', default='').strip()
    if server_ip and server_ip not in ALLOWED_HOSTS:
        ALLOWED_HOSTS.append(server_ip)
    
    # Cookies and proxy-related settings (no enforced HTTPS redirect due to CF tunnel)
    CSRF_COOKIE_SECURE = False
    CSRF_COOKIE_HTTPONLY = False
    CSRF_COOKIE_SAMESITE = 'Lax'
    CSRF_USE_SESSIONS = False
    
    SESSION_COOKIE_SECURE = False
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'

    SECURE_SSL_REDIRECT = config('SECURE_SSL_REDIRECT', default=False, cast=bool)
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SECURE_HSTS_SECONDS = config('SECURE_HSTS_SECONDS', default=0, cast=int)
    SECURE_HSTS_INCLUDE_SUBDOMAINS = config('SECURE_HSTS_INCLUDE_SUBDOMAINS', default=False, cast=bool)
    SECURE_HSTS_PRELOAD = config('SECURE_HSTS_PRELOAD', default=False, cast=bool)

    # Trust upstream proxies
    USE_X_FORWARDED_HOST = True
    USE_X_FORWARDED_PORT = True

    # Use Cached template loader in production (large speedup for templates)
    # When specifying loaders explicitly, APP_DIRS must be False.
    TEMPLATES[0]['APP_DIRS'] = False
    TEMPLATES[0]['OPTIONS']['loaders'] = [
        (
            'django.template.loaders.cached.Loader',
            [
                'django.template.loaders.filesystem.Loader',
                'django.template.loaders.app_directories.Loader',
            ],
        )
    ]

# Logging
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'verbose': {
            'format': '{levelname} {asctime} {module} {process:d} {thread:d} {message}',
            'style': '{',
        },
        'simple': {
            'format': '{levelname} {message}',
            'style': '{',
        },
    },
    'handlers': {
        'file': {
            'level': 'INFO',
            'class': 'logging.FileHandler',
            'filename': BASE_DIR / 'logs' / 'django.log',
            'formatter': 'verbose',
        },
        'console': {
            'level': 'INFO',
            'class': 'logging.StreamHandler',
            'formatter': 'simple',
        },
    },
    'root': {
        'handlers': ['file', 'console'],
        'level': 'INFO',
    },
    'loggers': {
        'django': {
            'handlers': ['file', 'console'],
            'level': 'INFO',
            'propagate': False,
        },
    },
}

# ===== ANALYTICS SETTINGS =====

# Analytics
ANALYTICS_ENABLED = config('ANALYTICS_ENABLED', default=True, cast=bool)
ANALYTICS_DATA_RETENTION_DAYS = config('ANALYTICS_DATA_RETENTION_DAYS', default=365, cast=int)
ANALYTICS_DAILY_REPORT_TIME = config('ANALYTICS_DAILY_REPORT_TIME', default='09:00')

# Telegram Bot
TELEGRAM_BOT_TOKEN = config('TELEGRAM_BOT_TOKEN', default='')
TELEGRAM_CHAT_ID = config('TELEGRAM_CHAT_ID', default='')

# Email settings
EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'
EMAIL_HOST = config('EMAIL_HOST', default='smtp-relay.brevo.com')
EMAIL_PORT = config('EMAIL_PORT', cast=int, default=587)
EMAIL_HOST_USER = config('EMAIL_HOST_USER', default='')
EMAIL_HOST_PASSWORD = config('EMAIL_HOST_PASSWORD', default='')  # set in .env
EMAIL_USE_TLS = config('EMAIL_USE_TLS', cast=bool, default=True)
EMAIL_USE_SSL = config('EMAIL_USE_SSL', cast=bool, default=False)
DEFAULT_FROM_EMAIL = config('DEFAULT_FROM_EMAIL', default='Mindwaves <orion@mindwaves.life>')
SERVER_EMAIL = config('SERVER_EMAIL', default='Mindwaves <orion@mindwaves.life>')
EMAIL_SUBJECT_PREFIX = config('EMAIL_SUBJECT_PREFIX', default='[Mindwaves] ')
EMAIL_TIMEOUT = config('EMAIL_TIMEOUT', cast=int, default=10)

# When testing anti-spam / rate limits, you may want forms to behave normally
# without consuming external SMTP quota.
DISABLE_EMAIL_SENDING = config('DISABLE_EMAIL_SENDING', cast=bool, default=False)
if DISABLE_EMAIL_SENDING:
    EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'

# Cloudflare Turnstile (anti-bot)
TURNSTILE_ENABLED = config('TURNSTILE_ENABLED', cast=bool, default=False)
TURNSTILE_SITE_KEY = config('TURNSTILE_SITE_KEY', default='')
TURNSTILE_SECRET_KEY = config('TURNSTILE_SECRET_KEY', default='')

# Brevo API integration (for bypassing blocked SMTP ports)
BREVO_API_KEY = config('BREVO_API_KEY', default='')

# SMTP mode guard: port 465 expects SSL, port 587 expects STARTTLS.
if EMAIL_PORT == 465:
    EMAIL_USE_SSL = True
    EMAIL_USE_TLS = False

# Safety guard: TLS and SSL are mutually exclusive. Prefer STARTTLS (TLS on port 587).
if EMAIL_USE_TLS and EMAIL_USE_SSL:
    # Prefer TLS for Brevo; disable SSL if both are accidentally enabled via env
    EMAIL_USE_SSL = False

# ===== TRANSLATION SETTINGS =====

# Translation providers (optional, improve quality/limits)
# Set your email to increase MyMemory limits, or leave empty
MYMEMORY_EMAIL = config('MYMEMORY_EMAIL', default='')
# If you run your own LibreTranslate instance, set URL and API key
LIBRETRANSLATE_URL = config('LIBRETRANSLATE_URL', default='')
LIBRETRANSLATE_API_KEY = config('LIBRETRANSLATE_API_KEY', default='')

# HuggingFace Inference API (primary translation provider)
HUGGINGFACE_API_TOKEN = config('HUGGINGFACE_API_TOKEN', default='')
HUGGINGFACE_DAILY_CHAR_BUDGET = config('HUGGINGFACE_DAILY_CHAR_BUDGET', default=150000, cast=int)
HUGGINGFACE_STOP_ON_EXHAUSTED = config('HUGGINGFACE_STOP_ON_EXHAUSTED', default=True, cast=bool)
# Delay between consecutive HF requests in seconds (global throttle to avoid 429)
# Reduce from 120 to a more practical default; can be overridden via env
HUGGINGFACE_REQUEST_DELAY_SECONDS = config('HUGGINGFACE_REQUEST_DELAY_SECONDS', default=15, cast=float)

# Fallback model candidates per language (ordered). Can be overridden by env by
# providing a JSON mapping in HUGGINGFACE_MODELS if needed.
# By default we try Helsinki first (fast), then M2M100, then NLLB.
HUGGINGFACE_MODELS = {
    'de': ['Helsinki-NLP/opus-mt-en-de', 'facebook/m2m100_418M', 'facebook/nllb-200-3.3B'],
    'fr': ['Helsinki-NLP/opus-mt-en-fr', 'facebook/m2m100_418M', 'facebook/nllb-200-3.3B'],
    'es': ['Helsinki-NLP/opus-mt-en-es', 'facebook/m2m100_418M', 'facebook/nllb-200-3.3B'],
    'it': ['Helsinki-NLP/opus-mt-en-it', 'facebook/m2m100_418M', 'facebook/nllb-200-3.3B'],
    'pt': ['Helsinki-NLP/opus-mt-en-pt', 'facebook/m2m100_418M', 'facebook/nllb-200-3.3B'],
    'nl': ['Helsinki-NLP/opus-mt-en-nl', 'facebook/m2m100_418M', 'facebook/nllb-200-3.3B'],
    'pl': ['Helsinki-NLP/opus-mt-en-pl', 'facebook/m2m100_418M', 'facebook/nllb-200-3.3B'],
    'uk': ['Helsinki-NLP/opus-mt-en-uk', 'facebook/m2m100_418M', 'facebook/nllb-200-3.3B'],
}