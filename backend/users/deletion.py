"""Account deletion — see AccountDeleteView for why it anonymises."""

import uuid

from django.db import transaction
from django.db.models import Q

from .sessions import revoke_all_sessions


def deletion_blockers(user):
    """Reasons the account can't be deleted right now. Each is a commitment
    to another person that deleting would silently break."""
    from bidding.models import Bid
    from listings.models import Listing
    from vet.models import Appointment

    reasons = []
    if Listing.objects.filter(
        seller=user, listing_mode=Listing.ListingMode.AUCTION, status=Listing.Status.ACTIVE, bids__isnull=False
    ).exists():
        reasons.append("You have a live auction with bids. Wait for it to close first.")

    for listing in Listing.objects.filter(
        bids__bidder=user, listing_mode=Listing.ListingMode.AUCTION, status=Listing.Status.ACTIVE
    ).distinct():
        top = listing.bids.order_by("-amount", "created_at").first()
        if top and top.bidder_id == user.id:
            reasons.append(f"You're the highest bidder on '{listing.title}'. Wait for that auction to close first.")

    if Appointment.objects.filter(
        Q(patient=user) | Q(vet=user),
        status__in=[Appointment.Status.PENDING, Appointment.Status.CONFIRMED],
    ).exists():
        reasons.append("You have an upcoming vet consultation. Cancel or complete it first.")
    return reasons


@transaction.atomic
def delete_account(user):
    from bidding.models import AutoBid
    from listings.models import Listing

    # Take down everything still on offer; sold/closed history stays.
    Listing.objects.filter(
        seller=user,
        status__in=[Listing.Status.DRAFT, Listing.Status.PENDING_REVIEW, Listing.Status.ACTIVE],
    ).update(status=Listing.Status.CLOSED)
    AutoBid.objects.filter(bidder=user, is_active=True).update(is_active=False)

    for file_field in (user.cnic_document, user.pvmc_document, user.profile_picture):
        if file_field:
            file_field.delete(save=False)

    user.username = f"deleted-{uuid.uuid4().hex[:12]}"
    user.email = ""
    user.first_name = ""
    user.last_name = ""
    user.display_name = "Deleted user"
    user.phone_number = None
    user.cnic_number = None
    user.pvmc_license_number = None
    user.specialization = ""
    user.location = ""
    user.is_active = False
    user.set_unusable_password()
    user.save()

    revoke_all_sessions(user)
