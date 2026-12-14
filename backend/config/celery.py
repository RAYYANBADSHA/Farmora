"""
Celery — background jobs and the periodic scheduler.

Two processes run alongside the web server (see the docker-compose files):

  worker:  celery -A config worker   — runs queued tasks (notification
           emails today; anything slow that shouldn't hold up a request).
  beat:    celery -A config beat     — fires the periodic jobs below. Run
           exactly ONE beat process, or every job fires once per beat.

This replaces the old `while true; do ...; sleep 30; done` shell loop:
jobs now have their own intervals, failures are logged and retried, and a
slow job no longer delays all the others.
"""

import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

app = Celery("farmora")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()

app.conf.beat_schedule = {
    # Auctions must close (and late bids be refused) within seconds of the
    # deadline, so this one runs often; the rest are housekeeping.
    "close-expired-auctions": {"task": "bidding.tasks.close_expired_auctions", "schedule": 30.0},
    "send-appointment-reminders": {"task": "vet.tasks.send_appointment_reminders", "schedule": 5 * 60.0},
    "expire-listings": {"task": "listings.tasks.expire_listings", "schedule": 10 * 60.0},
    "expire-featured-placements": {"task": "payments.tasks.expire_featured_placements", "schedule": 10 * 60.0},
    "delete-unverified-accounts": {"task": "users.tasks.delete_unverified_accounts", "schedule": 60 * 60.0},
}
