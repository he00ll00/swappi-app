# Swappi

Swappi is a Django-based prototype for discovering, creating, and swapping campus listings.

## Local setup

From the project directory in PowerShell:

```powershell
py -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

Open `http://127.0.0.1:8000/`. The project uses SQLite by default; `db.sqlite3` is local and is not committed.

Students sign in at `/login/`. Staff sign in at `/staff/login/` and can review verification requests, listing reports, and meetup disputes. On a fresh database, run `python manage.py createsuperuser` to create a staff account, students can register at `/register/`.

New students confirm their WMSU email before uploading a COR. Already-approved students keep marketplace access. Open verification links while signed into the matching student account. Local development keeps a stable signing key in the Git-ignored `.env.django-key` file unless you supply `DJANGO_SECRET_KEY`.

To send from the configured Gmail account, set `SWAPPI_SMTP_PASSWORD` or paste just its Google app password into the Git-ignored `.env.gmail` file beside `manage.py`. Restart Django. With no app password the default Gmail setup prints mail to the terminal. For another SMTP provider, set `SWAPPI_SMTP_HOST`, `SWAPPI_SMTP_USER`, `SWAPPI_SMTP_PASSWORD`, and `SWAPPI_FROM_EMAIL`. SMTP uses STARTTLS on port 587 unless `SWAPPI_SMTP_PORT` overrides the port.

Students can open My shop from the profile menu or visit a seller from an item. Published listings, saves, offers, reports, completed exchanges, and ratings use SQLite. Unpublished drafts are local to the signed-in student and browser. Listing and swap photos are stored under media/.

## Sample data

After `python manage.py migrate`, add two demo students and eight listings with photos:

```powershell
python manage.py seed_demo
```

It prints the demo password once. To choose your own, add `--password "..."`. For a staff account run `python manage.py createsuperuser`.

## Trading and account policies

Both students can cancel an accepted meetup before handover with a reason. The reserved items return to active listings and competing offers become available again. Pending offers on an edited listing require confirmation by the other participant. Removing a listing closes open offers, including swaps involving that listing. Students can propose a time and campus location. Only the other student can confirm. An existing confirmed schedule stays in effect until a replacement is agreed.

Staff can verify a handover, request another photo or flag it. Three completed exchanges between the same pair within seven days trigger a flag for staff review. A flag temporarily excludes the trade from public reviews and scores. It does not establish fraud. Dispute decisions can cancel a meetup, verify a completed trade with evidence or reverse a completed exchange and relist returned items. Only use reversal once the items have been returned. Closed competing offers remain closed.

Reviews are final. Both reviews publish together or when the 14-day window ends. Scores use the latest public rating per reviewer. The marketplace hides reviews that staff remove. Existing completed trades without a recorded completion timestamp use the offer update time for the deadline.

Students can report chat and reviews. Blocking stops new messages and offers between the two students and removes follows. Use the meetup cancellation control separately for existing arrangements. The staff Students & appeals page handles suspensions, indefinite restrictions, access restoration, COR requests and appeals. Two confirmed no-shows trigger a seven-day suspension. Restrictions and deactivation close outstanding offers. Deactivation retains account and transaction records.

Staff can set the next semester date on COR approval. Without an explicit date, enrollment lasts 180 days from approval or the first maintenance check for existing verified students. Idle listings expire after 90 days without edits, except while participating in open trades. Renew them in My listings. Adjust the defaults in swappi/settings.py.

Authenticated requests trigger maintenance at most once every five minutes per cache instance. For reliable timing during quiet periods, schedule the following command every five minutes in your deployment environment. Confirmed meetups receive one in-app reminder within 24 hours before the agreed time.

```powershell
python manage.py maintain_market
```

Keep handovers and enrollment documents outside any publicly served media routes when deploying. If the sender password is disclosed, revoke it in the Google account, replace the local secret and restart the Django service.

## Run the December 15 presentation copy on Windows

Install standard 64-bit Python 3.14 with the Python launcher. Extract the ZIP to a short, writable local path. Put the separate private key in your Downloads folder. Double-click Start-Swappi.bat and keep its window open. The offline bundle includes Windows x64 wheels. A GitHub clone needs internet on first setup.

Open http://127.0.0.1:8000/login/ for students or http://127.0.0.1:8000/staff/login/ for staff. Existing account passwords work. The demo uses an independent database and uploads under .demo-data and keeps subsequent changes. Run Start-Swappi.bat again to resume. For a fresh demo, extract a new copy to a different folder.

The authenticated snapshot contains private records and media. Never share the key publicly, commit it or project it on screen. Use a trusted computer and keep the extracted data private. Django signs sessions with a fresh local secret. Without a separately configured email sender, verification and reset links are printed in the server window. No external email is required to sign in with verified accounts.
