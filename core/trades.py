"""Shared marketplace transitions. Call mutating helpers inside a transaction."""
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from listings.models import Listing
from notifications.utils import notify
from offers.models import Meetup, Offer


def eligible():
    return User.objects.filter(is_active=True, is_staff=False, banned=False, verification_status="verified").filter(
        Q(restricted_until__isnull=True) | Q(restricted_until__lte=timezone.now())
    ).filter(Q(renewal_due__isnull=True) | Q(renewal_due__gt=timezone.localdate()))


def blocked(a, b):
    return a.blocked.filter(pk=b.pk).exists() or b.blocked.filter(pk=a.pk).exists()


def related(item):
    return Offer.objects.filter(Q(listing=item) | Q(offered_listing=item), status__in=Offer.ACTIVE_STATUSES)


def tell(offer, title, detail="", only=None, section=None):
    for person, tab in [(offer.buyer, "sent"), (offer.listing.seller, "received")]:
        if only is None or person == only:
            notify(person, "offer", title, f"{offer.listing.title} - {detail}" if detail else offer.listing.title,
                   reverse("offers") + "#" + (section or tab))


def cancel(offer, reason):
    if offer.status not in Offer.ACTIVE_STATUSES:
        return
    if offer.status == "accepted":
        Listing.objects.filter(pk__in=[offer.listing_id, offer.offered_listing_id], status="reserved").update(
            status="active", updated_at=timezone.now())
    Meetup.objects.filter(offer=offer).update(status="cancelled", code="", proposed_time=None)
    offer.status = "cancelled"
    offer.closure_reason = reason[:255]
    offer.save(update_fields=["status", "closure_reason", "updated_at"])
    tell(offer, "Trade cancelled", reason, section="closed")


def close_listing(item, reason, status="removed"):
    for offer in related(item).select_for_update():
        if offer.status == "accepted":
            cancel(offer, reason)
        else:
            offer.status, offer.closure_reason = "declined", reason
            offer.save(update_fields=["status", "closure_reason", "updated_at"])
            Meetup.objects.filter(offer=offer).update(status="cancelled")
            tell(offer, "Offer closed", reason, section="closed")
    item.status = status
    item.save(update_fields=["status", "updated_at"])


def pause_account(user):
    for offer in Offer.objects.select_for_update().filter(
        Q(buyer=user) | Q(listing__seller=user), status__in=Offer.ACTIVE_STATUSES
    ):
        cancel(offer, "A participant is no longer available to trade.")


def deadline(meetup, offer):
    return (meetup.completed_at or offer.updated_at) + timedelta(days=settings.REVIEW_DAYS)


def edited(item):
    for offer in related(item).select_for_update():
        if offer.status == "accepted":
            continue
        field = "buyer_reconfirm" if item.pk == offer.listing_id else "seller_reconfirm"
        setattr(offer, field, True)
        offer.save(update_fields=[field, "updated_at"])
        tell(offer, "Listing changed", "Check the updated listing and confirm your offer.",
             only=offer.other_party(item.seller))


def restrict(user, note, permanent=False):
    user.banned = permanent
    user.restricted_until = None if permanent else timezone.now() + timedelta(days=settings.SUSPENSION_DAYS)
    user.restriction_note = note
    user.save(update_fields=["banned", "restricted_until", "restriction_note"])
    pause_account(user)
    notify(user, "system", "Trading restricted", note)


@transaction.atomic
def maintain():
    now = timezone.now()
    users = User.objects.filter(is_staff=False, verification_status="verified")
    users.filter(renewal_due=None).update(
        renewal_due=timezone.localdate() + timedelta(days=settings.ENROLLMENT_DAYS))
    for student in users.select_for_update().filter(renewal_due__lte=timezone.localdate()):
        pause_account(student)
        student.verification_status = "unverified"
        student.save(update_fields=["verification_status"])
        notify(student, "verification", "Renew your enrollment", "Submit your current COR to continue trading.")
    if settings.LISTING_IDLE_DAYS:
        for item in Listing.objects.select_for_update().filter(
            status="active", updated_at__lt=now - timedelta(days=settings.LISTING_IDLE_DAYS)
        ).exclude(offers__status__in=Offer.ACTIVE_STATUSES).exclude(swap_offers__status__in=Offer.ACTIVE_STATUSES):
            close_listing(item, "Listing expired.", "expired")
            notify(item.seller, "system", "Listing expired", item.title, reverse("my_listings"))
    for meet in Meetup.objects.select_for_update().filter(
        offer__status="accepted", scheduled_at__range=(now, now + timedelta(hours=24)), reminder_sent=False
    ):
        if Meetup.objects.filter(pk=meet.pk, reminder_sent=False).update(reminder_sent=True):
            tell(meet.offer, "Upcoming meetup", f"{meet.location}, {timezone.localtime(meet.scheduled_at):%b %d, %I:%M %p}")


class MaintenanceMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        from django.core.cache import cache
        if request.user.is_authenticated and cache.add("market-maintenance", True, 300):
            try:
                maintain()
                request.user.refresh_from_db()
            except Exception:
                cache.delete("market-maintenance")
                raise
        return self.get_response(request)
