import os
import json
from pathlib import Path
from urllib.parse import urlsplit, unquote
from portal.browser_policy import origin as canvas_origin
from config.smtp import relay_hostname

BASE_DIR = Path(__file__).resolve().parent.parent
LOCAL_DIR = Path(os.getenv("BEARINGS_DATA_DIR", str(BASE_DIR / ".local")))
LOCAL_DIR.mkdir(exist_ok=True)
DEBUG = os.getenv("DJANGO_DEBUG", "0") == "1"
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if not DEBUG:
        raise RuntimeError("Set DJANGO_SECRET_KEY (and use DJANGO_DEBUG=1 only for local development)")
    SECRET_KEY = "development-only-unsafe-key-do-not-deploy"
ALLOWED_HOSTS = os.getenv("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "portal",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "portal.security_headers.BrowserPolicy",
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
        "APP_DIRS": True,
        "DIRS": [BASE_DIR / "portal" / "templates"],
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "portal.context.deployment",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ]
        },
    }
]
WSGI_APPLICATION = "config.wsgi.application"
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": LOCAL_DIR / "development.sqlite3"}}
if os.getenv("DATABASE_URL"):
    db = urlsplit(os.environ["DATABASE_URL"])
    if db.scheme not in {"postgres", "postgresql"}:
        raise ValueError("DATABASE_URL must use PostgreSQL")
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": unquote(db.path.lstrip("/")),
            "USER": unquote(db.username or ""),
            "PASSWORD": unquote(db.password or ""),
            "HOST": db.hostname,
            "PORT": db.port or 5432,
            "CONN_MAX_AGE": 60,
            "OPTIONS": {"sslmode": os.getenv("PGSSLMODE", "prefer")},
        }
    }
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
LANGUAGE_CODE = "en"
TIME_ZONE = "UTC"
DISPLAY_TIME_ZONE = os.getenv("BEARINGS_DISPLAY_TIME_ZONE", "Europe/Berlin")
USE_TZ = True
STATIC_URL = "static/"
STATIC_ROOT = Path(os.getenv("DJANGO_STATIC_ROOT", str(BASE_DIR / "staticfiles")))
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
LOGIN_URL = "/accounts/login/"
LOGIN_REDIRECT_URL = "/infrastructure/"
LOGOUT_REDIRECT_URL = "/accounts/login/"
# General/contact mail uses a local sink; service mail and reviewed outreach have explicit transport switches.
EMAIL_BACKEND = "django.core.mail.backends.filebased.EmailBackend"
EMAIL_FILE_PATH = LOCAL_DIR / "mail"
DEFAULT_FROM_EMAIL = os.getenv("DJANGO_DEFAULT_FROM_EMAIL", "bearings@example.invalid")
# Reviewed vulnerability outreach has a separate explicit transport switch.
NOTIFICATION_TRANSPORT = os.getenv("BEARINGS_NOTIFICATION_TRANSPORT", "file")
CIRCL_CAMPAIGN_MAX_REVIEWS = int(os.getenv("BEARINGS_CIRCL_CAMPAIGN_MAX_REVIEWS", "10000"))
CIRCL_CAMPAIGN_MAX_RECIPIENTS = int(os.getenv("BEARINGS_CIRCL_CAMPAIGN_MAX_RECIPIENTS", "2000"))
if not 1 <= CIRCL_CAMPAIGN_MAX_REVIEWS <= 50000 or not 1 <= CIRCL_CAMPAIGN_MAX_RECIPIENTS <= 10000:
    raise ValueError("Campaign limits must be 1–50000 reviews and 1–10000 recipients")
EMAIL_RELAY_HOST = os.getenv("SMTP_HOST", "")
EMAIL_HOST = relay_hostname(EMAIL_RELAY_HOST)
MAIL_SUBJECT_PREFIX = os.getenv("BEARINGS_MAIL_SUBJECT_PREFIX", "").strip()
if any(char in MAIL_SUBJECT_PREFIX for char in "\r\n\x00") or len(MAIL_SUBJECT_PREFIX) > 80:
    raise ValueError("Mail subject prefix must be one line of at most 80 characters")
EMAIL_PORT = int(os.getenv("SMTP_PORT", "587"))
EMAIL_HOST_USER = os.getenv("SMTP_USER", "")
EMAIL_HOST_PASSWORD = os.getenv("SMTP_PASSWORD", "")
EMAIL_USE_TLS = os.getenv("SMTP_STARTTLS", "1") == "1"
EMAIL_USE_SSL = os.getenv("SMTP_TLS", "0") == "1"
EMAIL_TLS_VERIFY = os.getenv("SMTP_TLS_VERIFY", "1") == "1"
EMAIL_TLS_UNVERIFIED_HOST = relay_hostname(os.getenv("SMTP_TLS_UNVERIFIED_HOST", ""))
if os.getenv("SMTP_TLS_VERIFY", "1") not in {"0", "1"}:
    raise ValueError("SMTP_TLS_VERIFY must be 0 or 1")
if not EMAIL_TLS_VERIFY and (
    not EMAIL_TLS_UNVERIFIED_HOST
    or EMAIL_HOST.lower().rstrip(".") != EMAIL_TLS_UNVERIFIED_HOST.lower().rstrip(".")
    or EMAIL_USE_TLS == EMAIL_USE_SSL
):
    raise ValueError(
        "Unverified SMTP requires an explicitly matching relay hostname and exactly one TLS mode"
    )
EMAIL_TIMEOUT = 10
CONTACT_REVIEW_DAYS = int(os.getenv("CONTACT_REVIEW_DAYS", "183"))
VULNERABILITY_LOOKUP_URL = os.getenv("VULNERABILITY_LOOKUP_URL", "https://vulnerability.circl.lu")
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"

# Browser workspaces never proxy credentials or relax an external application's policy.
CANVAS_ORIGIN = os.getenv("BEARINGS_CANVAS_ORIGIN", "").rstrip("/")
CANVAS_FRAME_ORIGINS = json.loads(os.getenv("BEARINGS_CANVAS_FRAME_ORIGINS", "[]"))
if CANVAS_ORIGIN:
    CANVAS_ORIGIN = canvas_origin(CANVAS_ORIGIN)
if not isinstance(CANVAS_FRAME_ORIGINS, list) or len(CANVAS_FRAME_ORIGINS) > 50:
    raise ValueError("Configure at most 50 explicit canvas frame origins")
CANVAS_FRAME_ORIGINS = [canvas_origin(value) for value in CANVAS_FRAME_ORIGINS]
if os.getenv("DJANGO_TRUST_PROXY_SSL") == "1":
    # Enable only behind an edge which overwrites this header and blocks direct upstream access.
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# Opt-in for environments whose approved HTTPS proxy resolves external DNS.
CONNECTOR_PROXY_DNS = os.getenv("CONNECTOR_PROXY_DNS", "0") == "1"
CONNECTOR_ALLOWED_HOSTS = [
    h.strip().lower()
    for h in os.getenv(
        "CONNECTOR_ALLOWED_HOSTS",
        "vulnerability.circl.lu,objects.monarc.lu,security-metadata.canonical.com,ubuntu.com,www.debian.org,security.access.redhat.com,api.github.com,formulae.brew.sh,itunes.apple.com",
    ).split(",")
    if h.strip()
]

MOSP_URL = os.getenv("MOSP_URL", "https://objects.monarc.lu")
MOSP_PUBLISHER = os.getenv("MOSP_PUBLISHER", "MONARC")
MOSP_PROXY_DNS = os.getenv("MOSP_PROXY_DNS", "1" if CONNECTOR_PROXY_DNS else "0") == "1"
VULNERABILITY_LOOKUP_PROXY_DNS = (
    os.getenv("VULNERABILITY_LOOKUP_PROXY_DNS", "1" if CONNECTOR_PROXY_DNS else "0") == "1"
)

# OIDC is optional. Accounts/roles are explicitly managed locally; IdP claims cannot grant access.
SSO_ENABLED = os.getenv("BEARINGS_SSO_ENABLED", "0") == "1"
SSO_ISSUER = os.getenv("OIDC_ISSUER", "").rstrip("/")
SSO_SESSION_SECONDS = int(os.getenv("OIDC_SESSION_SECONDS", "1800"))
INSTALLED_APPS += ["social_django"]
AUTHENTICATION_BACKENDS = ["django.contrib.auth.backends.ModelBackend"]
MIDDLEWARE.insert(
    MIDDLEWARE.index("django.contrib.auth.middleware.AuthenticationMiddleware") + 1, "portal.sso.SessionGuard"
)
SOCIAL_AUTH_OLD_ID_KEYS = {"oidc": None}  # Preserve explicit issuer+subject digest bindings during upgrades.
SOCIAL_AUTH_PIPELINE = (
    "social_core.pipeline.social_auth.social_details",
    "social_core.pipeline.social_auth.social_uid",
    "social_core.pipeline.social_auth.social_user",
    "portal.sso_onboarding.link_verified_identity",
    "config.oidc.require_approved_user",
)
SOCIAL_AUTH_OIDC_CONSTITUENT_ONBOARDING = True
SOCIAL_AUTH_MAX_SESSION_LENGTH = SSO_SESSION_SECONDS
SOCIAL_AUTH_SESSION_EXPIRATION = True
SOCIAL_AUTH_LOGIN_REDIRECT_URL = "/infrastructure/"
SOCIAL_AUTH_LOGIN_ERROR_URL = "/accounts/login/"
SOCIAL_AUTH_REDIRECT_IS_HTTPS = not DEBUG
SOCIAL_AUTH_RAISE_EXCEPTIONS = True  # Sanitized by SessionGuard, including in DEBUG mode.
SOCIAL_AUTH_OIDC_USE_PKCE = True
SOCIAL_AUTH_OIDC_PKCE_CODE_CHALLENGE_METHOD = "S256"
SOCIAL_AUTH_OIDC_JWT_ALGORITHMS = ["RS256"]
SOCIAL_AUTH_OIDC_JWT_DECODE_OPTIONS = {"require": ["iss", "sub", "aud", "exp", "iat"]}
SOCIAL_AUTH_OIDC_TOKEN_ENDPOINT_AUTH_METHOD = "client_secret_basic"
SOCIAL_AUTH_OIDC_ID_TOKEN_ISSUER = SSO_ISSUER
SOCIAL_AUTH_OIDC_KEY = os.getenv("OIDC_CLIENT_ID", "bearings")
SOCIAL_AUTH_OIDC_LAB_CALLBACK = (
    os.getenv("OIDC_LAB_CALLBACK", "")
    if DEBUG and os.getenv("BEARINGS_DEV_STACK") == "1" and os.getenv("BEARINGS_SSO_LAB") == "1"
    else ""
)
SOCIAL_AUTH_OIDC_SECRET = os.getenv("OIDC_CLIENT_SECRET", "")
SOCIAL_AUTH_OIDC_VERIFY_SSL = os.getenv("OIDC_CA_BUNDLE") or True
SOCIAL_AUTH_OIDC_AUTHORIZATION_URL = os.getenv("OIDC_AUTHORIZATION_URL", "")
SOCIAL_AUTH_OIDC_ACCESS_TOKEN_URL = os.getenv("OIDC_TOKEN_URL", "")
SOCIAL_AUTH_OIDC_USERINFO_URL = os.getenv("OIDC_USERINFO_URL", "")
SOCIAL_AUTH_OIDC_JWKS_URI = os.getenv("OIDC_JWKS_URL", "")
if SSO_ENABLED:
    from django.core.exceptions import ImproperlyConfigured
    from portal.connectors.http import ConnectorError, validate_base

    try:
        for endpoint in [
            SSO_ISSUER,
            SOCIAL_AUTH_OIDC_AUTHORIZATION_URL,
            SOCIAL_AUTH_OIDC_ACCESS_TOKEN_URL,
            SOCIAL_AUTH_OIDC_USERINFO_URL,
            SOCIAL_AUTH_OIDC_JWKS_URI,
        ]:
            validate_base(endpoint)
    except ConnectorError:
        raise ImproperlyConfigured(
            "SSO requires explicit credential-free HTTPS issuer and endpoints"
        ) from None
    if not SOCIAL_AUTH_OIDC_SECRET or not 60 <= SSO_SESSION_SECONDS <= 86400:
        raise ImproperlyConfigured("Configure an OIDC client secret and session lifetime of 60–86400 seconds")
    AUTHENTICATION_BACKENDS += ["config.oidc.ApprovedOpenIdConnect"]

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"oidc_redaction": {"()": "config.oidc.RedactAuthQueries"}},
    "handlers": {"django.server": {"class": "logging.StreamHandler", "filters": ["oidc_redaction"]}},
    "loggers": {"django.server": {"handlers": ["django.server"], "level": "INFO", "propagate": False}},
}

# Service messages (registration/data review) are separate from approved vulnerability outreach.
PUBLIC_REGISTRATION_ENABLED = os.getenv("BEARINGS_PUBLIC_REGISTRATION", "1") == "1"
PUBLIC_REGISTRATION_LIMIT = int(os.getenv("BEARINGS_REGISTRATION_HOURLY_LIMIT", "30"))
SERVICE_MAIL_TRANSPORT = os.getenv("BEARINGS_SERVICE_MAIL_TRANSPORT", "file")
PUBLIC_BASE_URL = os.getenv("BEARINGS_PUBLIC_URL", "").rstrip("/")
if SERVICE_MAIL_TRANSPORT not in {"file", "smtp"} or not 1 <= PUBLIC_REGISTRATION_LIMIT <= 1000:
    raise ValueError("Configure a supported service-mail transport and a registration limit of 1–1000")
if SERVICE_MAIL_TRANSPORT == "smtp" and (not EMAIL_HOST or not (EMAIL_USE_TLS or EMAIL_USE_SSL)):
    raise ValueError("Service SMTP requires an operator-configured host and TLS")

# Public artifacts must be reviewed/operator-built. Production has no implicit filesystem source.
LINUX_CLIENT_DOWNLOAD_DIR = os.getenv(
    "BEARINGS_LINUX_CLIENT_DIR", str(BASE_DIR / ".local/linux-client") if DEBUG else ""
)
WINDOWS_CLIENT_DOWNLOAD_DIR = os.getenv("BEARINGS_WINDOWS_CLIENT_DIR", "")
MACOS_CLIENT_DOWNLOAD_DIR = os.getenv("BEARINGS_MACOS_CLIENT_DIR", "")

DISTRO_CVE_ENABLED = os.getenv("BEARINGS_DISTRO_CVE_ENABLED", "1") == "1"

# Empty disables external raster tiles; vector geometry remains local.
MAP_TILE_URL = os.environ.get("BEARINGS_MAP_TILE_URL", "https://geo.circl.lu/hot/{z}/{x}/{y}.png")

UBUNTU_STATUS_FETCH_ENABLED = os.getenv("BEARINGS_UBUNTU_STATUS_FETCH_ENABLED", "1") == "1"
