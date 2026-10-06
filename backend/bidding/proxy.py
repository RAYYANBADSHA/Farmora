"""
Proxy bidding — "set your maximum and walk away".

Every serious timed-auction platform has this, and for the same reason:
without it, a timed auction quietly becomes an availability contest. A
buyer who has to be at their phone at 11:47pm to defend a bid is a buyer
who loses to someone with better connectivity, not someone who values the
animal more. Stocklive markets the feature in exactly those terms — a
maximum bid lets a bidder set and forget, reducing the time they need to
be actively involved in the sale — and eBay has run on it for 25 years.

It also happens to be the single highest-leverage fix for a livestock
platform in Pakistan specifically, where the buyer is frequently a farmer
on an intermittent mobile connection, not someone at a desk.

HOW IT WORKS

A bidder submits a *maximum* they are willing to pay, not the amount they
want to bid. The system bids on their behalf, only ever enough to lead by
one increment, and only up to that maximum. So:

    A sets max 100,000  ->  A leads at the reserve, say 50,000
    B sets max  70,000  ->  system bids B to 70,000, then immediately
                            counter-bids A to 71,000 (one increment up)
                            and A still leads. B is outbid instantly.
    B sets max 120,000  ->  system bids B to 101,000. B now leads and A,
                            already at their ceiling, is out.

The winner pays one increment above the runner-up's maximum, never their
own maximum. That is the property that makes it safe to enter an honest
number, and it is why this is not just a convenience feature — it changes
the incentive to bid truthfully.

TIE RULE: if two bidders set the same maximum, the one who set it EARLIER
wins at that amount. Rewarding the earlier commitment is the standard rule
and the only one that does not reward refreshing the page.
"""

from decimal import Decimal

from django.db import transaction

from .models import AutoBid, Bid

# Increment ladder. A flat increment is wrong across two orders of
# magnitude — Rs. 500 is a meaningful step on a goat and noise on a
# breeding buffalo — so the step scales with the current price, the same
# way every auction house's published increment table does.
INCREMENT_LADDER = [
    (Decimal("25000"), Decimal("500")),
    (Decimal("100000"), Decimal("1000")),
    (Decimal("500000"), Decimal("5000")),
    (Decimal("1000000"), Decimal("10000")),
]
TOP_INCREMENT = Decimal("25000")


def increment_for(amount):
    for ceiling, step in INCREMENT_LADDER:
        if amount < ceiling:
            return step
    return TOP_INCREMENT


def next_valid_bid(listing):
    """The smallest amount a new manual bid is allowed to be."""
    highest = listing.bids.order_by("-amount", "created_at").first()
    if highest is None:
        return listing.starting_price
    return highest.amount + increment_for(highest.amount)


@transaction.atomic
def resolve_auction_state(listing, *, actor=None):
    """
    Bring the listing's visible price into line with every standing
    maximum. Called after any new bid or new maximum is registered.

    Returns the Bid rows this call created, oldest first, so the caller can
    broadcast them and send outbid notifications. Usually zero or one; two
    when a new maximum triggers an immediate counter-bid.

    Runs inside a transaction with the autobids locked, because two bids
    landing in the same second must not both read the same "current
    highest" and both conclude they won.
    """
    autobids = list(
        AutoBid.objects.select_for_update()
        .filter(listing=listing, is_active=True)
        .order_by("created_at")
    )
    if not autobids:
        return []

    # Highest ceiling wins; the earlier commitment breaks a tie.
    ranked = sorted(autobids, key=lambda a: (-a.max_amount, a.created_at))
    leader = ranked[0]
    runner_up = ranked[1] if len(ranked) > 1 else None

    highest = listing.bids.order_by("-amount", "created_at").first()
    created = []

    if highest is None:
        # Opening bid. The leader enters at the starting price, never at
        # their own maximum -- bidding someone against themselves is the
        # bug that destroys trust in auto-bid the first time it happens.
        created.append(
            Bid.objects.create(
                listing=listing, bidder=leader.bidder,
                amount=listing.starting_price, is_auto=True,
            )
        )
        highest = created[-1]
        if runner_up is None:
            return created

    current = highest.amount

    if runner_up is None:
        # One standing maximum against a manual bidder. Respond only if
        # someone else is currently in front, and only by one increment.
        if highest.bidder_id == leader.bidder_id:
            return created
        target = min(leader.max_amount, current + increment_for(current))
        if target > current:
            created.append(
                Bid.objects.create(
                    listing=listing, bidder=leader.bidder, amount=target, is_auto=True
                )
            )
        _deactivate_exhausted(listing, autobids)
        return created

    if leader.max_amount == runner_up.max_amount:
        # Tie: the earlier maximum wins AT that amount. The runner-up is
        # deliberately NOT bid up to their ceiling first -- doing so would
        # put them in front at an equal price, and the bid-ordering
        # tiebreak would then hand them a win they did not earn.
        target = leader.max_amount
    else:
        # Second-price-plus-one-increment. The winner pays one increment
        # over the runner-up's maximum, never their own -- the property
        # that makes it safe to enter an honest number.
        target = min(
            leader.max_amount,
            runner_up.max_amount + increment_for(runner_up.max_amount),
        )

        # Walk the runner-up up to their ceiling first, so the public bid
        # history shows the real contest rather than one unexplained jump.
        if highest.bidder_id != runner_up.bidder_id and runner_up.max_amount > current:
            created.append(
                Bid.objects.create(
                    listing=listing, bidder=runner_up.bidder,
                    amount=runner_up.max_amount, is_auto=True,
                )
            )
            current = runner_up.max_amount
            highest = created[-1]

    if target > current or highest.bidder_id != leader.bidder_id:
        target = max(target, current) if highest.bidder_id != leader.bidder_id else target
        target = min(target, leader.max_amount)
        if target > highest.amount or (
            target == highest.amount and highest.bidder_id != leader.bidder_id
        ):
            created.append(
                Bid.objects.create(
                    listing=listing, bidder=leader.bidder, amount=target, is_auto=True
                )
            )

    _deactivate_exhausted(listing, autobids)
    return created


def _deactivate_exhausted(listing, autobids):
    """
    A maximum that has been passed stops being a standing order.

    Kept as a row with is_active=False rather than deleted, so that
    "you were outbid at your maximum of Rs. X" is still answerable months
    later when a farmer asks why they did not win.
    """
    top = listing.bids.order_by("-amount", "created_at").first()
    if top is None:
        return
    for autobid in autobids:
        if autobid.bidder_id != top.bidder_id and autobid.max_amount <= top.amount:
            if autobid.is_active:
                autobid.is_active = False
                autobid.save(update_fields=["is_active"])
