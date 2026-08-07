from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.core.management.base import BaseCommand
from django.utils import timezone

from listings.models import Listing
from notifications.models import Notification
from notifications.services import notify


class Command(BaseCommand):
    help = (
        "Closes auctions whose deadline has passed: sets the winner (highest "
        "bidder), marks the listing SOLD or CLOSED, and notifies everyone "
        "involved. Intended to run periodically (cron / Celery beat every "
        "1-2 minutes)."
    )

    def handle(self, *args, **options):
        expired = Listing.objects.filter(
            listing_mode=Listing.ListingMode.AUCTION,
            status=Listing.Status.ACTIVE,
            auction_deadline__lte=timezone.now(),
        )

        closed_count = 0
        for listing in expired:
            top_bid = listing.bids.order_by("-amount").first()
            channel_layer = get_channel_layer()

            if top_bid:
                listing.status = Listing.Status.SOLD
                listing.winner = top_bid.bidder
                listing.save(update_fields=["status", "winner"])

                notify(
                    user=top_bid.bidder,
                    notification_type=Notification.Type.AUCTION_WON,
                    message=f"Congratulations! You won the auction for '{listing.title}' at Rs. {top_bid.amount}.",
                    related_listing_id=listing.id,
                )
                notify(
                    user=listing.seller,
                    notification_type=Notification.Type.AUCTION_SOLD,
                    message=f"Your listing '{listing.title}' sold for Rs. {top_bid.amount}.",
                    related_listing_id=listing.id,
                )
                result_data = {
                    "event": "AUCTION_CLOSED",
                    "listing_id": str(listing.id),
                    "winner_username": top_bid.bidder.username,
                    "winning_amount": str(top_bid.amount),
                }
            else:
                listing.status = Listing.Status.CLOSED
                listing.save(update_fields=["status"])

                notify(
                    user=listing.seller,
                    notification_type=Notification.Type.AUCTION_ENDED_NO_WINNER,
                    message=f"Your auction '{listing.title}' ended with no bids.",
                    related_listing_id=listing.id,
                )
                result_data = {
                    "event": "AUCTION_CLOSED",
                    "listing_id": str(listing.id),
                    "winner_username": None,
                    "winning_amount": None,
                }

            if channel_layer is not None:
                async_to_sync(channel_layer.group_send)(
                    f"auction_{listing.id}",
                    {"type": "auction.closed", "data": result_data},
                )

            closed_count += 1

        self.stdout.write(self.style.SUCCESS(f"Closed {closed_count} expired auction(s)."))
