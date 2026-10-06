"""
Retires promotion windows whose paid time has run out.

Run alongside close_expired_auctions on the same schedule:

    */5 * * * *  python manage.py expire_featured_placements

Written to be safe to run every minute and safe to run never: the
`featured_until` timestamp on Listing is the source of truth and
`Listing.is_featured` already compares it to now, so a missed run degrades
to "the admin list still shows an expired placement as unexpired", not to
"sellers keep getting free promotion". That property is deliberate --
anything whose correctness depends on cron actually firing will eventually
be wrong.
"""

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from listings.models import Listing
from payments.models import FeaturedPlacement


class Command(BaseCommand):
    help = "Mark elapsed featured placements as expired and clear the listing cache."

    @transaction.atomic
    def handle(self, *args, **options):
        now = timezone.now()

        elapsed = FeaturedPlacement.objects.select_for_update().filter(
            is_expired=False, ends_at__lte=now
        )
        listing_ids = list(elapsed.values_list("listing_id", flat=True))
        count = elapsed.update(is_expired=True)

        # Only clear the cache for listings with no OTHER live window. A
        # seller who stacked two purchases must not lose the second one
        # when the first elapses.
        cleared = 0
        for listing_id in set(listing_ids):
            still_live = FeaturedPlacement.objects.filter(
                listing_id=listing_id, is_expired=False, ends_at__gt=now
            ).order_by("-ends_at").first()
            if still_live:
                Listing.objects.filter(pk=listing_id).update(featured_until=still_live.ends_at)
            else:
                Listing.objects.filter(pk=listing_id).update(featured_until=None)
                cleared += 1

        self.stdout.write(
            self.style.SUCCESS(f"Expired {count} placement(s); cleared {cleared} listing(s).")
        )
