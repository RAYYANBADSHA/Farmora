from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.core.management.base import BaseCommand
from django.db import transaction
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
        for listing_id in list(expired.values_list("id", flat=True)):
            # Re-read under the same row lock bids take (see
            # bidding/views.py). A bid that landed in the last seconds may
            # have extended the deadline (anti-sniping) after the query
            # above ran — closing on the stale deadline would end the
            # auction from under that bidder.
            with transaction.atomic():
                listing = (
                    Listing.objects.select_for_update()
                    .filter(pk=listing_id, status=Listing.Status.ACTIVE, auction_deadline__lte=timezone.now())
                    .first()
                )
                if listing is None:
                    continue

                top_bid = listing.bids.order_by("-amount", "created_at").first()
                reserve_missed = bool(
                    top_bid and listing.reserve_price is not None and top_bid.amount < listing.reserve_price
                )
                if top_bid and not reserve_missed:
                    listing.status = Listing.Status.SOLD
                    listing.winner = top_bid.bidder
                    listing.sold_price = top_bid.amount
                    listing.sold_at = timezone.now()
                    listing.save(update_fields=["status", "winner", "sold_price", "sold_at"])
                else:
                    listing.status = Listing.Status.CLOSED
                    listing.save(update_fields=["status"])

            channel_layer = get_channel_layer()

            if reserve_missed:
                notify(
                    user=listing.seller,
                    notification_type=Notification.Type.AUCTION_ENDED_NO_WINNER,
                    message=(
                        f"Your auction '{listing.title}' ended below your reserve "
                        f"(highest bid Rs. {top_bid.amount:,.0f}). It did not sell."
                    )[:255],
                    related_listing_id=listing.id,
                )
                notify(
                    user=top_bid.bidder,
                    notification_type=Notification.Type.AUCTION_ENDED_NO_WINNER,
                    message=f"The auction for '{listing.title}' ended without meeting the seller's reserve price."[:255],
                    related_listing_id=listing.id,
                )
                result_data = {
                    "event": "AUCTION_CLOSED",
                    "listing_id": str(listing.id),
                    "winner_name": None,
                    "winning_amount": None,
                    "reserve_not_met": True,
                }
            elif top_bid:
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
                    "winner_name": top_bid.bidder.masked_name,
                    "winning_amount": str(top_bid.amount),
                }
            else:
                notify(
                    user=listing.seller,
                    notification_type=Notification.Type.AUCTION_ENDED_NO_WINNER,
                    message=f"Your auction '{listing.title}' ended with no bids.",
                    related_listing_id=listing.id,
                )
                result_data = {
                    "event": "AUCTION_CLOSED",
                    "listing_id": str(listing.id),
                    "winner_name": None,
                    "winning_amount": None,
                }

            if channel_layer is not None:
                async_to_sync(channel_layer.group_send)(
                    f"auction_{listing.id}",
                    {"type": "auction.closed", "data": result_data},
                )

            closed_count += 1

        self.stdout.write(self.style.SUCCESS(f"Closed {closed_count} expired auction(s)."))
