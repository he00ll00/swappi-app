from django.conf import settings
from django.db import models
from django.utils import timezone

from listings.models import Listing
from offers.models import Meetup


class Report(models.Model):
    class Reason(models.TextChoices):
        MISLEADING = "misleading", "Misleading description"
        DUPLICATE = "duplicate", "Duplicate listing"
        PROHIBITED = "prohibited", "Prohibited item"
        SCAM = "scam", "Suspected scam"
        HARASSMENT = "harassment", "Harassment or unsafe behaviour"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        REVIEWING = "reviewing", "Reviewing"
        RESOLVED = "resolved", "Resolved"
        DISMISSED = "dismissed", "Dismissed"

    review = models.ForeignKey("offers.Rating", null=True, blank=True, on_delete=models.SET_NULL)
    conversation = models.ForeignKey("offers.Offer", null=True, blank=True, on_delete=models.SET_NULL)
    reporter = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reports_made")
    listing = models.ForeignKey(Listing, null=True, blank=True, on_delete=models.SET_NULL, related_name="reports")
    reported_user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="reports_received"
    )
    reason = models.CharField(max_length=20, choices=Reason.choices)
    details = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN)
    resolution_note = models.CharField(max_length=255, blank=True)
    handled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="reports_handled"
    )
    created_at = models.DateTimeField(default=timezone.now)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        target = self.listing or self.reported_user
        return f"{self.get_reason_display()}: {target}"


class Dispute(models.Model):
    class Reason(models.TextChoices):
        MISSED = "missed_meetup", "Missed meetup"
        NOT_AS_DESCRIBED = "not_as_described", "Item not as described"
        PAYMENT = "payment", "Payment problem"
        UNSAFE = "unsafe", "Felt unsafe"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        RESOLVED = "resolved", "Resolved"
        DISMISSED = "dismissed", "Dismissed"

    meetup = models.ForeignKey(Meetup, on_delete=models.CASCADE, related_name="disputes")
    raised_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="disputes_raised")
    reason = models.CharField(max_length=20, choices=Reason.choices)
    details = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN)
    resolution_note = models.CharField(max_length=255, blank=True)
    handled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="disputes_handled"
    )
    created_at = models.DateTimeField(default=timezone.now)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.get_reason_display()}: {self.meetup.offer.listing}"


class AuditLog(models.Model):
    class Category(models.TextChoices):
        STAFF = "staff", "Staff decision"
        STUDENT = "student", "Student activity"
        SECURITY = "security", "Security"

    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    actor_email = models.CharField(max_length=254, blank=True)  # survives the account being deleted
    category = models.CharField(max_length=10, choices=Category.choices)
    action = models.CharField(max_length=60)
    target = models.CharField(max_length=150, blank=True)
    detail = models.CharField(max_length=255, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ["-created_at", "-pk"]

    def __str__(self):
        return f"{self.actor_email}: {self.action}"
