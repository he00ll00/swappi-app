# Swappi

Swappi is a Django-based prototype for discovering, creating, and swapping campus listings.

## Local setup

From the project directory in PowerShell:

```powershell
py -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
$env:DJANGO_SECRET_KEY = (python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())")
python manage.py migrate
python manage.py runserver
```

Open `http://127.0.0.1:8000/`. The project uses SQLite by default; `db.sqlite3` is local and is not committed.

Students sign in at `/login/`. Staff sign in at `/staff/login/` and can review verification requests, listing reports, and meetup disputes. On a fresh database, run `python manage.py createsuperuser` to create a staff account, then use `/admin/` to create student accounts.

Students can open My shop from the profile menu or visit a seller from an item. Published listings, saves, offers, reports, completed exchanges, and ratings use SQLite. Unpublished drafts are local to the signed-in student and browser. Listing and swap photos are stored under media/.

## Sample data

After `python manage.py migrate`, add two demo students and eight listings with photos:

```powershell
python manage.py seed_demo
```

It prints the demo password once. To choose your own, add `--password "..."`. For a staff account run `python manage.py createsuperuser`.
