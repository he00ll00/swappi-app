"""Train from the Bright Data Amazon CSV and OpenStax books JSON (see README)."""
import argparse
import csv
import hashlib
import html
import json
import re
from pathlib import Path

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline


def amazon_label(path):
    if not path:
        return None
    if path[0] == "Clothing, Shoes & Jewelry":
        if any("uniform" in part.lower() for part in path):
            return None
        if "Shoes" in path:
            return "shoes"
        if "Clothing" in path:
            return "clothing"
    return {"Home & Kitchen": "dorm-home", "Electronics": "gadgets",
            "Cell Phones & Accessories": "gadgets", "Office Products": "school-supplies"}.get(path[0])


def train(products, books):
    csv.field_size_limit(5000000)
    rows = []
    parents = set()
    with products.open(encoding="utf-8-sig", newline="") as source:
        for item in csv.DictReader(source):
            label = amazon_label(json.loads(item["categories"] or "[]"))
            parent = item["parent_asin"] or item["asin"]
            if label and parent not in parents:
                rows.append((item["title"], item["description"], label))
                parents.add(parent)
    catalog = json.loads(books.read_text(encoding="utf-8-sig"))
    for book in catalog if isinstance(catalog, list) else catalog["items"]:
        rows.append((book["title"], book.get("description") or "", "books"))
    texts, labels, seen = [], [], set()
    for title, description, label in rows:
        key = " ".join(re.findall(r"\w+", title.casefold()))
        if not key or key in seen:
            continue
        seen.add(key)
        description = html.unescape(re.sub("<[^>]+>", " ", description or ""))
        texts.append(f"{title} {title} {description[:400]}")
        labels.append(label)
    train_x, test_x, train_y, test_y = train_test_split(
        texts, labels, stratify=labels, test_size=0.2, random_state=42)
    model = make_pipeline(TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, stop_words="english"),
                          LogisticRegression(C=8, class_weight="balanced", max_iter=1000))
    model.fit(train_x, train_y)
    version = "category-v1-" + hashlib.sha256(json.dumps([texts, labels]).encode()).hexdigest()[:10]
    directory = Path(__file__).parent
    joblib.dump({"version": version, "pipeline": model}, directory / "category.joblib", compress=3)
    report = classification_report(test_y, model.predict(test_x), output_dict=True, zero_division=0)
    (directory / "evaluation.json").write_text(json.dumps({
        "version": version, "training": len(train_y), "test": len(test_y), "report": report
    }, indent=2), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("products", type=Path)
    parser.add_argument("books", type=Path)
    args = parser.parse_args()
    train(args.products, args.books)
