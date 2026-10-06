"""
Computes the 9 UCI-schema features (see ml.FEATURE_COLUMNS) for a live
Farmora bid, so the model trained on real eBay shill-bidding data can
score real platform activity.

This is necessarily an approximation, and it's worth being explicit about
where: UCI's features were computed by their own researchers from raw
eBay auction logs using definitions tuned to eBay's data (see their
dataset documentation, archive.ics.uci.edu/dataset/562). Farmora's schema
differs (PKR listings, no fixed reference range for "typical" starting
price, etc.), so a few of these are reasonable domain-informed proxies
rather than exact reproductions of UCI's original computation — each one
is documented below with what it approximates and why.
"""

from django.db.models import Count
from django.utils import timezone

from bidding.models import Bid
from listings.models import Listing

# Reference scales for features that need a fixed normalization range
# (UCI's originals were min-max normalized against their own dataset's
# observed range; Farmora doesn't have an equivalent historical range
# yet, so these are documented starting assumptions — revisit once
# there's enough real platform history to compute empirical percentiles
# instead of a fixed constant).
TYPICAL_MAX_BIDS_PER_AUCTION = 20  # a "busy" auction, used to normalize Auction_Bids to 0-1
TYPICAL_MAX_AUCTION_DURATION_HOURS = 24 * 14  # 14 days, used to normalize Auction_Duration


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, value))


def compute_bid_features(bid: Bid) -> dict:
    listing: Listing = bid.listing
    bidder = bid.bidder

    all_bids_on_listing = list(Bid.objects.filter(listing=listing).order_by("created_at"))
    bidder_bids_on_listing = [b for b in all_bids_on_listing if b.bidder_id == bidder.id]

    # --- Bidder_Tendency ---
    # UCI: "a shill bidder participates exclusively in auctions of few
    # sellers." Approximated here as: of this bidder's bids across the
    # whole platform, what fraction were on this specific seller's
    # listings. A bidder who only ever bids on one seller's animals is
    # exactly the collusive pattern this feature is meant to catch.
    bidder_total_bids = Bid.objects.filter(bidder=bidder).count()
    bidder_bids_on_this_seller = Bid.objects.filter(bidder=bidder, listing__seller_id=listing.seller_id).count()
    bidder_tendency = _clamp01(bidder_bids_on_this_seller / bidder_total_bids) if bidder_total_bids else 1.0

    # --- Bidding_Ratio ---
    # UCI: "participates more frequently [in this auction] to raise the
    # price." Direct equivalent: this bidder's bid count on this auction
    # divided by the auction's total bid count so far.
    total_bids_on_auction = len(all_bids_on_listing)
    bidding_ratio = _clamp01(len(bidder_bids_on_listing) / total_bids_on_auction) if total_bids_on_auction else 1.0

    # --- Successive_Outbidding ---
    # UCI: "successively outbids himself even though he is the current
    # winner." Direct equivalent: was this bidder already the highest
    # bidder on this listing immediately before placing this new bid?
    previous_bids = [b for b in all_bids_on_listing if b.id != bid.id]
    previous_highest = max(previous_bids, key=lambda b: b.amount, default=None) if previous_bids else None
    successive_outbidding = 1.0 if (previous_highest and previous_highest.bidder_id == bidder.id) else 0.0

    # --- Last_Bidding / Early_Bidding ---
    # UCI normalizes bid timing to 0 (auction start) - 1 (auction end).
    # Farmora uses listing.created_at as "auction start" (no separate
    # start-time field exists) and listing.auction_deadline as the end.
    auction_start = listing.created_at
    auction_end = listing.auction_deadline
    duration_seconds = (auction_end - auction_start).total_seconds() if auction_end else None

    def _time_position(timestamp):
        if not duration_seconds or duration_seconds <= 0:
            return 0.5  # no deadline set (shouldn't happen for an auction) — neutral, not a signal either way
        return _clamp01((timestamp - auction_start).total_seconds() / duration_seconds)

    last_bidding = _time_position(bid.created_at)
    bidder_first_bid = min(bidder_bids_on_listing, key=lambda b: b.created_at, default=bid)
    early_bidding = _time_position(bidder_first_bid.created_at)

    # --- Auction_Bids ---
    # UCI: raw bid count, implicitly scaled by the researchers' own
    # dataset range. Normalized here against TYPICAL_MAX_BIDS_PER_AUCTION.
    auction_bids = _clamp01(total_bids_on_auction / TYPICAL_MAX_BIDS_PER_AUCTION)

    # --- Starting_Price_Average ---
    # UCI: this listing's starting price relative to a typical/average
    # starting price. Farmora has no fixed price scale (livestock prices
    # span goats at ~20k PKR to camels at ~500k+ PKR), so this compares
    # the listing against the *median starting price for its own animal
    # type* rather than a platform-wide average — an unusually low
    # starting price *for that species* is the actual shill-bidding
    # signal ("shill bidder offers a small starting price to attract
    # legitimate bidders"), not a low price in absolute PKR terms.
    same_type_prices = list(
        Listing.objects.filter(animal_type=listing.animal_type, listing_mode=Listing.ListingMode.AUCTION)
        .exclude(pk=listing.pk)
        .values_list("starting_price", flat=True)
    )
    if same_type_prices:
        sorted_prices = sorted(same_type_prices)
        median_price = float(sorted_prices[len(sorted_prices) // 2])
        starting_price_average = _clamp01(float(listing.starting_price) / median_price) if median_price else 0.5
    else:
        starting_price_average = 0.5  # not enough platform history yet for this animal type — neutral

    # --- Winning_Ratio ---
    # UCI: "competes in many auctions but hardly wins any." Direct
    # equivalent: of this bidder's *closed* auctions platform-wide, what
    # fraction did they actually win.
    bidder_closed_auction_listings = (
        Listing.objects.filter(bids__bidder=bidder, status=Listing.Status.SOLD)
        .distinct()
    )
    bidder_closed_count = bidder_closed_auction_listings.count()
    bidder_won_count = bidder_closed_auction_listings.filter(winner_id=bidder.id).count()
    winning_ratio = (bidder_won_count / bidder_closed_count) if bidder_closed_count else 0.5  # no history yet — neutral

    # --- Auction_Duration ---
    duration_hours = (duration_seconds / 3600) if duration_seconds else TYPICAL_MAX_AUCTION_DURATION_HOURS
    auction_duration = _clamp01(duration_hours / TYPICAL_MAX_AUCTION_DURATION_HOURS)

    return {
        "Bidder_Tendency": round(bidder_tendency, 4),
        "Bidding_Ratio": round(bidding_ratio, 4),
        "Successive_Outbidding": successive_outbidding,
        "Last_Bidding": round(last_bidding, 4),
        "Auction_Bids": round(auction_bids, 4),
        "Starting_Price_Average": round(starting_price_average, 4),
        "Early_Bidding": round(early_bidding, 4),
        "Winning_Ratio": round(winning_ratio, 4),
        "Auction_Duration": round(auction_duration, 4),
    }


def check_ip_velocity(bid: Bid, window_seconds: int = 60, threshold: int = 3) -> str | None:
    """
    The rule-based half of scope 6.6's "layered security approach": IP
    tracking, independent of the ML model. Flags when the same IP places
    several bids (on any listing, not just this one — a shill account
    ring often spreads bids across auctions) within a short window.
    Returns a human-readable reason string, or None.
    """
    if not bid.ip_address:
        return None

    window_start = bid.created_at - timezone.timedelta(seconds=window_seconds)
    recent_count = Bid.objects.filter(
        ip_address=bid.ip_address, created_at__gte=window_start, created_at__lte=bid.created_at
    ).count()

    if recent_count >= threshold:
        return f"{recent_count} bids from the same IP address within {window_seconds} seconds."
    return None
