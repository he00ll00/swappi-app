from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models import Count, Q
from django.utils import timezone


class User(AbstractUser):
    """A Swappi account. Students sign in with their WMSU email address."""

    class Verification(models.TextChoices):
        UNVERIFIED = "unverified", "Not submitted"
        PENDING = "pending", "Pending review"
        NEEDS_INFO = "needs_info", "Needs more info"
        VERIFIED = "verified", "Verified"
        REJECTED = "rejected", "Rejected"

    email = models.EmailField("WMSU email", unique=True)
    student_id = models.CharField(max_length=20, unique=True, null=True, blank=True)
    college = models.CharField(max_length=120, blank=True)
    course = models.CharField(max_length=120, blank=True)
    year_level = models.PositiveSmallIntegerField(null=True, blank=True)
    bio = models.CharField(max_length=280, blank=True)
    avatar = models.ImageField(upload_to="avatars/", blank=True)
    verification_status = models.CharField(
        max_length=20, choices=Verification.choices, default=Verification.UNVERIFIED
    )

    renewal_due = models.DateField(null=True, blank=True)
    restricted_until = models.DateTimeField(null=True, blank=True)
    banned = models.BooleanField(default=False)
    restriction_note = models.CharField(max_length=255, blank=True)
    appeal = models.CharField(max_length=500, blank=True)
    no_shows = models.PositiveIntegerField(default=0)
    blocked = models.ManyToManyField("self", symmetrical=False, blank=True, related_name="blocked_by")

    @property
    def restricted(self):
        return self.banned or bool(self.restricted_until and self.restricted_until > timezone.now())

    email_confirmed = models.BooleanField(default=False, editable=False)
    last_seen = models.DateTimeField(null=True, blank=True, editable=False)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["username"]

    class Meta:
        ordering = ["first_name", "last_name"]

    def __str__(self):
        return self.display_name

    @property
    def display_name(self):
        """'Sam A.' style name, as shown in the designs."""
        if self.first_name:
            initial = f" {self.last_name[:1]}." if self.last_name else ""
            return f"{self.first_name}{initial}"
        return self.username

    @property
    def initial(self):
        """Use the first available letter from the name, then the username."""
        for name in (self.first_name, self.last_name, self.username):
            for letter in name:
                if letter.isalpha():
                    return letter.upper()[:1]
        return "?"

    @property
    def avatar_url(self):
        if self.avatar and self.avatar.storage.exists(self.avatar.name):
            return self.avatar.url
        return ""

    @property
    def is_online(self):
        from .presence import ONLINE_WINDOW

        return bool(self.last_seen) and timezone.now() - self.last_seen < ONLINE_WINDOW

    @property
    def presence_label(self):
        if self.is_online:
            return "Online"
        if not self.last_seen:
            return "Offline"
        minutes = int((timezone.now() - self.last_seen).total_seconds() // 60)
        if minutes < 60:
            return f"Active {minutes} min ago"
        if minutes < 24 * 60:
            return f"Active {minutes // 60} h ago"
        return f"Active {minutes // (24 * 60)} d ago"

    @property
    def is_verified(self):
        return self.verification_status == self.Verification.VERIFIED

    def rating_summary(self):
        """One vote per student (their latest), so repeat trades between friends cannot pad a score."""
        latest = {}
        for rater, stars in self.ratings_received.public().order_by("created_at", "pk").values_list("rater_id", "stars"):
            latest[rater] = stars
        return {"avg": round(sum(latest.values()) / len(latest), 1) if latest else 0, "count": len(latest)}

    def trading_partners_count(self):
        from offers.models import Offer

        pairs = Offer.objects.filter(
            Q(buyer=self) | Q(listing__seller=self), status=Offer.Status.COMPLETED
        ).values_list("buyer_id", "listing__seller_id")
        return len({seller if buyer == self.pk else buyer for buyer, seller in pairs})

    def completed_trades_count(self):
        from offers.models import Offer

        return Offer.objects.filter(
            Q(buyer=self) | Q(listing__seller=self), status=Offer.Status.COMPLETED
        ).count()


class VerificationRequest(models.Model):
    """A student's proof of current enrollment, reviewed by staff."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        NEEDS_INFO = "needs_info", "Needs info"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="verification_requests")
    student_id = models.CharField(max_length=20)
    enrollment_proof = models.ImageField(
        upload_to="verification/", help_text="Photo of your Certificate of Registration (COR) or school ID."
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    admin_note = models.CharField(max_length=255, blank=True)
    reviewed_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name="verifications_reviewed"
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"Verification for {self.user} ({self.get_status_display()})"

    @property
    def reason_label(self):
        if self.status == self.Status.NEEDS_INFO:
            return self.admin_note or "Additional information requested"
        if self.status == self.Status.PENDING:
            return "Enrollment review pending"
        return self.admin_note or self.get_status_display()


class Follow(models.Model):
    follower = models.ForeignKey(User, on_delete=models.CASCADE, related_name="following_links")
    shop = models.ForeignKey(User, on_delete=models.CASCADE, related_name="follower_links")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["follower", "shop"], name="unique_shop_follow"),
            models.CheckConstraint(condition=~Q(follower=models.F("shop")), name="no_self_follow"),
        ]
