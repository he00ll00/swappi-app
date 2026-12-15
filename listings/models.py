from django.conf import settings
from django.db import models
from django.utils import timezone


class Category(models.Model):
    name = models.CharField(max_length=60, unique=True)
    slug = models.SlugField(max_length=60, unique=True)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "name"]
        verbose_name_plural = "categories"

    def __str__(self):
        return self.name


class Listing(models.Model):
    class Condition(models.TextChoices):
        NEW = "new", "New"
        WORN_ONCE = "worn_once", "Worn once or twice"
        USED = "used", "Used, no damage"
        DAMAGED = "damaged", "Has minor damage"

    CONDITION_HELP = {
        "new": "Never used or worn.",
        "worn_once": "Used once or twice. No stains, tears or marks.",
        "used": "Used many times. Normal wear, nothing torn, stained or broken.",
        "damaged": "Has a flaw. The seller must describe it.",
    }

    class ListingType(models.TextChoices):
        SALE = "sale", "For sale"
        TRADE = "trade", "For trade"
        BOTH = "both", "Sale or trade"

    class Status(models.TextChoices):
        EXPIRED = "expired", "Expired"
        DRAFT = "draft", "Draft"
        ACTIVE = "active", "Active"
        RESERVED = "reserved", "Reserved"
        SOLD = "sold", "Sold / traded"
        REMOVED = "removed", "Removed"

    MEETUP_SPOTS = [
        ("WMSU Main Gate", "WMSU Main Gate"),
        ("University Library", "University Library"),
        ("Campus Canteen", "Campus Canteen"),
        ("Covered Court", "Covered Court"),
        ("Other public campus spot", "Other public campus spot"),
    ]

    seller = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="listings")
    title = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="listings")
    condition = models.CharField(max_length=10, choices=Condition.choices, default=Condition.USED)
    damage_note = models.CharField(max_length=150, blank=True)
    video = models.FileField(upload_to="listings/", blank=True)
    listing_type = models.CharField(max_length=10, choices=ListingType.choices, default=ListingType.SALE)
    price = models.DecimalField(max_digits=9, decimal_places=2, null=True, blank=True)
    size = models.CharField(max_length=30, blank=True)
    color = models.CharField(max_length=30, blank=True)
    trade_for = models.CharField("Open to swapping for", max_length=150, blank=True)
    meetup_spot = models.CharField(max_length=60, choices=MEETUP_SPOTS, default="WMSU Main Gate")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE)
    view_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status", "-created_at"])]

    def __str__(self):
        return self.title

    @property
    def cover_photo(self):
        photos = list(self.photos.all())
        for p in photos:
            if p.is_cover:
                return p
        return photos[0] if photos else None

    @property
    def is_for_sale(self):
        return self.listing_type in (self.ListingType.SALE, self.ListingType.BOTH)

    @property
    def is_for_trade(self):
        return self.listing_type in (self.ListingType.TRADE, self.ListingType.BOTH)

    @property
    def condition_label(self):
        return self.get_condition_display()


class CategoryPrediction(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    title = models.CharField(max_length=60)
    description = models.CharField(max_length=400, blank=True)
    version = models.CharField(max_length=60)
    suggested_category = models.SlugField(max_length=60, blank=True)
    final_category = models.SlugField(max_length=60, blank=True)
    listing = models.OneToOneField(Listing, null=True, blank=True, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)


class ListingPhoto(models.Model):
    listing = models.ForeignKey(Listing, on_delete=models.CASCADE, related_name="photos")
    image = models.ImageField(upload_to="listings/")
    is_cover = models.BooleanField(default=False)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["-is_cover", "position", "id"]

    def __str__(self):
        return f"Photo of {self.listing}"


class SavedItem(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="saved_items")
    listing = models.ForeignKey(Listing, on_delete=models.CASCADE, related_name="saves")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["user", "listing"], name="unique_saved_item")]


class WishlistItem(models.Model):
    """Something a student wants. Drives trade matches and recommendations."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="wishlist")
    title = models.CharField(max_length=80, help_text="e.g. 'Tops', 'Scientific calculator'")
    category = models.ForeignKey(Category, null=True, blank=True, on_delete=models.SET_NULL)
    keywords = models.CharField(max_length=200, blank=True, help_text="Comma-separated, e.g. top, blouse, tank")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title


class ListingView(models.Model):
    """One row each time a signed-in student opens a listing (used for recommendations)."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="listing_views")
    listing = models.ForeignKey(Listing, on_delete=models.CASCADE, related_name="views")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at"]
