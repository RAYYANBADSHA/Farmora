from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from users.models import User

# Codes expire after 10 minutes and "resend" works for a while after that,
# so a day is plenty of time to finish signing up.
PENDING_LIFETIME = timedelta(hours=24)


class Command(BaseCommand):
    help = "Delete signups whose verification code was never confirmed within 24 hours."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Only list what would be deleted.")

    def handle(self, *args, dry_run=False, **options):
        stale = User.objects.filter(
            User.pending_registration_filter(), date_joined__lt=timezone.now() - PENDING_LIFETIME
        )
        emails = list(stale.values_list("email", flat=True))
        if not dry_run:
            stale.delete()
        verb = "Would delete" if dry_run else "Deleted"
        self.stdout.write(f"{verb} {len(emails)} unverified account(s)" + (f": {', '.join(emails)}" if emails else "."))
