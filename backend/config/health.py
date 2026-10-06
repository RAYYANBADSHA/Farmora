"""GET /api/health/ — for load balancers, Docker health checks and uptime
monitors. 200 when the app can reach its database and Redis, 503 if not.
Unauthenticated and unthrottled; returns no data beyond pass/fail."""

import logging

from django.core.cache import cache
from django.db import connection
from django.http import JsonResponse

logger = logging.getLogger(__name__)


def health(request):
    checks = {}
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        checks["database"] = "ok"
    except Exception:
        logger.exception("Health check: database unreachable")
        checks["database"] = "error"
    try:
        cache.set("health-check", "1", 10)
        checks["cache"] = "ok" if cache.get("health-check") == "1" else "error"
    except Exception:
        logger.exception("Health check: cache unreachable")
        checks["cache"] = "error"

    healthy = all(value == "ok" for value in checks.values())
    return JsonResponse({"status": "ok" if healthy else "error", **checks}, status=200 if healthy else 503)
