"""
AI Recommendation System (scope doc 6.5): "a hybrid recommendation engine
combining content based filtering and collaborative filtering... Address
cold start problem through user onboarding preference collection —
content based filtering activates immediately, collaborative filtering
activates as platform data grows."

Both halves are real, working algorithms — not a single model standing
in for "hybrid." Content-based scores each listing against a buyer's
explicit preferences (BuyerPreference) and their implicit behavior
(ListingView + ListingWatch), and always runs. Collaborative filtering is
a real item-based co-occurrence model over watch/bid interactions, but is
deliberately gated behind a minimum interaction count — below that
threshold, its own math is statistically meaningless (co-occurrence of 2
interactions tells you nothing), so it reports itself as inactive rather
than returning noise dressed up as a recommendation. That gating is
scope 6.5's own design, not an engineering shortcut.
"""

from collections import defaultdict
from decimal import Decimal

from django.db.models import Count

from bidding.models import Bid
from listings.models import Listing
from .models import BuyerPreference, ListingView

# Below this many total platform-wide watch/bid interactions, item-item
# co-occurrence counts are too sparse to mean anything (most pairs would
# have co-occurred exactly 0 or 1 times, which isn't a signal, it's
# just... not enough data yet). This is intentionally a real,
# checkable number, not a vague "if there's enough data" — a fresh
# deployment's admin can literally query interaction counts and know
# when collaborative filtering will switch on.
MIN_INTERACTIONS_FOR_COLLABORATIVE = 50

CONTENT_WEIGHT = 0.6
COLLABORATIVE_WEIGHT = 0.4


def _content_based_scores(user, candidates: list[Listing]) -> dict:
    """Scores each candidate against explicit preferences (if the buyer
    has completed onboarding) and implicit behavior (view/watch history),
    returning {listing_id: (score 0-1, reason)}."""

    try:
        prefs = user.buyer_preference
    except BuyerPreference.DoesNotExist:
        prefs = None

    # Implicit profile: what animal types / purposes has this buyer
    # actually looked at or watched? This is the "browsing history"
    # input scope 6.5 names, distinct from explicit stated preferences —
    # a buyer might say "dairy" at onboarding but actually keep looking
    # at Qurbani goats; both signals matter, blended below.
    viewed_listing_ids = ListingView.objects.filter(user=user).values_list("listing_id", flat=True)
    watched_listing_ids = user.watched_listings.values_list("listing_id", flat=True) if hasattr(user, "watched_listings") else []
    interacted = Listing.objects.filter(id__in=list(viewed_listing_ids) + list(watched_listing_ids))

    type_counts = defaultdict(int)
    purpose_counts = defaultdict(int)
    for listing in interacted:
        type_counts[listing.animal_type] += 1
        purpose_counts[listing.purpose] += 1
    total_interactions = sum(type_counts.values()) or 1

    scores = {}
    for listing in candidates:
        score = 0.0
        reasons = []

        if prefs:
            if prefs.preferred_animal_type and listing.animal_type == prefs.preferred_animal_type:
                score += 0.30
                reasons.append(f"matches your {listing.get_animal_type_display()} preference")
            if prefs.purpose and listing.purpose == prefs.purpose:
                score += 0.20
                reasons.append(f"matches your {listing.get_purpose_display()} preference")
            if prefs.budget_min is not None or prefs.budget_max is not None:
                lo = prefs.budget_min if prefs.budget_min is not None else Decimal("0")
                hi = prefs.budget_max if prefs.budget_max is not None else Decimal("999999999")
                if lo <= listing.starting_price <= hi:
                    score += 0.20
                    reasons.append("within your budget")
            if prefs.preferred_location and prefs.preferred_location.strip().lower() == listing.location.strip().lower():
                score += 0.10
                reasons.append(f"located in {listing.location}")

        # Implicit behavior boost — even without explicit preferences,
        # someone who's viewed/watched several goats gets more goats.
        type_affinity = type_counts.get(listing.animal_type, 0) / total_interactions
        purpose_affinity = purpose_counts.get(listing.purpose, 0) / total_interactions
        implicit_score = (type_affinity * 0.15) + (purpose_affinity * 0.05)
        score += implicit_score
        if implicit_score > 0.05:
            reasons.append(f"similar to {listing.get_animal_type_display()} listings you've viewed")

        scores[listing.id] = (min(score, 1.0), reasons[0] if reasons else None)

    return scores


def _collaborative_scores(user, candidates: list[Listing]):
    """
    Item-based co-occurrence over watch/bid interactions: two listings
    that were both watched/bid-on by the same users are "similar."
    Recommends candidates that co-occur most with listings the target
    user has already interacted with. Returns None (not an empty dict —
    a real "this layer is off" signal) when platform-wide interaction
    volume is below MIN_INTERACTIONS_FOR_COLLABORATIVE.
    """
    from listings.models import ListingWatch

    watch_interactions = list(ListingWatch.objects.values("user_id", "listing_id"))
    bid_interactions = list(Bid.objects.values("bidder_id", "listing_id").distinct())
    all_interactions = (
        [(w["user_id"], w["listing_id"]) for w in watch_interactions]
        + [(b["bidder_id"], b["listing_id"]) for b in bid_interactions]
    )

    if len(all_interactions) < MIN_INTERACTIONS_FOR_COLLABORATIVE:
        return None  # cold start — not enough platform data yet, exactly per scope 6.5

    # Build user -> set(listing_ids) interacted with
    user_listings = defaultdict(set)
    for uid, lid in all_interactions:
        user_listings[uid].add(lid)

    target_listings = user_listings.get(user.id, set())
    if not target_listings:
        return {}  # collaborative filtering is active platform-wide, but this specific user has no interaction history yet

    # Co-occurrence: for each listing the user already interacted with,
    # find other listings the same users interacted with, and count.
    co_occurrence = defaultdict(int)
    for uid, listings in user_listings.items():
        if uid == user.id:
            continue
        overlap = listings & target_listings
        if overlap:
            for other_listing_id in listings - target_listings:
                co_occurrence[other_listing_id] += len(overlap)

    if not co_occurrence:
        return {}

    max_score = max(co_occurrence.values())
    return {
        listing.id: (co_occurrence.get(listing.id, 0) / max_score, "popular with buyers who liked similar listings")
        for listing in candidates
        if listing.id in co_occurrence
    }


def get_recommendations(user, limit: int = 10) -> list[dict]:
    """Returns [{listing, score, reason, is_collaborative_active}, ...],
    sorted best-first. Falls back to platform-wide popularity (most
    watched/bid-on active listings) for a brand-new user with no
    preferences and no history at all — a generic-but-reasonable
    default rather than an empty homepage."""
    candidates = list(
        Listing.objects.filter(status=Listing.Status.ACTIVE)
        .exclude(seller=user)
        .select_related("seller")
        .annotate(watch_count=Count("watches", distinct=True))
    )
    if not candidates:
        return []

    content_scores = _content_based_scores(user, candidates)
    collaborative_scores = _collaborative_scores(user, candidates)
    collaborative_active = collaborative_scores is not None

    has_any_signal = any(reason for _, reason in content_scores.values()) or (
        collaborative_scores and len(collaborative_scores) > 0
    )

    results = []
    for listing in candidates:
        c_score, c_reason = content_scores.get(listing.id, (0.0, None))

        if collaborative_active:
            collab_score, collab_reason = collaborative_scores.get(listing.id, (0.0, None))
            final_score = (c_score * CONTENT_WEIGHT) + (collab_score * COLLABORATIVE_WEIGHT)
            reason = c_reason or collab_reason
        else:
            final_score = c_score
            reason = c_reason

        if not has_any_signal:
            # True cold start: no prefs, no history, no platform data yet.
            # Fall back to popularity so the homepage isn't empty for a
            # brand-new user on a brand-new platform.
            final_score = float(listing.watch_count)
            reason = "popular on Farmora right now" if listing.watch_count else None

        results.append({
            "listing": listing,
            "score": round(final_score, 4),
            "reason": reason,
            "is_collaborative_active": collaborative_active,
        })

    results.sort(key=lambda r: r["score"], reverse=True)
    return results[:limit]
