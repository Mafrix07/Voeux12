"""Réglages de Vœux12. Tout ce qui change d'un serveur à l'autre vient de
l'environnement : voir .env.example."""
import os
from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured
from django.utils.csp import CSP

BASE_DIR = Path(__file__).resolve().parent.parent


def load_env_file(path):
    """Charge un fichier .env simple (CLÉ=valeur) sans écraser l'environnement."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


def env_bool(name, default=False):
    # Une variable présente mais vide vaut « pas de réglage ».
    return (os.environ.get(name, "").strip() or str(default)).lower() in ("1", "true", "yes", "on")


def env_list(name, default=""):
    return [v.strip() for v in os.environ.get(name, default).split(",") if v.strip()]


load_env_file(BASE_DIR / ".env")

# Vercel fournit ces variables lui-même : adresse, proxy et stockage en découlent.
ON_VERCEL = bool(os.environ.get("VERCEL"))
VERCEL_HOST = os.environ.get("VERCEL_PROJECT_PRODUCTION_URL", "")

# --- Général ---------------------------------------------------------------
DEBUG = env_bool("DEBUG")
SECRET_KEY = os.environ.get("SECRET_KEY", "")
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured("SECRET_KEY est obligatoire quand DEBUG est désactivé.")
    SECRET_KEY = "dev-only-insecure-key"

# Adresse publique, sans / final : liens des e-mails et aperçus de partage.
SITE_URL = (
    os.environ.get("APP_BASE_URL")
    or os.environ.get("SITE_URL")  # ancien nom, toujours accepté
    or (f"https://{VERCEL_HOST}" if VERCEL_HOST else "http://localhost:8000")
).rstrip("/")
ALLOWED_HOSTS = env_list("ALLOWED_HOSTS", "localhost,127.0.0.1")
if ON_VERCEL:
    ALLOWED_HOSTS += [".vercel.app", *([VERCEL_HOST] if VERCEL_HOST else [])]
CSRF_TRUSTED_ORIGINS = [SITE_URL]  # utile pour /admin/

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "whitenoise.runserver_nostatic",
    "django.contrib.staticfiles",
    "rest_framework",
    "capsules",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.csp.ContentSecurityPolicyMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
AUTH_USER_MODEL = "capsules.User"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ]
        },
    }
]

# --- Base de données ---------------------------------------------------------
DATABASES = {
    "default": dj_database_url.config(
        default="postgres://voeux12:voeux12@localhost:5432/voeux12",
        conn_max_age=0 if ON_VERCEL else 60,
        conn_health_checks=True,
    )
}
if ON_VERCEL:  # base derrière un pool de connexions (PgBouncer)
    DATABASES["default"]["DISABLE_SERVER_SIDE_CURSORS"] = True
# Cache partagé entre les processus : il porte les compteurs anti-spam.
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.db.DatabaseCache",
        "LOCATION": "cache_table",
    }
}
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
     "OPTIONS": {"min_length": 12}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
]

# --- Langue et heure -----------------------------------------------------------
LANGUAGE_CODE = "fr"
TIME_ZONE = os.environ.get("TIME_ZONE", "Europe/Paris")
USE_I18N = True
USE_TZ = True

# --- Fichiers ------------------------------------------------------------------
FRONTEND_DIR = BASE_DIR / "frontend"
STATIC_URL = "/static/"
STATICFILES_DIRS = [FRONTEND_DIR / "public"]  # css, js, icônes, polices, manifest.json
STATIC_ROOT = BASE_DIR / "staticfiles"
WHITENOISE_MAX_AGE = 0 if DEBUG else 300

# Aucun MEDIA_URL : photos et voix ne sortent que par une vue qui vérifie la date.
MEDIA_ROOT = Path(os.environ.get("MEDIA_ROOT", BASE_DIR / "private_media"))

# « disk » ou « database ». Vercel n’a pas de disque permanent.
MEDIA_STORAGE = os.environ.get("MEDIA_STORAGE") or ("database" if ON_VERCEL else "disk")
if MEDIA_STORAGE not in ("disk", "database"):
    raise ImproperlyConfigured("MEDIA_STORAGE vaut « disk » ou « database ».")
STORAGES = {
    "default": {"BACKEND": "capsules.storage.DatabaseStorage" if MEDIA_STORAGE == "database"
                else "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}

# Le total doit rester sous 4,5 Mo, la limite de Vercel par requête.
MAX_PHOTO_BYTES = 2 * 1024 * 1024
MAX_AUDIO_BYTES = 2 * 1024 * 1024
MAX_AUDIO_SECONDS = 60
MAX_REQUEST_BYTES = MAX_PHOTO_BYTES + MAX_AUDIO_BYTES + 256 * 1024
MAX_MEMBERS_PER_CAPSULE = 150
MAX_RECIPIENTS_PER_CAPSULE = 5  # peu, pour ne pas devenir un outil de spam
DATA_UPLOAD_MAX_MEMORY_SIZE = 256 * 1024

# --- API -------------------------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [],  # pas de session : le jeton du lien suffit
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.AllowAny"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": [
        "rest_framework.parsers.JSONParser",
        "rest_framework.parsers.MultiPartParser",
    ],
    "DEFAULT_THROTTLE_CLASSES": ["rest_framework.throttling.ScopedRateThrottle"],
    "DEFAULT_THROTTLE_RATES": {
        "create": os.environ.get("THROTTLE_CREATE", "20/hour"),
        "gift": os.environ.get("THROTTLE_GIFT", "10/hour"),
        "contribute": os.environ.get("THROTTLE_CONTRIBUTE", "60/hour"),
        "read": os.environ.get("THROTTLE_READ", "300/min"),
    },
    # Nombre de proxys devant l'app, pour lire la vraie IP sans être dupé.
    "NUM_PROXIES": int(os.environ.get("NUM_PROXIES") or ("1" if ON_VERCEL else "0")),
}

# Protège /api/cron/. Sans lui, ces routes sont fermées.
CRON_SECRET = os.environ.get("CRON_SECRET", "")
# Facultatif : prévenir à la minute exacte de l'ouverture (voir capsules/schedule.py).
QSTASH_TOKEN = os.environ.get("QSTASH_TOKEN", "").strip()
QSTASH_URL = (os.environ.get("QSTASH_URL", "").strip() or "https://qstash.upstash.io").rstrip("/")

# --- E-mail ------------------------------------------------------------------------
def smtp_env(name, legacy, default=""):
    """SMTP_* ; les anciens noms EMAIL_* restent acceptés."""
    return os.environ.get(name) or os.environ.get(legacy) or default


RESEND_API_KEY = os.environ.get("RESEND_API_KEY", "").strip()
EMAIL_HOST = smtp_env("SMTP_HOST", "EMAIL_HOST")
EMAIL_PORT = int(smtp_env("SMTP_PORT", "EMAIL_PORT", "587"))
EMAIL_HOST_USER = smtp_env("SMTP_USER", "EMAIL_HOST_USER")
EMAIL_HOST_PASSWORD = smtp_env("SMTP_PASSWORD", "EMAIL_HOST_PASSWORD")
# Le port 465 est chiffré dès la connexion, les autres après STARTTLS.
EMAIL_USE_SSL = env_bool("EMAIL_USE_SSL", EMAIL_PORT == 465)
EMAIL_USE_TLS = not EMAIL_USE_SSL and env_bool("EMAIL_USE_TLS", True)
EMAIL_TIMEOUT = 10

# « resend », « smtp », « console » ou le chemin Python d'un moteur Django.
# Sans réglage : celui dont les identifiants sont présents, sinon la console.
EMAIL_ENGINE = os.environ.get("EMAIL_BACKEND", "").strip() or (
    "resend" if RESEND_API_KEY else "smtp" if EMAIL_HOST else "console")
EMAIL_BACKEND = {
    "resend": "capsules.resend.ResendBackend",
    "smtp": "django.core.mail.backends.smtp.EmailBackend",
    "console": "django.core.mail.backends.console.EmailBackend",
}.get(EMAIL_ENGINE.lower(), EMAIL_ENGINE)
DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL") or (
    f"Vœux12 <{EMAIL_HOST_USER}>" if "@" in EMAIL_HOST_USER else "")
# Une erreur ici se voit au déploiement ; plus tard, elle se verrait dans un an.
if "." not in EMAIL_BACKEND:
    raise ImproperlyConfigured("EMAIL_BACKEND vaut « resend », « smtp » ou « console ».")
if EMAIL_BACKEND.endswith("ResendBackend") and not RESEND_API_KEY:
    raise ImproperlyConfigured("EMAIL_BACKEND=resend demande RESEND_API_KEY.")
if EMAIL_BACKEND.endswith("smtp.EmailBackend") and not EMAIL_HOST:
    raise ImproperlyConfigured("EMAIL_BACKEND=smtp demande SMTP_HOST.")
if not DEFAULT_FROM_EMAIL:
    if not EMAIL_BACKEND.endswith("console.EmailBackend"):
        raise ImproperlyConfigured(
            "DEFAULT_FROM_EMAIL est obligatoire, par exemple : Vœux12 <bonjour@votre-domaine.fr>")
    DEFAULT_FROM_EMAIL = "Vœux12 <bonjour@localhost>"

# --- Sécurité ------------------------------------------------------------------------
SECURE_CSP = {
    "default-src": [CSP.SELF],
    "img-src": [CSP.SELF, "blob:", "data:"],
    "media-src": [CSP.SELF, "blob:"],
    "object-src": [CSP.NONE],
    "base-uri": [CSP.SELF],
    "form-action": [CSP.SELF],
    "frame-ancestors": [CSP.NONE],
}
SECURE_REFERRER_POLICY = "same-origin"  # le jeton est dans l'URL : il ne doit pas fuiter
X_FRAME_OPTIONS = "DENY"
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = env_bool("SECURE_SSL_REDIRECT", True)
    SECURE_REDIRECT_EXEMPT = [r"^api/health/$", r"^api/cron/"]
    SECURE_HSTS_SECONDS = int(os.environ.get("SECURE_HSTS_SECONDS", "2592000"))
    SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = True

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
}
