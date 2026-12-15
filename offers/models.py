import secrets

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from listings.models import Listing


class Offer(models.Model):
    class OfferType(models.TextChoices):
        CASH = "cash", "Cash offer"
        SWAP = "swap", "Swap offer"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        COUNTERED = "countered", "Countered"
        ACCEPTED = "accepted", "Accepted"
        DECLINED = "declined", "Declined"
        TRADED_ELSEWHERE = "traded", "Traded elsewhere"
        WITHDRAWN = "withdrawn", "Withdrawn"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    OPEN_STATUSES = [Status.PENDING, Status.COUNTERED]
    ACTIVE_STATUSES = [Status.PENDING, Status.COUNTERED, Status.ACCEPTED]

    listing = models.ForeignKey(Listing, on_delete=models.CASCADE, related_name="offers")
    buyer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="offers_made")
    offer_type = models.CharField(max_length=10, choices=OfferType.choices)
    amount = models.DecimalField(max_digits=9, decimal_places=2, null=True, blank=True)
    offered_listing = models.ForeignKey(
        Listing, null=True, blank=True, on_delete=models.SET_NULL, related_name="swap_offers",
        help_text="The buyer's own item offered in a swap.",
    )
    message = models.CharField(max_length=300, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    swap_photo = models.ImageField(upload_to="swaps/", blank=True)
    counter_amount = models.DecimalField(max_digits=9, decimal_places=2, null=True, blank=True)
    counter_message = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)
    buyer_reconfirm = models.BooleanField(default=False)
    seller_reconfirm = models.BooleanField(default=False)
    closure_reason = models.CharField(max_length=255, blank=True)

    @property
    def held(self):
        return self.status in self.OPEN_STATUSES and (
            self.listing.status != "active" or bool(self.offered_listing_id and self.offered_listing.status != "active")
        )

    responded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.get_offer_type_display()} on {self.listing} by {self.buyer}"

    @property
    def seller(self):
        return self.listing.seller

    def other_party(self, user):
        return self.seller if user.pk == self.buyer_id else self.buyer

    def involves(self, user):
        return user.pk in (self.buyer_id, self.listing.seller_id)

    @property
    def summary(self):
        if self.offer_type == self.OfferType.SWAP and self.offered_listing:
            return f"{self.offered_listing.title} for {self.listing.title}"
        amount = self.counter_amount if self.status == self.Status.COUNTERED else self.amount
        return f"₱{amount:,.0f} for {self.listing.title}" if amount is not None else self.listing.title


class Message(models.Model):
    offer = models.ForeignKey(Offer, on_delete=models.CASCADE, related_name="messages")
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="messages_sent")
    body = models.TextField(max_length=1000)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["created_at"]


class Meetup(models.Model):
    class Status(models.TextChoices):
        PROPOSED = "proposed", "Proposed"
        CONFIRMED = "confirmed", "Meetup confirmed"
        COMPLETED = "completed", "Completed"
        MISSED = "missed", "Missed"
        CANCELLED = "cancelled", "Cancelled"

    offer = models.OneToOneField(Offer, on_delete=models.CASCADE, related_name="meetup")
    location = models.CharField(max_length=60, choices=Listing.MEETUP_SPOTS, default="WMSU Main Gate")
    class Evidence(models.TextChoices):
        PENDING = "pending", "Pending review"
        VERIFIED = "verified", "Verified"
        FLAGGED = "flagged", "Flagged"
        RETRY = "retry", "Resubmission"

    evidence = models.CharField(max_length=12, choices=Evidence.choices, default=Evidence.PENDING)
    review_note = models.CharField(max_length=255, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    proposed_time = models.DateTimeField(null=True, blank=True)
    proposed_spot = models.CharField(max_length=60, blank=True)
    reminder_sent = models.BooleanField(default=False)
    scheduled_at = models.DateTimeField(null=True, blank=True)
    notes = models.CharField(max_length=200, blank=True)
    proposed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PROPOSED)
    buyer_confirmed = models.BooleanField(default=False, help_text="Buyer says the exchange happened.")
    seller_confirmed = models.BooleanField(default=False, help_text="Seller says the exchange happened.")
    created_at = models.DateTimeField(default=timezone.now)
    # Proof of handover: the buyer shows the code in person, the seller enters it with a photo.
    code = models.CharField(max_length=6, blank=True)
    code_attempts = models.PositiveSmallIntegerField(default=0)
    handover_photo = models.ImageField(upload_to="handovers/", blank=True)

    MAX_CODE_ATTEMPTS = 5

    class Meta:
        ordering = ["scheduled_at"]

    def new_code(self):
        self.code = f"{secrets.randbelow(10**6):06d}"
        self.code_attempts = 0
        self.save(update_fields=["code", "code_attempts"])

    def __str__(self):
        return f"Meetup for {self.offer.listing} at {self.location}"

    @property
    def is_today(self):
        return bool(self.scheduled_at) and timezone.localdate(self.scheduled_at) == timezone.localdate()


class RatingQuerySet(models.QuerySet):
    def public(self):
        from datetime import timedelta
        from django.db.models import Exists, OuterRef, Q
        other = self.model.objects.filter(meetup_id=OuterRef("meetup_id")).exclude(rater_id=OuterRef("rater_id"))
        cutoff = timezone.now() - timedelta(days=settings.REVIEW_DAYS)
        return self.filter(hidden=False, meetup__offer__status="completed").exclude(
            meetup__evidence="flagged"
        ).filter(Exists(other) | Q(meetup__completed_at__lte=cutoff) |
                 Q(meetup__completed_at__isnull=True, meetup__offer__updated_at__lte=cutoff))


class Rating(models.Model):
    meetup = models.ForeignKey(Meetup, on_delete=models.CASCADE, related_name="ratings")
    objects = RatingQuerySet.as_manager()
    hidden = models.BooleanField(default=False)
    rater = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="ratings_given")
    ratee = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="ratings_received")
    stars = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    comment = models.CharField(max_length=300, blank=True)
    photo = models.ImageField(upload_to="reviews/", blank=True)

    @property
    def photo_url(self):
        return self.photo.url if self.photo else ""
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["meetup", "rater"], name="one_rating_per_meetup_per_user")]
