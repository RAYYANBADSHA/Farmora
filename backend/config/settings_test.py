"""
Settings for running the test suite without a live PostgreSQL or Redis.

    python manage.py test --settings=config.settings_test

The app runs on PostgreSQL and Redis in development and production; this
module exists only so `manage.py test` is a single command on a laptop
with neither installed. It imports the real settings and overrides the
two backends that need a running server, so every other setting under
test -- throttles, auth, installed apps, payment provider -- is the real
one, which is the point. Swapping in a lighter DB is fine; swapping in a
lighter auth stack would make the suite test something other than the app.
"""

from config.settings import *  # noqa: F401,F403

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": ":memory:",
    }
}

CHANNEL_LAYERS = {"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}

# Password hashing is the single biggest cost in a Django test run.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

# No Redis needed for tests: a per-process cache, and Celery tasks run
# inline (a task "queued" in a test executes before the call returns).
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True

# The manifest storage needs `collectstatic` to have run; tests don't.
STORAGES = {**STORAGES, "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}}

# Never call the real video service from tests: the stub provider needs no
# network and no account, whatever VIDEO_PROVIDER/DAILY_API_KEY .env sets.
# The Daily provider itself is covered by vet/tests.py with mocked HTTP.
VIDEO_PROVIDER = "stub"
DAILY_API_KEY = ""
