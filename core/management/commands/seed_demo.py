"""Create two demo students and their sample listings, with photos, for local development."""
import secrets
from io import BytesIO

from PIL import Image
from django.conf import settings
from django.contrib.staticfiles import finders
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import User
from listings.models import Category, Listing, ListingPhoto

STUDENTS = {
    "sam": ("ty202400001@wmsu.example", "Sam", "Demo"),
    "jo": ("hz202400002@wmsu.example", "Jo", "Demo"),
}

# seller, title, photo, category, price, type, condition, swap for, size, colour, description
LISTINGS = [
    ("jo", "Everyday ribbed tank", "tank.jpg", "Clothing", 35, "both", "used", "A crochet top, size S–M", "S–M", "Beige",
     "Gently used ribbed tank in beige. Clean and ready for a new home. Open to swapping for a top."),
    ("jo", "Crochet striped top", "crochet.jpg", "Clothing", 100, "sale", "used", "", "S", "Cream / Black",
     "Handmade crochet top with stripes. Worn twice."),
    ("sam", "White short-sleeve blazer", "white-dress.jpg", "Clothing", 150, "sale", "new", "", "M", "White",
     "Unworn, size M. Campus meetups."),
    ("sam", "Blue ruched top", "blue-dress.jpg", "Clothing", None, "trade", "used", "A mini bag, black or brown", "S", "Blue",
     "Ruched front, stretchy fabric."),
    ("jo", "Kids preloved set (4-5T)", "kids-set.jpg", "Clothing", 8, "sale", "used", "", "", "",
     "Cherry print shirt and lilac pants."),
    ("sam", "Quilted shoulder bag", "quilted-bag.jpg", "Bags", 50, "sale", "used", "", "", "",
     "Black quilted bag with chain strap."),
    ("jo", "Preloved tops bundle", "tops-bundle.jpg", "Clothing", 100, "both", "used", "a bag", "", "",
     "Assorted tops."),
    ("sam", "Crossbody bags", "crossbody-bags.jpg", "Bags", 150, "both", "used", "tops", "", "",
     "Black crossbody bags."),
]


def photo_bytes(name):
    path = finders.find("core/img/items/" + name)
    if not path:
        raise CommandError(f"Sample photo {name} is missing from core/static/core/img/items/.")
    with Image.open(path) as image:
        image = image.convert("RGB")
        if name == "white-dress.jpg":  # trim a button captured in the corner of the original
            image = image.crop((0, 0, image.width, 288))
        out = BytesIO()
        image.save(out, "JPEG", quality=95)
    return out.getvalue()


class Command(BaseCommand):
    help = "Add demo students and sample listings with photos. Local development only."

    def add_arguments(self, parser):
        parser.add_argument("--password", help="Password for new demo students (random if left out).")

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("Demo data is for local development only (DEBUG is off).")
        password = options["password"] or "Demo!" + secrets.token_urlsafe(8)
        people, created = {}, []
        for key, (email, first, last) in STUDENTS.items():
            person = User.objects.filter(email=email).first()
            if person and person.username != key + "-demo":
                raise CommandError("Demo email already belongs to another account.")
            if not person:
                person = User.objects.filter(username=key + "-demo", email=key + ".demo@wmsu.edu.ph").first()
                if person:
                    person.email = email
                    person.save(update_fields=["email"])
            if not person:
                person = User.objects.create_user(
                    username=key + "-demo", email=email, password=password, first_name=first, last_name=last,
                    verification_status=User.Verification.VERIFIED)
                created.append(email)
            people[key] = person

        added = 0
        for seller, title, photo, category, price, kind, condition, wants, size, color, description in LISTINGS:
            if Listing.objects.filter(seller=people[seller], title=title).exists():
                continue
            listing = Listing.objects.create(
                seller=people[seller], title=title, category=Category.objects.get_or_create(slug=category.lower(), defaults={"name": category})[0], price=price,
                listing_type=kind, condition=condition, trade_for=wants, size=size, color=color,
                description=description)
            image = ListingPhoto(listing=listing, is_cover=True)
            image.image.save(photo, ContentFile(photo_bytes(photo)))
            added += 1

        self.stdout.write(f"Added {added} listings.")
        if created:
            self.stdout.write(f"Demo students: {', '.join(created)}")
            self.stdout.write(f"Password: {password}")
        else:
            self.stdout.write("Demo students already exist, so their passwords are unchanged.")
