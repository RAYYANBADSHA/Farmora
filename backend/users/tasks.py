from celery import shared_task
from django.core.management import call_command


@shared_task(ignore_result=True)
def delete_unverified_accounts():
    """Periodic job (see config/celery.py) — runs the management command of
    the same name, which stays usable by hand: python manage.py delete_unverified_accounts"""
    call_command("delete_unverified_accounts", verbosity=0)
