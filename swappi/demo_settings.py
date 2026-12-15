"""Local demo only. Keep the restored copy separate from regular development."""
from .settings import *  # noqa: F403

DATABASES["default"]["NAME"] = BASE_DIR / ".sample-data" / "db.sqlite3"
MEDIA_ROOT = BASE_DIR / ".sample-data" / "media"
MAILERS = {"default": {"BACKEND": "django.core.mail.backends.console.EmailBackend"}}
SESSION_COOKIE_NAME = "swappi_demo_session"
CSRF_COOKIE_NAME = "swappi_demo_csrf"
