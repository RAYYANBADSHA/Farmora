# syntax=docker/dockerfile:1
#
# Two targets:
#   docker build --target dev  .   -> local development (code is bind-mounted)
#   docker build --target prod .   -> production image (code baked in, non-root)
# docker-compose.yml uses `dev`; docker-compose.prod.yml uses `prod`.

FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq-dev gcc \
    && rm -rf /var/lib/apt/lists/*

# The ML stack first, in its own layer: it's gigabytes and changes rarely,
# so editing a web dependency below doesn't re-download it.
COPY requirements-ml.txt .
RUN pip install -r requirements-ml.txt

COPY requirements.txt .
RUN pip install -r requirements.txt


# --- Development: source is bind-mounted over /app by docker-compose.yml ---
FROM base AS dev
EXPOSE 8000
CMD ["daphne", "-b", "0.0.0.0", "-p", "8000", "config.asgi:application"]


# --- Production ---
FROM base AS prod

# Never run the app as root: a compromised process shouldn't own the box.
RUN useradd --create-home --uid 1000 farmora

COPY --chown=farmora:farmora . .

# Static files are collected at build time (served by WhiteNoise). The
# build needs some settings values, none of them real secrets.
RUN SECRET_KEY=build-only DEBUG=False PAYMENT_PROVIDER=JAZZCASH \
    python manage.py collectstatic --noinput \
    && mkdir -p /app/media /app/private_media \
    && chown -R farmora:farmora /app/staticfiles /app/media /app/private_media

USER farmora
EXPOSE 8000

# Default process: the web server. The worker/beat services in
# docker-compose.prod.yml override this command with Celery.
CMD ["daphne", "-b", "0.0.0.0", "-p", "8000", "--proxy-headers", "config.asgi:application"]
