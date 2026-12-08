from django.db import migrations, models

# "Like new" and "Good" never said whether an item was used, so both become the
# cautious "Used, no damage". Nothing is upgraded to "Worn once or twice".
FORWARD = {"like_new": "used", "good": "used", "fair": "damaged"}


def to_specific(apps, schema_editor):
    Listing = apps.get_model("listings", "Listing")
    for old, new in FORWARD.items():
        extra = {"damage_note": "Seller has not described the damage yet."} if new == "damaged" else {}
        Listing.objects.filter(condition=old).update(condition=new, **extra)


def to_vague(apps, schema_editor):
    Listing = apps.get_model("listings", "Listing")
    for new, old in {"worn_once": "like_new", "used": "good", "damaged": "fair"}.items():
        Listing.objects.filter(condition=new).update(condition=old)


class Migration(migrations.Migration):
    dependencies = [("listings", "0002_default_categories")]

    operations = [
        migrations.AddField("listing", "damage_note", models.CharField(blank=True, max_length=150)),
        migrations.AddField("listing", "video", models.FileField(blank=True, upload_to="listings/")),
        migrations.AlterField("listing", "condition", models.CharField(
            choices=[("new", "New"), ("worn_once", "Worn once or twice"), ("used", "Used, no damage"),
                     ("damaged", "Has minor damage")], default="used", max_length=10)),
        migrations.RunPython(to_specific, to_vague),
    ]
