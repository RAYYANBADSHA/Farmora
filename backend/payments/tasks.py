from celery import shared_task
from django.core.management import call_command


@shared_task(ignore_result=True)
def expire_featured_placements():
    """Periodic job (see config/celery.py) — runs the management command of
    the same name, which stays usable by hand: python manage.py expire_featured_placements"""
    call_command("expire_featured_placements", verbosity=0)
