from celery import shared_task
from django.core.management import call_command


@shared_task(ignore_result=True)
def send_appointment_reminders():
    """Periodic job (see config/celery.py) — runs the management command of
    the same name, which stays usable by hand: python manage.py send_appointment_reminders"""
    call_command("send_appointment_reminders", verbosity=0)
