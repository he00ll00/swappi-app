from functools import lru_cache
from pathlib import Path

import joblib
from django import forms
from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.http import require_POST

from listings.models import Category, CategoryPrediction
from .views import student_required


class SuggestionForm(forms.Form):
    title = forms.CharField(min_length=3, max_length=60)
    description = forms.CharField(required=False, max_length=400)


@lru_cache(maxsize=1)
def category_model():
    return joblib.load(Path(settings.BASE_DIR) / "ml" / "category.joblib")


@student_required
@require_POST
def suggest(request):
    form = SuggestionForm(request.POST)
    if not form.is_valid():
        return JsonResponse({"error": next(iter(form.errors.values()))[0]}, status=400)
    title = form.cleaned_data["title"]
    description = form.cleaned_data["description"]
    bundle = category_model()
    model = bundle["pipeline"]
    probabilities = model.predict_proba([f"{title} {title} {description}"])[0]
    best = probabilities.argmax()
    category = None
    if probabilities[best] >= 0.50:
        label = model.classes_[best]
        aliases = {"books": "books-reviewers", "gadgets": "gadgets-electronics",
                   "school-supplies": "calculators-school-supplies"}
        category = Category.objects.filter(slug__in=[label, aliases.get(label, label)]).first()
    prediction = CategoryPrediction.objects.create(
        user=request.user, title=title, description=description, version=bundle["version"],
        suggested_category=category.slug if category else "")
    return JsonResponse({"prediction": prediction.pk, "category": category.pk if category else None,
                         "name": category.name if category else ""})
