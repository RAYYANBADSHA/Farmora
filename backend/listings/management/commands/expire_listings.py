from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db.models import F
from django.utils import timezone

from listings.models import Listing
from notifications.models import Notification
from notifications.services import notify

# Sellers get one heads-up this long before a listing expires.
EXPIRY_WARNING = timedelta(days=2)


class Command(BaseCommand):
    help = (
        "Expires fixed-price listings past their expires_at, and warns sellers "
        "whose listings expire within 2 days. Run periodically (the "
        "auction-scheduler service runs it every 30s)."
    )

    def handle(self, *args, **options):
        now = timezone.now()

        expired = Listing.objects.filter(
            listing_mode=Listing.ListingMode.FIXED,
            status=Listing.Status.ACTIVE,
            expires_at__lte=now,
        )
        expired_count = expired.update(status=Listing.Status.EXPIRED)

        # One warning per expiry date (see Listing.expiry_warning_sent_for).
        warned = 0
        due = (
            Listing.objects.filter(
                listing_mode=Listing.ListingMode.FIXED,
                status=Listing.Status.ACTIVE,
                expires_at__gt=now,
                expires_at__lte=now + EXPIRY_WARNING,
            )
            .exclude(expiry_warning_sent_for=F("expires_at"))
            .select_related("seller")
        )
        for listing in due:
            notify(
                user=listing.seller,
                notification_type=Notification.Type.LISTING_EXPIRING,
                message=f"'{listing.title}' expires on {listing.expires_at:%d %b}. Renew it to keep it live."[:255],
                related_listing_id=listing.id,
            )
            Listing.objects.filter(pk=listing.pk).update(expiry_warning_sent_for=listing.expires_at)
            warned += 1

        self.stdout.write(self.style.SUCCESS(f"Expired {expired_count} listing(s); warned {warned} seller(s)."))
