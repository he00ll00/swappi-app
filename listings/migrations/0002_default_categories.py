from django.db import migrations
from django.utils.text import slugify


def seed_categories(apps, schema_editor):
    category = apps.get_model("listings", "Category")
    if category.objects.exists():
        return
    for name in ("Clothing", "Books", "Uniforms", "Gadgets", "School supplies", "Other"):
        category.objects.get_or_create(slug=slugify(name), defaults={"name": name})


class Migration(migrations.Migration):
    dependencies = [("listings", "0001_initial")]
    operations = [migrations.RunPython(seed_categories, migrations.RunPython.noop)]
