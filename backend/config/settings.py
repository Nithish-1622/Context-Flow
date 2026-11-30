import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "dev-only-contextflow-key")
DEBUG = os.getenv("DJANGO_DEBUG", "true").lower() == "true"
ALLOWED_HOSTS = [host.strip() for host in os.getenv("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")]
INSTALLED_APPS = [
    "django.contrib.admin", "django.contrib.auth", "django.contrib.contenttypes",
    "django.contrib.sessions", "django.contrib.messages", "django.contrib.staticfiles",
    "corsheaders", "rest_framework", "contextflow",
    "django.contrib.postgres",
]
MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware", "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware", "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware", "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware", "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "config.urls"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [], "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request", "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
    ]},
}]
WSGI_APPLICATION = "config.wsgi.application"
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}}
if os.getenv("DATABASE_URL", "").startswith("postgres"):
    import urllib.parse
    url = urllib.parse.urlparse(os.environ["DATABASE_URL"])
    DATABASES["default"] = {"ENGINE": "django.db.backends.postgresql", "NAME": url.path.removeprefix("/"), "USER": url.username, "PASSWORD": url.password, "HOST": url.hostname, "PORT": url.port or 5432}
AUTH_PASSWORD_VALIDATORS = []
LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True
STATIC_URL = "static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
CORS_ALLOWED_ORIGINS = [origin.strip() for origin in os.getenv("CORS_ALLOWED_ORIGINS", "http://localhost:5173").split(",")]
CORS_ALLOW_CREDENTIALS = True
CSRF_TRUSTED_ORIGINS = [origin.strip() for origin in os.getenv("CSRF_TRUSTED_ORIGINS", "http://localhost:5173").split(",")]
REST_FRAMEWORK = {
    "DEFAULT_PERMISSION_CLASSES": ["contextflow.permissions.IsAuthenticatedOrDebugGuest"],
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {"anon": "60/min", "user": "300/min"},
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 30,
}
CONTEXTFLOW_CONTEXT_BUDGET = int(os.getenv("CONTEXTFLOW_CONTEXT_BUDGET", "32000"))
CONTEXTFLOW_RETRIEVAL_WEIGHTS = {
    "semantic": float(os.getenv("RETRIEVAL_WEIGHT_SEMANTIC", "0.45")),
    "keyword": float(os.getenv("RETRIEVAL_WEIGHT_KEYWORD", "0.25")),
    "entity": float(os.getenv("RETRIEVAL_WEIGHT_ENTITY", "0.12")),
    "relationship": float(os.getenv("RETRIEVAL_WEIGHT_RELATIONSHIP", "0.08")),
    "importance": float(os.getenv("RETRIEVAL_WEIGHT_IMPORTANCE", "0.04")),
    "confidence": float(os.getenv("RETRIEVAL_WEIGHT_CONFIDENCE", "0.03")),
    "recency": float(os.getenv("RETRIEVAL_WEIGHT_RECENCY", "0.03")),
}
CELERY_BROKER_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
CELERY_RESULT_BACKEND = CELERY_BROKER_URL
CELERY_TASK_ACKS_LATE = True
CELERY_TASK_REJECT_ON_WORKER_LOST = True
TESTING = "test" in os.sys.argv
