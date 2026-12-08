# Listing category suggestions

The bundled scikit-learn pipeline runs locally. The listing form sends its title and description to Django when a verified student clicks **Suggest a category**. The student can choose any available category. Django records the model version, inputs and suggestion. Publishing with the same text records the final category for that prediction.

## Training

Download the [Bright Data Amazon product sample at the training revision](https://raw.githubusercontent.com/luminati-io/eCommerce-dataset-samples/cd53491589efd27b653cb079b35e1065c1d6840e/amazon-products.csv) and the [OpenStax book catalog response](https://openstax.org/apps/cms/api/v2/pages/?type=books.Book&fields=description&limit=200). With project requirements installed, run the following from the project root using the paths to those downloads.

```shell
python ml/train.py amazon-products.csv books.json
```

The trainer maps catalog categories to six Swappi labels, removes repeated Amazon parent IDs and normalized titles, and creates a stratified 80/20 split with seed 42. It fits TF-IDF and logistic regression on the training partition. The saved evaluation lists per-class precision, recall, F1 and sample counts on the held-out partition before applying the suggestion threshold. Book descriptions come from a different catalog than the product descriptions, and student listing language can differ from both. The OpenStax catalog may change over time.

The first version supports books, clothing, shoes, dorm/home, gadgets and school supplies. Bags, uniforms and miscellaneous items can be selected manually. The deployed form offers a suggestion when the highest class probability reaches 0.50 and that category exists in the database. An item outside these six groups can still receive an incorrect suggestion. Student corrections are stored for future evaluation.
