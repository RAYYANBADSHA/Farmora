from celery import shared_task
from django.core.management import call_command


@shared_task(ignore_result=True)
def expire_listings():
    """Periodic job (see config/celery.py) — runs the management command of
    the same name, which stays usable by hand: python manage.py expire_listings"""
    call_command("expire_listings", verbosity=0)
