"""
Farmora — Django settings.
All secrets and environment-specific values come from .env (see .env.example).
Never commit real secrets to git.
"""

from datetime import timedelta
from pathlib import Path

from decouple import config, Csv

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = config("SECRET_KEY")
DEBUG = config("DEBUG", default=False, cast=bool)
ALLOWED_HOSTS = config("ALLOWED_HOSTS", default="localhost,127.0.0.1", cast=Csv())
# Container health checks call the app as "localhost" from inside its own
# container, whatever the public domain is.
for _local_host in ("localhost", "127.0.0.1"):
    if _local_host not in ALLOWED_HOSTS:
        ALLOWED_HOSTS.append(_local_host)

# Shared by Channels (db 0), the cache (db 1) and Celery (db 2).
REDIS_URL = config("REDIS_URL", default="redis://localhost:6379").rstrip("/")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # third party
    "rest_framework",
    "rest_framework_simplejwt",
    "rest_framework_simplejwt.token_blacklist",
    "django_filters",
    "corsheaders",
    "drf_spectacular",
    "channels",
    # local apps
    "users",
    "listings",
    "bidding",
    "notifications",
    "messaging",
    "reviews",
    "nutrition",
    "vet",
    "disease_detection",
    "chatbot",
    "pricing",
    "fraud_detection",
    "recommendations",
    "payments",
    "safety",
    "audit",
]

# Video calling provider for Vet-on-Demand — see vet/video.py. "daily"
# embeds the call in the page (needs DAILY_API_KEY); "jitsi" is free with
# no key and opens a new tab; "p2p" is Farmora's own free in-page call
# (no account needed); "stub" runs the flow with no real video.
VIDEO_PROVIDER = config("VIDEO_PROVIDER", default="jitsi")
JITSI_DOMAIN = config("JITSI_DOMAIN", default="meet.jit.si")
# Daily.co (VIDEO_PROVIDER=daily): in-page calls. Free account at
# dashboard.daily.co → Developers → API key. Without a key, Jitsi is used.
DAILY_API_KEY = config("DAILY_API_KEY", default="")
# VIDEO_PROVIDER=p2p: Farmora's own browser-to-browser call (vet/consumers.py
# carries the set-up messages). STUN lets browsers on different networks
# find each other; Google's public STUN server is free and needs no key.
VIDEO_P2P_ICE_SERVERS = [{"urls": ["stun:stun.l.google.com:19302", "stun:stun1.l.google.com:19302"]}]

# AI Chatbot (Farmora Bot) — see chatbot/provider.py. Leave blank to run
# on the disclosed stub provider (no external calls, honest placeholder
# replies); set a real key to switch to live Gemini responses automatically.
# Reuses GOOGLE_GEMINI_API_KEY, already reserved in .env.example for this
# exact module.
GEMINI_API_KEY = config("GOOGLE_GEMINI_API_KEY", default="")

# Google Cloud Vision API key for the disease detection quality gate (see
# disease_detection/quality.py). Blank = StubImageQualityProvider, which
# passes every image through unchecked rather than pretending to verify it.
GOOGLE_CLOUD_VISION_API_KEY = config("GOOGLE_CLOUD_VISION_API_KEY", default="")

# Local, offline cattle-only gate in front of the disease model
# (disease_detection/species_gate.py). Set
# DISEASE_CATTLE_GATE_ENABLED=False only to compare behaviour or debug.
DISEASE_CATTLE_GATE_ENABLED = config("DISEASE_CATTLE_GATE_ENABLED", default=True, cast=bool)
# Google Vision is optional and OFF by default. Set this to True
# (with GOOGLE_CLOUD_VISION_API_KEY) only if you want Vision's extra labels on top
# of the local gate.
DISEASE_QUALITY_USE_VISION = config("DISEASE_QUALITY_USE_VISION", default=False, cast=bool)

# Path to the legacy engineered-features (.joblib) classifier bundle —
# superseded by the torch model below, kept only for rollback/comparison.
# Blank/missing file = skipped in classifier resolution.
DISEASE_MODEL_PATH = config("DISEASE_MODEL_PATH", default="")

# Path to the trained torch disease-detection model (see
# disease_detection/classifier.py — TorchDiseaseClassifier). Defaults to
# the model shipped in-repo; override only to test a retrained model
# without replacing the shipped file. Blank/missing file falls through to
# the legacy model, then the stub — see get_disease_classifier().
DISEASE_MODEL_TORCH_PATH = config("DISEASE_MODEL_TORCH_PATH", default="")

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    # Serves collected static files (Django admin's CSS/JS) in production,
    # compressed and with far-future cache headers.
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# --- Database ---
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": config("DB_NAME", default="farmora"),
        "USER": config("DB_USER", default="farmora_user"),
        "PASSWORD": config("DB_PASSWORD", default=""),
        "HOST": config("DB_HOST", default="localhost"),
        "PORT": config("DB_PORT", default="5432"),
    }
}

# --- Custom user model ---
AUTH_USER_MODEL = "users.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Karachi"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

# Slim Docker images ship without /etc/mime.types, so Python can't name these
# types and media is served as application/octet-stream. With the
# X-Content-Type-Options: nosniff header, browsers then refuse to show the
# photo. .jfif is what Windows calls many downloaded JPEGs.
import mimetypes  # noqa: E402

for _type, _ext in (("image/webp", ".webp"), ("image/jpeg", ".jfif"), ("image/avif", ".avif"), ("image/heic", ".heic")):
    mimetypes.add_type(_type, _ext)

# Identity/verification documents (CNIC, PVMC license) live here instead of
# MEDIA_ROOT. This directory is never mounted under any public URL — the
# only way to read a file from it is through the authenticated
# users.views.ServeVerificationDocument view, which checks that the
# requester is either the document's owner or staff.
PRIVATE_MEDIA_ROOT = BASE_DIR / "private_media"

# --- File storage ---
# Default: local disk (MEDIA_ROOT / PRIVATE_MEDIA_ROOT, a Docker volume in
# production, with Nginx serving /media/). Set AWS_STORAGE_BUCKET_NAME to
# store uploads in S3 or any S3-compatible service (Cloudflare R2,
# DigitalOcean Spaces, Backblaze B2) instead — needed once the app runs on
# more than one server, and the easy way to put photos behind a CDN.
AWS_STORAGE_BUCKET_NAME = config("AWS_STORAGE_BUCKET_NAME", default="")
USE_S3 = bool(AWS_STORAGE_BUCKET_NAME)
AWS_ACCESS_KEY_ID = config("AWS_ACCESS_KEY_ID", default="")
AWS_SECRET_ACCESS_KEY = config("AWS_SECRET_ACCESS_KEY", default="")
AWS_S3_REGION_NAME = config("AWS_S3_REGION_NAME", default="") or None
# For R2/Spaces/B2, e.g. https://<account>.r2.cloudflarestorage.com
AWS_S3_ENDPOINT_URL = config("AWS_S3_ENDPOINT_URL", default="") or None
# Optional CDN/public domain for public media, e.g. media.farmora.pk
AWS_S3_CUSTOM_DOMAIN = config("AWS_S3_CUSTOM_DOMAIN", default="") or None
AWS_S3_FILE_OVERWRITE = False

STORAGES = {
    "default": (
        {
            "BACKEND": "storages.backends.s3.S3Storage",
            # Listing photos, profile pictures: public, cacheable URLs.
            "OPTIONS": {"location": "media", "querystring_auth": False,
                        "object_parameters": {"CacheControl": "public, max-age=31536000"}},
        }
        if USE_S3
        else {"BACKEND": "django.core.files.storage.FileSystemStorage"}
    ),
    "staticfiles": {
        "BACKEND": (
            "whitenoise.storage.CompressedManifestStaticFilesStorage"
            if not DEBUG
            else "django.contrib.staticfiles.storage.StaticFilesStorage"
        ),
    },
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Django REST Framework ---
REST_FRAMEWORK = {
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "config.jwt_enforcement.EnforcingJWTAuthentication",
    ),
    "DEFAULT_PERMISSION_CLASSES": (
        "rest_framework.permissions.IsAuthenticated",
    ),
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 20,
    "DEFAULT_FILTER_BACKENDS": ("django_filters.rest_framework.DjangoFilterBackend",),
    "DEFAULT_THROTTLE_CLASSES": (
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
        "rest_framework.throttling.ScopedRateThrottle",
    ),
    "DEFAULT_THROTTLE_RATES": {
        "anon": "30/min",
        "user": "120/min",
        # Tighter, endpoint-specific limits for sensitive actions:
        "login": "10/min",
        "register": "10/hour",
        # Each request can send an email — low enough that the endpoint
        # can't be used to flood someone's inbox.
        "password_reset": "5/hour",
        "report": "20/hour",
        "bid": "30/min",
        # Checkout creation is cheap for us but each attempt creates a row
        # and (with a real gateway) an upstream transaction. 10/min is far
        # above any honest usage and low enough to make enumeration dull.
        "payment": "10/min",
        # Gemini calls cost real money per request and take ~1-3s — a tighter
        # limit than the general "user" rate protects both the API budget
        # and against one user's widget accidentally hammering the endpoint
        # (e.g. a frontend bug retrying in a loop).
        "chat": "20/min",
    },
}

# --- JWT ---
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=30),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
}

# --- CORS (frontend runs on a different port during development) ---
CORS_ALLOWED_ORIGINS = config(
    "CORS_ALLOWED_ORIGINS", default="http://localhost:5173", cast=Csv()
)
CORS_ALLOW_CREDENTIALS = True

# --- Channels (WebSockets for bidding + messaging, wired up in Phase 1) ---
CHANNEL_LAYERS = {
    "default": {
        "BACKEND": "channels_redis.core.RedisChannelLayer",
        "CONFIG": {"hosts": [REDIS_URL]},
    }
}

# --- Cache ---
# Shared Redis cache. Rate limits, listing view de-duplication and the
# homepage stats all live here; a per-process memory cache would give each
# web worker its own separate counts (so N workers = N x the rate limit).
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": f"{REDIS_URL}/1",
        "KEY_PREFIX": "farmora",
    }
}

# --- Background jobs (Celery) ---
# Worker + beat run as their own services (see docker-compose files and
# config/celery.py for the schedule).
CELERY_BROKER_URL = config("CELERY_BROKER_URL", default=f"{REDIS_URL}/2")
CELERY_TASK_ALWAYS_EAGER = config("CELERY_TASK_ALWAYS_EAGER", default=False, cast=bool)
CELERY_TASK_ACKS_LATE = True
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_TASK_TIME_LIMIT = 5 * 60
CELERY_TIMEZONE = "Asia/Karachi"
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True

# --- Email ---
# Defaults to printing emails to the console/log instead of sending them —
# safe for local dev, and honest: nothing here pretends to deliver real
# email until real SMTP credentials are set via env vars in production.
EMAIL_BACKEND = config(
    "EMAIL_BACKEND", default="django.core.mail.backends.console.EmailBackend"
)
EMAIL_HOST = config("EMAIL_HOST", default="")
EMAIL_PORT = config("EMAIL_PORT", default=587, cast=int)
EMAIL_HOST_USER = config("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = config("EMAIL_HOST_PASSWORD", default="")
EMAIL_USE_TLS = config("EMAIL_USE_TLS", default=True, cast=bool)
DEFAULT_FROM_EMAIL = config("DEFAULT_FROM_EMAIL", default="Farmora <noreply@farmora.dev>")

# --- SMS (registration OTP over phone) ---
# Same "empty by default, real once configured" pattern as email above —
# see users/sms.py. Leave unset to fall back to logging the code instead
# of sending a real text (fine for local dev/testing).
TWILIO_ACCOUNT_SID = config("TWILIO_ACCOUNT_SID", default="")
TWILIO_AUTH_TOKEN = config("TWILIO_AUTH_TOKEN", default="")
TWILIO_FROM_NUMBER = config("TWILIO_FROM_NUMBER", default="")

# --- Google Sign-In ---
# A Google Cloud OAuth 2.0 Client ID (public value, safe in frontend code).
# Get one at https://console.cloud.google.com/apis/credentials — create an
# "OAuth client ID" of type "Web application", add this site's origin
# under "Authorized JavaScript origins", then set GOOGLE_CLIENT_ID here in
# backend/.env AND VITE_GOOGLE_CLIENT_ID in frontend/.env to the same
# value. Until set, the Google button explains it isn't configured yet
# instead of pretending to sign anyone in (see GoogleLoginView).
GOOGLE_CLIENT_ID = config("GOOGLE_CLIENT_ID", default="")

# --- Client IP ---
# How many reverse proxies (Nginx, a load balancer...) sit in front of the
# app and append to X-Forwarded-For. 0 = trust none and use the TCP peer
# address. Set to the real count in production, e.g. 1 behind one Nginx.
# See bidding/serializers.py, _get_client_ip.
NUM_TRUSTED_PROXIES = config("NUM_TRUSTED_PROXIES", default=0, cast=int)

# --- Security hardening (auto-enabled when DEBUG=False) ---
if not DEBUG:
    # Nginx terminates HTTPS and tells Django via X-Forwarded-Proto.
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = config("SECURE_SSL_REDIRECT", default=True, cast=bool)
    # Internal health checks come over plain HTTP from inside Docker.
    SECURE_REDIRECT_EXEMPT = [r"^api/health/$"]
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_BROWSER_XSS_FILTER = True
    X_FRAME_OPTIONS = "DENY"

# ---------------------------------------------------------------------------
# Payments
#
# Farmora charges for exactly two things: featured-listing promotion and
# veterinary consultation fees. It does NOT process payment for the animals
# themselves — buyer and seller settle directly, so the platform never holds
# third-party funds and needs no escrow licence. See payments/models.py.
# ---------------------------------------------------------------------------
# "MOCK" ships as the default so a fresh clone has a working, demonstrable
# payment flow with zero credentials. Switch to "JAZZCASH" once you have
# sandbox keys (free self-registration at sandbox.jazzcash.com.pk).
PAYMENT_PROVIDER = config("PAYMENT_PROVIDER", default="MOCK")

# Fail closed: the mock gateway approves payments with an unsigned button
# press, so a production deploy that forgot to set PAYMENT_PROVIDER must
# refuse to start rather than quietly run with fake payments.
if not DEBUG and PAYMENT_PROVIDER.upper() == "MOCK":
    from django.core.exceptions import ImproperlyConfigured

    raise ImproperlyConfigured(
        "PAYMENT_PROVIDER is MOCK but DEBUG is False. Set PAYMENT_PROVIDER=JAZZCASH "
        "(with its credentials) in backend/.env before running in production."
    )

JAZZCASH_MERCHANT_ID = config("JAZZCASH_MERCHANT_ID", default="")
JAZZCASH_PASSWORD = config("JAZZCASH_PASSWORD", default="")
JAZZCASH_HASH_KEY = config("JAZZCASH_HASH_KEY", default="")
JAZZCASH_CHECKOUT_URL = config(
    "JAZZCASH_CHECKOUT_URL",
    default="https://sandbox.jazzcash.com.pk/CustomerPortal/transactionmanagement/merchantform/",
)
JAZZCASH_TXN_EXPIRY_HOURS = config("JAZZCASH_TXN_EXPIRY_HOURS", default=1, cast=int)

# Platform commission on each paid consultation. The vet is owed the rest.
# 0.15 = 15%, recorded per-payment at the rate in force that day.
VET_PLATFORM_COMMISSION_RATE = config("VET_PLATFORM_COMMISSION_RATE", default=0.15, cast=float)

# Where the gateway sends the customer's browser after payment.
FRONTEND_URL = config("FRONTEND_URL", default="http://localhost:5173")


# Django admin forms post from the site's own origin(s).
CSRF_TRUSTED_ORIGINS = config("CSRF_TRUSTED_ORIGINS", default=FRONTEND_URL, cast=Csv())

# ---------------------------------------------------------------------------
# API documentation (drf-spectacular): /api/schema/ and /api/docs/.
# Public in development; staff-only in production, since it lists every
# admin endpoint too.
# ---------------------------------------------------------------------------
SPECTACULAR_SETTINGS = {
    "TITLE": "Farmora API",
    "DESCRIPTION": "REST API behind the Farmora web app. Authenticate with a JWT access token: "
                   "`Authorization: Bearer <token>` (from POST /api/auth/login/).",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "SERVE_PERMISSIONS": (
        ["rest_framework.permissions.AllowAny"] if DEBUG else ["rest_framework.permissions.IsAdminUser"]
    ),
    "COMPONENT_SPLIT_REQUEST": True,
}

# ---------------------------------------------------------------------------
# Logging — everything to stdout, where Docker collects it
# (`docker compose logs`), one line per event with level and source.
# ---------------------------------------------------------------------------
LOG_LEVEL = config("LOG_LEVEL", default="INFO")
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "standard": {"format": "%(asctime)s %(levelname)s [%(name)s] %(message)s"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "standard"},
    },
    "root": {"handlers": ["console"], "level": LOG_LEVEL},
    "loggers": {
        # 4xx/5xx responses with tracebacks.
        "django.request": {"handlers": ["console"], "level": "WARNING", "propagate": False},
        # One line per SQL query is far too noisy outside debugging.
        "django.db.backends": {"level": "WARNING"},
    },
}

# ---------------------------------------------------------------------------
# Error tracking (Sentry). Off unless SENTRY_DSN is set. Unhandled errors in
# web requests and Celery tasks are reported with their stack trace;
# personal data (cookies, auth headers, user emails) is not sent.
# ---------------------------------------------------------------------------
SENTRY_DSN = config("SENTRY_DSN", default="")
if SENTRY_DSN:
    import sentry_sdk

    sentry_sdk.init(
        dsn=SENTRY_DSN,
        environment=config("SENTRY_ENVIRONMENT", default="production"),
        traces_sample_rate=config("SENTRY_TRACES_SAMPLE_RATE", default=0.05, cast=float),
        send_default_pii=False,
    )
