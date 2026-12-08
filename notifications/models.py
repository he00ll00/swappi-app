from django.conf import settings
from django.db import models
from django.utils import timezone


class Notification(models.Model):
    class Kind(models.TextChoices):
        OFFER = "offer", "Offer"
        MEETUP = "meetup", "Meetup"
        MATCH = "match", "Trade match"
        VERIFICATION = "verification", "Verification"
        RATING = "rating", "Rating"
        SYSTEM = "system", "System"

    OFFER_KINDS = [Kind.OFFER, Kind.MEETUP, Kind.MATCH]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    kind = models.CharField(max_length=15, choices=Kind.choices, default=Kind.SYSTEM)
    title = models.CharField(max_length=120)
    body = models.CharField(max_length=255, blank=True)
    url = models.CharField(max_length=255, blank=True)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user}: {self.title}"
