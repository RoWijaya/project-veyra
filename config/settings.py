import os
from ipaddress import ip_network
from pathlib import Path
from ssl import PROTOCOL_TLS_CLIENT, SSLContext, SSLError
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, unquote, urlparse

import django

from config.security_settings import env_bool_value, validate_database_security, validate_redis_url

BASE_DIR = Path(__file__).resolve().parent.parent
try:
    from dotenv import load_dotenv

    load_dotenv(BASE_DIR / ".env")
except ImportError:
    pass


def env_bool(name, default=False):
    return env_bool_value(os.environ.get(name), default)


SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-only-insecure-key-change-before-deploy")
SECRET_KEY_FALLBACKS = [key.strip() for key in os.getenv("DJANGO_SECRET_KEY_FALLBACKS", "").split(",") if key.strip()]
DEBUG = env_bool("DJANGO_DEBUG", False)
if not DEBUG and (
    SECRET_KEY == "dev-only-insecure-key-change-before-deploy" or len(SECRET_KEY) < 40
):
    raise RuntimeError("Set a strong DJANGO_SECRET_KEY before running with DJANGO_DEBUG=false.")
ALLOWED_HOSTS = [
    host.strip() for host in os.getenv("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
    if host.strip()
]
CSRF_TRUSTED_ORIGINS = [
    origin.strip() for origin in os.getenv("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",")
    if origin.strip()
]

# Uvicorn authenticates the direct proxy peer before setting the ASGI scheme.
TRUSTED_PROXY_IPS = os.getenv("VEYRA_TRUSTED_PROXY_IPS", "127.0.0.1,::1")
try:
    TRUSTED_PROXY_NETWORKS = [
        ip_network(value.strip(), strict=False)
        for value in TRUSTED_PROXY_IPS.split(",") if value.strip()
    ]
except ValueError:
    raise RuntimeError("List only approved proxy IP addresses in VEYRA_TRUSTED_PROXY_IPS.") from None
if not TRUSTED_PROXY_NETWORKS or any(proxy.prefixlen == 0 for proxy in TRUSTED_PROXY_NETWORKS):
    raise RuntimeError("Do not trust forwarded headers from all addresses.")
if not DEBUG:
    if not ALLOWED_HOSTS or any(host.startswith(".") or "*" in host for host in ALLOWED_HOSTS):
        raise RuntimeError("Set exact DJANGO_ALLOWED_HOSTS outside development.")
    if any(not origin.startswith("https://") or "*" in origin or not urlparse(origin).hostname
           or urlparse(origin).path or urlparse(origin).username or urlparse(origin).query
           or urlparse(origin).fragment for origin in CSRF_TRUSTED_ORIGINS):
        raise RuntimeError("Use exact HTTPS DJANGO_CSRF_TRUSTED_ORIGINS outside development.")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "core.apps.CoreConfig",
]
try:
    import channels  # noqa: F401

    INSTALLED_APPS.append("channels")
except ImportError:
    pass

MIDDLEWARE = [
    "core.observability.RequestContextMiddleware",
    "core.middleware.HostValidationMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "core.middleware.SecurityHeadersMiddleware",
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
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "core.context_processors.identity_options",
            ]
        },
    }
]
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
validate_redis_url(REDIS_URL, vercel=os.getenv("VERCEL") == "1")
REGISTRATION_DB_DIAGNOSTICS = (
    os.getenv("VERCEL_ENV") == "preview" and env_bool("REGISTRATION_DB_DIAGNOSTICS", False)
)
QSTASH_MAIL_PREVIEW_ENABLED = (
    os.getenv("VERCEL_ENV") == "preview"
    and os.getenv("VERCEL_GIT_COMMIT_REF") == "update"
)
QSTASH_MAIL_ENABLED = QSTASH_MAIL_PREVIEW_ENABLED and env_bool("QSTASH_MAIL_ENABLED", False)
VERCEL_AUTOMATION_BYPASS_SECRET = (
    os.getenv("VERCEL_AUTOMATION_BYPASS_SECRET", "").strip()
    if QSTASH_MAIL_PREVIEW_ENABLED else ""
)
QSTASH_TOKEN = os.getenv("QSTASH_TOKEN", "")
QSTASH_CURRENT_SIGNING_KEY = os.getenv("QSTASH_CURRENT_SIGNING_KEY", "")
QSTASH_NEXT_SIGNING_KEY = os.getenv("QSTASH_NEXT_SIGNING_KEY", "")
QSTASH_ENDPOINT_URL = os.getenv("QSTASH_ENDPOINT_URL", "")
QSTASH_URL = os.getenv("QSTASH_URL", "https://qstash.upstash.io").rstrip("/")
if QSTASH_MAIL_ENABLED:
    qstash_endpoint = urlparse(QSTASH_ENDPOINT_URL)
    qstash_api = urlparse(QSTASH_URL)
    if (
        not QSTASH_TOKEN
        or not QSTASH_CURRENT_SIGNING_KEY
        or not QSTASH_NEXT_SIGNING_KEY
        or qstash_endpoint.scheme != "https"
        or not qstash_endpoint.hostname
        or qstash_endpoint.hostname not in ALLOWED_HOSTS
        or qstash_endpoint.path != "/internal/qstash/account-mail/"
        or qstash_endpoint.username
        or qstash_endpoint.password
        or qstash_endpoint.query
        or qstash_endpoint.fragment
        or qstash_api.scheme != "https"
        or not qstash_api.hostname
        or not qstash_api.hostname.endswith(".upstash.io")
        or qstash_api.username
        or qstash_api.password
        or qstash_api.query
        or qstash_api.fragment
    ):
        raise RuntimeError("Set valid Preview-only QStash credentials and exact HTTPS URLs.")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"safe_json": {"()": "core.observability.SafeJSONFormatter"}},
    "handlers": {"safe_console": {
        "class": "logging.StreamHandler", "formatter": "safe_json",
    }},
    "root": {"handlers": ["safe_console"], "level": "INFO"},
    "loggers": {
        "django": {"handlers": ["safe_console"], "level": "WARNING", "propagate": False},
    },
}

if env_bool("DJANGO_SQLITE_TEST", False):
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
else:
    db_url = os.getenv("DATABASE_URL", "postgresql://veyra:veyra@localhost:5432/veyra")
    parsed = urlparse(db_url)
    if parsed.scheme not in {"postgres", "postgresql"}:
        raise RuntimeError(
            "DATABASE_URL must use PostgreSQL. Set DJANGO_SQLITE_TEST=1 only for tests."
        )
    db_options = {"connect_timeout": 5}
    for option, values in parse_qs(parsed.query).items():
        if option in {"sslmode", "sslrootcert", "connect_timeout"}:
            db_options[option] = values[-1]
    if os.getenv("VERCEL") == "1":
        supabase_ca_pem = os.getenv("SUPABASE_CA_CERT", "").strip()
        if db_options.get("sslrootcert") == "/etc/secrets/supabase-ca.crt" and not supabase_ca_pem:
            raise RuntimeError("Set SUPABASE_CA_CERT to the Supabase root certificate PEM on Vercel.")
        if supabase_ca_pem:
            try:
                SSLContext(PROTOCOL_TLS_CLIENT).load_verify_locations(cadata=supabase_ca_pem)
            except (SSLError, ValueError):
                raise RuntimeError("SUPABASE_CA_CERT must contain a valid PEM certificate.") from None

            # A local sslrootcert path may not exist in the serverless runtime.
            # Materialize the configured CA there and preserve full verification.
            _supabase_ca_dir = TemporaryDirectory(prefix="veyra-supabase-")
            supabase_ca_path = Path(_supabase_ca_dir.name) / "supabase-ca.crt"
            supabase_ca_path.write_text(supabase_ca_pem + "\n", encoding="ascii")
            db_options.update(sslrootcert=str(supabase_ca_path), sslmode="verify-full")
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": unquote(parsed.path.lstrip("/")),
            "USER": unquote(parsed.username or ""),
            "PASSWORD": unquote(parsed.password or ""),
            "HOST": parsed.hostname or "localhost",
            "PORT": parsed.port or 5432,
            "CONN_MAX_AGE": 0,
            "OPTIONS": db_options,
        }
    }
    validate_database_security(
        DATABASES["default"]["HOST"], db_options, vercel=os.getenv("VERCEL") == "1"
    )

AUTH_USER_MODEL = "core.User"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
AUTHENTICATION_BACKENDS = ["django.contrib.auth.backends.ModelBackend"]
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET", "")
GOOGLE_REDIRECT_URI = os.getenv("GOOGLE_REDIRECT_URI", "")
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "workspace_home"
LOGOUT_REDIRECT_URL = "home"
LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Jakarta"
USE_I18N = True
USE_TZ = True
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
PAYMENT_CREDENTIALS_ENCRYPTION_KEY = os.getenv("PAYMENT_CREDENTIALS_ENCRYPTION_KEY", "")
PAYMENT_CREDENTIALS_ENCRYPTION_FALLBACK_KEYS = [key.strip() for key in os.getenv("PAYMENT_CREDENTIALS_ENCRYPTION_FALLBACK_KEYS", "").split(",") if key.strip()]
DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL", "Veyra <accounts@veyra.app>")
MAIL_HOST = os.getenv("EMAIL_HOST", "localhost")
MAIL_PORT = int(os.getenv("EMAIL_PORT", "1025"))
MAIL_USERNAME = os.getenv("EMAIL_HOST_USER", "")
MAIL_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "")
MAIL_USE_TLS = env_bool("EMAIL_USE_TLS")
MAIL_USE_SSL = env_bool("EMAIL_USE_SSL")
if MAIL_USE_TLS and MAIL_USE_SSL:
    raise RuntimeError("Use either EMAIL_USE_TLS or EMAIL_USE_SSL, not both.")
RESEND_API_KEY = os.getenv("RESEND_API_KEY", "")
if RESEND_API_KEY:
    MAIL_BACKEND = "core.email_backend.ResendEmailBackend"
    MAIL_OPTIONS = {}
elif DEBUG:
    MAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
    MAIL_OPTIONS = {}
else:
    MAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    MAIL_OPTIONS = {
        "host": MAIL_HOST, "port": MAIL_PORT, "username": MAIL_USERNAME, "password": MAIL_PASSWORD,
        "use_tls": MAIL_USE_TLS, "use_ssl": MAIL_USE_SSL, "timeout": 10,
    }
if django.VERSION >= (6, 1):
    MAILERS = {
        "default": {
            "BACKEND": MAIL_BACKEND,
            "OPTIONS": MAIL_OPTIONS,
        }
    }
else:
    EMAIL_BACKEND = MAIL_BACKEND
    EMAIL_HOST = MAIL_HOST
    EMAIL_PORT = MAIL_PORT
    EMAIL_HOST_USER = MAIL_USERNAME
    EMAIL_HOST_PASSWORD = MAIL_PASSWORD
    EMAIL_USE_TLS = MAIL_USE_TLS
    EMAIL_USE_SSL = MAIL_USE_SSL
    EMAIL_TIMEOUT = 10
if not DEBUG:
    MIDDLEWARE.insert(1, "whitenoise.middleware.WhiteNoiseMiddleware")
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_AGE = 60 * 60 * 12
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
CSRF_COOKIE_SAMESITE = "Lax"
if not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_SSL_REDIRECT = True
    SECURE_HSTS_SECONDS = int(os.getenv("DJANGO_HSTS_SECONDS", "3600"))
    if SECURE_HSTS_SECONDS <= 0:
        raise RuntimeError("Set a positive DJANGO_HSTS_SECONDS outside development.")
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_REFERRER_POLICY = "same-origin"
    STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
    }

if "channels" in INSTALLED_APPS:
    if env_bool("DJANGO_SQLITE_TEST", False):
        CHANNEL_LAYERS = {"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}
    else:
        CHANNEL_LAYERS = {
            "default": {
                "BACKEND": "channels_redis.core.RedisChannelLayer",
                "CONFIG": {"hosts": [{"address": REDIS_URL, "socket_connect_timeout": 5}]},
            }
        }

if not DEBUG:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": os.getenv("REDIS_URL", "redis://localhost:6379/1"),
            "KEY_PREFIX": "veyra",
        }
    }

# Platform subscription billing uses a dedicated Midtrans merchant, separate from tenant payments.
# Legacy notifications are allowed only for explicitly listed tenant connections.
MIDTRANS_LEGACY_SIGNING_CONNECTIONS = frozenset(
    value.strip() for value in os.getenv("MIDTRANS_LEGACY_SIGNING_CONNECTIONS", "").split(",") if value.strip()
)
VEYRA_BILLING_MIDTRANS_ALLOW_LEGACY_SIGNATURE = env_bool("VEYRA_BILLING_MIDTRANS_ALLOW_LEGACY_SIGNATURE")
VEYRA_BILLING_MIDTRANS_PREVIOUS_SIGNATURE_SECRET_KEY = os.environ.get("VEYRA_BILLING_MIDTRANS_PREVIOUS_SIGNATURE_SECRET_KEY", "")
VEYRA_BILLING_MIDTRANS_ROTATED_AT = os.environ.get("VEYRA_BILLING_MIDTRANS_ROTATED_AT", "")
VEYRA_BILLING_MIDTRANS_PREVIOUS_SIGNATURE_UNTIL = os.environ.get("VEYRA_BILLING_MIDTRANS_PREVIOUS_SIGNATURE_UNTIL", "")
VEYRA_BILLING_MIDTRANS_APPROVAL_REFERENCE = os.environ.get("VEYRA_BILLING_MIDTRANS_APPROVAL_REFERENCE", "").strip()
VEYRA_BILLING_MIDTRANS_APPROVED_AT = os.environ.get("VEYRA_BILLING_MIDTRANS_APPROVED_AT", "")
VEYRA_BILLING_MIDTRANS_SERVER_KEY = os.environ.get("VEYRA_BILLING_MIDTRANS_SERVER_KEY", "")
VEYRA_BILLING_MIDTRANS_SIGNATURE_SECRET_KEY = os.environ.get("VEYRA_BILLING_MIDTRANS_SIGNATURE_SECRET_KEY", "")
VEYRA_BILLING_MIDTRANS_ENV = os.environ.get("VEYRA_BILLING_MIDTRANS_ENV", "sandbox")
VEYRA_BILLING_PUBLIC_ORIGIN = os.environ.get("VEYRA_BILLING_PUBLIC_ORIGIN", "").rstrip("/")

# Private durable copy of normalized uploads. Application routes enforce all media access.
SUPABASE_MEDIA_URL = os.getenv("SUPABASE_MEDIA_URL", "").rstrip("/")
SUPABASE_MEDIA_BUCKET = os.getenv("SUPABASE_MEDIA_BUCKET", "")
SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")
media_settings = (SUPABASE_MEDIA_URL, SUPABASE_MEDIA_BUCKET, SUPABASE_SERVICE_ROLE_KEY)
if any(media_settings):
    if not all(media_settings) or urlparse(SUPABASE_MEDIA_URL).scheme != "https":
        raise RuntimeError("Configure an HTTPS Supabase media URL, private bucket and service-role key together.")
