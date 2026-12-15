# Listing category suggestions

The bundled scikit-learn pipeline runs locally. The listing form sends its title and description to Django when a verified student clicks **Suggest a category**. The student can choose any available category. Django records the model version, inputs and suggestion. Publishing with the same text records the final category for that prediction.

## Training

Download the [Bright Data Amazon product sample at the training revision](https://raw.githubusercontent.com/luminati-io/eCommerce-dataset-samples/cd53491589efd27b653cb079b35e1065c1d6840e/amazon-products.csv) and the [OpenStax book catalog response](https://openstax.org/apps/cms/api/v2/pages/?type=books.Book&fields=description&limit=200). With project requirements installed, run the following from the project root using the paths to those downloads.

```shell
python ml/train.py amazon-products.csv books.json
```

The trainer maps catalog categories to six Swappi labels, removes repeated Amazon parent IDs and normalized titles, and creates a stratified 80/20 split with seed 42. It fits TF-IDF and logistic regression on the training partition. The saved evaluation lists per-class precision, recall, F1 and sample counts on the held-out partition before applying the suggestion threshold. Book descriptions come from a different catalog than the product descriptions, and student listing language can differ from both. The OpenStax catalog may change over time.

The first version supports books, clothing, shoes, dorm/home, gadgets and school supplies. Bags, uniforms and miscellaneous items can be selected manually. The deployed form offers a suggestion when the highest class probability reaches 0.50 and that category exists in the database. An item outside these six groups can still receive an incorrect suggestion. Student corrections are stored for future evaluation.

## Campus evaluation

Run `python manage.py evaluate_market` to check the current classifier on 36 manually written, balanced campus examples and on local active listings. The command only prints aggregate counts. It de-duplicates titles and excludes unsupported categories from the accuracy denominator. The sample file is an evaluation dataset. Keep it separate from training.

The bundled category-v1-e82af60616 classifier trained on 470 catalog examples and scored 94.1% top-choice accuracy and 0.925 macro F1 across 118 held-out catalog examples. In the campus sample its top choice matched 25 of 36 labels (69.4%). At the existing 0.50 confidence threshold it suggested a category for 12 of 36 titles (33.3% coverage), with 11 correct suggestions (91.7% of suggestions). The remaining titles require manual selection. In a local snapshot, 10 of 18 supported listings matched the top choice. Only two cleared the threshold, both correct. One listing was outside the six classes. Local counts change as listings change.

These small examples cannot establish campus-wide accuracy. The local labels are student selections and may themselves reflect suggestions. Collect independently checked campus examples across terms, retain a separate holdout, and measure coverage as well as accuracy before deploying a new model. The local evaluation does not send student data anywhere or overwrite the trained model.

Discover uses keyword overlap in the requested swap and available items. It prioritizes reciprocal matches, removes duplicate product picks and varies ties. With no eligible swap pair, it rotates available listings. This logic is independent of the category classifier. Recommendation quality needs separate user feedback, such as the rate of suggested pairs that lead to accepted trades.
