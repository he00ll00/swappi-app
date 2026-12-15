"""Install the bundled sample shops in the isolated local presentation database."""
from pathlib import Path
from shutil import copytree

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import User
from listings.models import Category, Listing


class Command(BaseCommand):
    help = "Initialize the local presentation copy once."

    @transaction.atomic
    def handle(self, **options):
        root = settings.BASE_DIR
        destination = root / ".sample-data"
        if (not settings.DEBUG or Path(settings.DATABASES["default"]["NAME"]) != destination / "db.sqlite3"
                or settings.MEDIA_ROOT != destination / "media"):
            raise CommandError("Use Start-Swappi.bat for the isolated local demo.")
        if User.objects.exists() or Listing.objects.exists():
            self.stdout.write("Using your existing presentation database.")
            return
        # The local catalog uses different IDs and slugs from the migration defaults.
        Category.objects.all().delete()
        call_command("loaddata", str(root / "demo" / "sample.json"))
        for user in User.objects.filter(verification_status="verified"):
            user.set_password("SwappiDemo!26")
            user.save(update_fields=["password"])
        copytree(root / "demo" / "uploads", settings.MEDIA_ROOT, dirs_exist_ok=True)
        self.stdout.write("Demo shops and photos ready.")
