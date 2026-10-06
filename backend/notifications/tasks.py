import logging

from celery import shared_task
from django.core.mail import send_mail

logger = logging.getLogger(__name__)


@shared_task(bind=True, ignore_result=True, max_retries=5, default_retry_delay=60)
def send_email(self, subject, body, recipient):
    """Sends one notification email. SMTP hiccups are retried (up to 5
    times, a minute apart) instead of the email being lost."""
    try:
        send_mail(subject=subject, message=body, from_email=None, recipient_list=[recipient], fail_silently=False)
    except Exception as exc:
        logger.warning("Email to %s failed (attempt %s): %s", recipient, self.request.retries + 1, exc)
        raise self.retry(exc=exc)
