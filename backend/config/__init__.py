# Load the Celery app whenever Django starts, so @shared_task functions
# bind to it (standard Celery + Django setup).
from .celery import app as celery_app

__all__ = ("celery_app",)
