"""Offline, aggregate evaluation. Never export student listing text or account details."""
import csv
import json
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from core.category_suggestions import category_model
from listings.models import Listing


class Command(BaseCommand):
    help = "Compare the bundled category model with sample campus titles and local listing labels."

    def handle(self, **options):
        bundle = category_model()
        model = bundle["pipeline"]
        aliases = {"books-reviewers": "books", "gadgets-electronics": "gadgets",
                   "calculators-school-supplies": "school-supplies"}

        def evaluate(rows):
            supported = correct = shown = accepted = skipped = 0
            seen = set()
            for title, detail, category in rows:
                key = " ".join(title.lower().split())
                if key in seen:
                    continue
                seen.add(key)
                label = aliases.get(category, category)
                if label not in model.classes_:
                    skipped += 1
                    continue
                scores = model.predict_proba([f"{title} {title} {detail[:400]}"])[0]
                choice = scores.argmax()
                hit = int(model.classes_[choice] == label)
                supported += 1
                correct += hit
                if scores[choice] >= 0.5:
                    shown += 1
                    accepted += hit
            return dict(supported=supported, outside_scope=skipped, top_choice_correct=correct,
                        suggestions=shown, suggestions_correct=accepted)

        with (Path(settings.BASE_DIR) / "ml" / "campus_examples.csv").open(encoding="utf8") as source:
            examples = evaluate((row["title"], "", row["category"]) for row in csv.DictReader(source))
        local = evaluate(Listing.objects.filter(status="active").values_list("title", "description", "category__slug"))
        self.stdout.write(json.dumps(dict(version=bundle["version"], campus_examples=examples, local=local), indent=2))
