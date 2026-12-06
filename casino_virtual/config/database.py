import os
from urllib.parse import parse_qs, unquote, urlsplit

from django.core.exceptions import ImproperlyConfigured


def _url_database_config(url, environ):
    parsed = urlsplit(url)
    if parsed.scheme not in {"postgres", "postgresql"}:
        raise ImproperlyConfigured("DATABASE_URL debe usar el esquema postgres:// o postgresql://.")
    try:
        port = parsed.port or 5432
    except ValueError as exc:
        raise ImproperlyConfigured("DATABASE_URL contiene un puerto inválido.") from exc

    name = unquote(parsed.path.lstrip("/"))
    if not parsed.hostname or not name:
        raise ImproperlyConfigured("DATABASE_URL debe incluir host y nombre de base de datos.")

    query = parse_qs(parsed.query)
    sslmode = query.get("sslmode", [None])[0]
    options = {}
    if sslmode:
        options["sslmode"] = sslmode
    elif environ.get("VERCEL") == "1":
        options["sslmode"] = "require"

    return {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": name,
        "USER": unquote(parsed.username or ""),
        "PASSWORD": unquote(parsed.password or ""),
        "HOST": parsed.hostname,
        "PORT": port,
        "OPTIONS": options,
        "CONN_MAX_AGE": int(environ.get("DB_CONN_MAX_AGE", "0" if environ.get("VERCEL") == "1" else "60")),
        "CONN_HEALTH_CHECKS": True,
    }


def database_config(environ=None):
    """Build Django's PostgreSQL settings from a URL or individual variables."""
    environ = os.environ if environ is None else environ
    database_url = (
        environ.get("DATABASE_URL")
        or environ.get("POSTGRES_URL")
        or environ.get("POSTGRES_URL_NON_POOLING")
    )
    if database_url:
        return _url_database_config(database_url, environ)

    options = {}
    sslmode = environ.get("DB_SSLMODE")
    if sslmode:
        options["sslmode"] = sslmode
    elif environ.get("VERCEL") == "1":
        options["sslmode"] = "require"

    return {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": environ.get("POSTGRES_DB", "casino"),
        "USER": environ.get("POSTGRES_USER", "casino_app"),
        "PASSWORD": environ.get("POSTGRES_PASSWORD", ""),
        "HOST": environ.get("DB_HOST", "localhost"),
        "PORT": int(environ.get("DB_PORT", "5432")),
        "OPTIONS": options,
        "CONN_MAX_AGE": int(environ.get("DB_CONN_MAX_AGE", "0" if environ.get("VERCEL") == "1" else "60")),
        "CONN_HEALTH_CHECKS": True,
    }

