from celery import shared_task
from django.core.management import call_command


@shared_task(ignore_result=True)
def close_expired_auctions():
    """Periodic job (see config/celery.py) — runs the management command of
    the same name, which stays usable by hand: python manage.py close_expired_auctions"""
    call_command("close_expired_auctions", verbosity=0)
