from io import BytesIO, StringIO
from pathlib import Path
from urllib.parse import urlsplit
from django.core import mail
from django.core.cache import cache
from unittest.mock import patch
from tempfile import TemporaryDirectory

from PIL import Image
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, Client, RequestFactory, override_settings

from accounts.models import User
from listings.models import Category, Listing
from offers.models import Offer, Rating
from swappi.media import serve_media


class StudentShopTests(TestCase):
    def setUp(self):
        self.seller = User.objects.create(verification_status="verified", username="sam", email="sam@example.test")
        self.buyer = User.objects.create(verification_status="verified", username="mia", email="mia@example.test")
        self.sales = Client()
        self.sales.force_login(self.seller)
        self.purchases = Client()
        self.purchases.force_login(self.buyer)

    def test_published_item_becomes_completed_history_and_a_real_rating(self):
        image = BytesIO()
        Image.new("RGB", (3, 3)).save(image, "PNG")
        with TemporaryDirectory() as folder, override_settings(MEDIA_ROOT=folder):
            result = self.sales.post("/market/publish/", {
                "title": "Algebra workbook", "description": "Used once", "condition": "used",
                "category": Category.objects.get(name="Books").pk, "listing_type": "sale", "price": "250",
                "photos": SimpleUploadedFile("book.png", image.getvalue(), content_type="image/png"),
            })
            self.assertEqual(result.status_code, 200, result.content)
            pk = result.json()["id"]
            self.assertContains(self.purchases.get(f"/students/{self.seller.pk}/"), "Algebra workbook")
            self.assertContains(self.purchases.get("/discover/"), "Algebra workbook")
            result = self.purchases.post(f"/market/listings/{pk}/offer/", {"kind":"cash", "value":"200"})
            self.assertEqual(result.status_code, 200)
            offer = Offer.objects.get(listing_id=pk)
            action_url = f"/market/offers/{offer.pk}/"
            self.assertEqual(self.purchases.post(action_url, {"action":"accepted"}).status_code, 400)
            self.assertEqual(self.sales.post(action_url, {"action":"accepted"}).status_code, 200)
            code = self.purchases.get("/offers/").context["market_state"]["offers"][0]["code"]
            self.assertRegex(code, r"^\d{6}$")
            self.assertEqual(self.sales.get("/offers/").context["market_state"]["offers"][0]["code"], "")

            def handover(client, guess):
                return client.post(action_url, {"action": "completed", "code": guess,
                                                "photo": SimpleUploadedFile("h.png", image.getvalue(), content_type="image/png")})

            self.assertEqual(handover(self.purchases, code).status_code, 400)
            self.assertContains(handover(self.sales, "000000" if code != "000000" else "111111"), "does not match", status_code=400)
            self.assertFalse(Rating.objects.exists())
            self.assertEqual(self.purchases.post(action_url, {"action":"rate","stars":"5","comment":"Too early"}).status_code, 400)
            self.assertEqual(self.sales.post(action_url, {"action":"completed", "code": code}).status_code, 400)
            self.assertEqual(handover(self.sales, code).status_code, 200)
            proof_url = action_url + "handover/"
            for student in (self.sales, self.purchases):
                self.assertEqual(student.get(proof_url).status_code, 404)
                self.assertNotContains(student.get("/offers/"), proof_url)
                self.assertEqual(student.get("/staff/handovers/").status_code, 302)
            staff = Client()
            staff.force_login(User.objects.create(username="staff", email="staff@example.test", is_staff=True))
            self.assertContains(staff.get("/staff/handovers/"), proof_url)
            proof = staff.get(proof_url)
            self.assertEqual(proof.status_code, 200)
            self.assertEqual(b"".join(proof.streaming_content), image.getvalue())
            proof.close()
            stranger = Client()
            stranger.force_login(User.objects.create(username="jo", email="jo@example.test", verification_status="verified"))
            self.assertEqual(stranger.get(f"/market/offers/{offer.pk}/handover/").status_code, 404)
            self.assertEqual(self.purchases.post(action_url, {"action": "problem", "reason": "not_as_described"}).status_code, 200)
            self.assertEqual(self.purchases.post(action_url, {"action": "problem", "reason": "other"}).status_code, 400)
            self.assertEqual(Listing.objects.get(pk=pk).status, "sold")
            self.assertContains(self.purchases.post(action_url, {"action":"rate","stars":"5"}), "comment", status_code=400)
            review = {"action": "rate", "stars": "5", "comment": "Great seller"}
            invalid = SimpleUploadedFile("bad.png", b"invalid", content_type="image/png")
            self.assertEqual(self.purchases.post(action_url, {**review, "review_photo": invalid}).status_code, 400)
            upload = SimpleUploadedFile("item.png", image.getvalue(), content_type="image/png")
            self.assertEqual(self.purchases.post(action_url, {**review, "review_photo": upload}).status_code, 200)
            photo_url = Rating.objects.get().photo.url
            retry = self.purchases.post(action_url, {**review, "stars": "4", "comment": "Item as described"})
            self.assertContains(retry, "already reviewed", status_code=400)
            self.assertEqual(Rating.objects.get().stars, 5)
            self.assertNotContains(self.sales.get("/offers/"), photo_url)
            self.assertNotContains(self.sales.get("/profile/"), "Great seller")
            self.assertEqual(self.sales.post(action_url, {**review, "comment": "Great buyer"}).status_code, 200)
            page = self.purchases.get(f"/students/{self.seller.pk}/")
            self.assertContains(page, "Algebra workbook")
            self.assertContains(page, "No active listings yet")
            self.assertContains(page, "5 / 5")
            self.assertContains(page, "Great seller")
            self.assertContains(page, "For Algebra workbook")
            self.assertContains(page, photo_url)
            product = self.purchases.get(f"/listings/{pk}/")
            self.assertContains(product, photo_url)
            self.assertContains(product, f'href="/students/{self.seller.pk}/"')
            self.assertContains(self.sales.get("/offers/"), photo_url)
            self.assertEqual(self.purchases.post(action_url, {**review, "remove_photo": "1"}).status_code, 400)
            self.assertEqual(Rating.objects.get(rater=self.buyer).photo.url, photo_url)
            self.assertEqual(Rating.objects.count(), 2)

    def test_handover_closes_competing_offers_and_reviews_are_per_student(self):
        from core.market import offer_rows
        from accounts.models import Follow

        other = User.objects.create(username="other", email="other@example.test", verification_status="verified")
        Follow.objects.create(follower=other, shop=self.seller)
        category = Category.objects.get(name="Books")
        book = Listing.objects.create(seller=self.seller, title="Book", category=category)
        pen = Listing.objects.create(seller=self.buyer, title="Pen", category=category)
        pad = Listing.objects.create(seller=other, title="Pad", category=category)
        deal = Offer.objects.create(listing=book, buyer=self.buyer, offer_type="swap", offered_listing=pen)
        rival = Offer.objects.create(listing=book, buyer=other, offer_type="cash", amount=10)
        swap = Offer.objects.create(listing=pad, buyer=self.buyer, offer_type="swap", offered_listing=pen, status="countered")
        unrelated = Offer.objects.create(listing=pad, buyer=self.seller, offer_type="cash", amount=15)
        url = f"/market/offers/{deal.pk}/"

        def row(user, offer=deal):
            return next(r for r in offer_rows(user) if r["id"] == str(offer.pk))

        self.assertEqual(row(self.buyer)["trader"]["followers"], 1)
        self.assertContains(self.purchases.get(f"/listings/{book.pk}/"), "<dt>Followers</dt><dd>1</dd>")
        self.assertEqual(self.sales.post(url, {"action": "accepted"}).status_code, 200)
        self.assertEqual(row(self.seller)["section"], "received")
        self.assertEqual(row(other, rival)["section"], "sent")
        self.assertFalse(other.notifications.exists())
        image = BytesIO()
        Image.new("RGB", (3, 3)).save(image, "PNG")
        with TemporaryDirectory() as folder, override_settings(MEDIA_ROOT=folder):
            result = self.sales.post(url, {"action": "completed", "code": deal.meetup.code,
                "photo": SimpleUploadedFile("proof.png", image.getvalue(), content_type="image/png")})
            self.assertEqual(result.status_code, 200, result.content)
            self.assertEqual(row(other, rival)["section"], "closed")
            self.assertEqual(row(other, swap)["status"], "traded")
            self.assertEqual(row(other, unrelated)["section"], "received")
            self.assertEqual(other.notifications.filter(url="/offers/#closed").count(), 2)
            self.assertTrue(self.buyer.notifications.filter(title="Trade completed").exists())
            self.assertEqual(row(self.buyer)["section"], "review")
            self.assertEqual(row(self.seller)["section"], "review")
            self.purchases.post(url, {"action": "rate", "stars": "5", "comment": "Very good"})
            self.assertEqual(row(self.buyer)["section"], "completed")
            self.assertEqual(row(self.seller)["section"], "review")

    def test_category_suggestion_can_be_overridden_on_publish(self):
        from listings.models import CategoryPrediction

        url = "/market/category-suggestion/"
        draft = {"title": "Algebra textbook", "description": "Algebra textbook"}
        self.assertEqual(self.client.post(url, draft).status_code, 302)
        result = self.sales.post(url, draft).json()
        self.assertEqual(result["category"], Category.objects.get(slug="books").pk)
        manual = Category.objects.get(slug="clothing")
        image = BytesIO()
        Image.new("RGB", (3, 3)).save(image, "PNG")
        with TemporaryDirectory() as folder, override_settings(MEDIA_ROOT=folder):
            published = self.sales.post("/market/publish/", {
                **draft, "condition": "used", "category": manual.pk, "listing_type": "sale",
                "price": "50", "prediction": result["prediction"],
                "photos": SimpleUploadedFile("cover.png", image.getvalue(), content_type="image/png"),
            })
        row = CategoryPrediction.objects.get(pk=result["prediction"])
        self.assertEqual(row.listing_id, published.json()["id"])
        self.assertEqual((row.suggested_category, row.final_category), ("books", "clothing"))
        self.assertEqual(row.listing.category_id, manual.pk)
        self.assertIsNone(self.sales.post(url, {"title": "zzzzqqqq"}).json()["category"])

    def test_received_offer_shows_the_item_and_who_is_offering(self):
        category = Category.objects.get(name="Books")
        wanted = Listing.objects.create(seller=self.seller, title="Lab gown", category=category, listing_type="both", price=100)
        given = Listing.objects.create(seller=self.buyer, title="Drawing set", category=category, listing_type="trade")
        Offer.objects.create(listing=wanted, buyer=self.buyer, offer_type="swap", offered_listing=given)
        row = self.sales.get("/offers/").context["market_state"]["offers"][0]
        self.assertEqual((row["dir"], row["value"]), ("received", "Drawing set"))
        self.assertEqual((row["trader"]["verified"], row["trader"]["ratings"], row["trader"]["exchanges"]), (True, 0, 0))
        self.assertNotIn("email", row["trader"])

    def test_damage_must_be_described_and_video_shows_on_the_product_page(self):
        image = BytesIO()
        Image.new("RGB", (3, 3)).save(image, "PNG")

        def publish(**extra):
            return self.sales.post("/market/publish/", {
                "title": "Lab gown", "description": "White gown", "condition": "damaged",
                "category": Category.objects.get(name="Books").pk, "listing_type": "sale", "price": "90",
                "photos": SimpleUploadedFile("a.png", image.getvalue(), content_type="image/png"), **extra})

        with TemporaryDirectory() as folder, override_settings(MEDIA_ROOT=folder):
            self.assertContains(publish(), "Describe the damage", status_code=400)
            fake = SimpleUploadedFile("clip.mp4", b"<html>not a video</html>")
            self.assertContains(publish(damage_note="Missing button", video=fake), "MP4", status_code=400)
            clip = SimpleUploadedFile("clip.mp4", b"\x00\x00\x00\x18ftypmp42" + b"0" * 20)
            result = publish(damage_note="Missing button", video=clip)
            self.assertEqual(result.status_code, 200, result.content)
            page = self.purchases.get(f"/listings/{result.json()['id']}/")
            for text in ("Missing button", "Has minor damage", "<video", "Shop reviews", "Make an offer"):
                self.assertContains(page, text)

    def test_only_the_seller_can_edit_and_only_while_active(self):
        book = Listing.objects.create(seller=self.seller, title="Old title", category=Category.objects.get(name="Books"), price=50)
        image = BytesIO()
        Image.new("RGB", (3, 3)).save(image, "PNG")
        url = f"/listings/{book.pk}/edit/"
        data = {"title": "New title", "category": book.category_id, "condition": "damaged",
                "listing_type": "sale", "price": "40", "description": "Torn cover"}
        with TemporaryDirectory() as folder, override_settings(MEDIA_ROOT=folder):
            self.assertEqual(self.purchases.get(url).status_code, 404)
            self.assertContains(self.sales.post(url, data), "Describe the damage")
            self.assertContains(self.sales.post(url, {**data, "damage_note": "Torn"}), "one and six photos")
            photo = SimpleUploadedFile("a.png", image.getvalue(), content_type="image/png")
            self.assertRedirects(self.sales.post(url, {**data, "damage_note": "Torn", "photos": photo}), f"/listings/{book.pk}/")
            book.refresh_from_db()
            self.assertEqual((book.title, book.damage_note, book.photos.get().is_cover), ("New title", "Torn", True))
            book.status = "reserved"
            book.save()
            self.assertEqual(self.sales.get(url).status_code, 404)

    def test_media_supports_range_requests_for_video(self):
        with TemporaryDirectory() as folder, override_settings(MEDIA_ROOT=folder):
            (Path(folder) / "listings").mkdir()
            (Path(folder) / "listings" / "clip.mp4").write_bytes(b"0123456789")
            request = RequestFactory().get("/", HTTP_RANGE="bytes=2-5")
            response = serve_media(request, "listings", "clip.mp4")
            self.assertEqual((response.status_code, response.content, response["Content-Range"]), (206, b"2345", "bytes 2-5/10"))

    def test_only_the_two_students_in_an_offer_can_chat(self):
        book = Listing.objects.create(seller=self.seller, title="Lab gown", category=Category.objects.get(name="Books"), price=50)
        offer = Offer.objects.create(listing=book, buyer=self.buyer, offer_type="cash", amount=40)
        stranger = Client()
        stranger.force_login(User.objects.create(verification_status="verified", username="jo", email="jo@example.test"))
        send, poll = f"/market/offers/{offer.pk}/message/", f"/market/offers/{offer.pk}/messages/"
        for response in (stranger.post(send, {"body": "hi"}), stranger.get(poll), stranger.get(f"/messages/{offer.pk}/")):
            self.assertEqual(response.status_code, 404)
        self.assertEqual(self.purchases.post(send, {"body": "  "}).status_code, 400)
        self.assertEqual(self.purchases.post(send, {"body": "Still available?"}).status_code, 200)
        self.assertEqual(self.sales.get("/discover/").context["market_state"]["unread"], 1)
        self.assertContains(self.sales.get(f"/messages/{offer.pk}/"), "Still available?")
        self.assertEqual(self.sales.get("/discover/").context["market_state"]["unread"], 0)
        for status in ("completed", "declined"):
            offer.status = status
            offer.save()
            self.assertEqual(self.purchases.post(send, {"body": "Please?"}).status_code, 400)
            self.assertEqual(len(self.purchases.get("/messages/").context["conversations"]), 0)
            self.assertEqual(len(self.purchases.get("/messages/?view=archived").context["conversations"]), 1)
            page = self.purchases.get(f"/messages/{offer.pk}/")
            self.assertContains(page, "Still available?")
            self.assertNotContains(page, 'id="chatForm"')

    def test_students_show_online_while_active_and_offline_after_logout(self):
        shop = f"/students/{self.seller.pk}/"
        self.assertContains(self.purchases.get(shop), "Offline")
        self.sales.get("/ping/")
        self.assertContains(self.purchases.get(shop), "Online")
        self.sales.post("/logout/")
        self.assertContains(self.purchases.get(shop), "Active 2 min ago")

    def test_student_sets_photo_and_bio_and_gets_an_initial_by_default(self):
        self.assertEqual(self.seller.initial, "S")
        self.assertEqual(User(first_name="rajik", email="202400001@wmsu.edu.ph").initial, "R")
        self.assertEqual(User(last_name="Salih", username="123").initial, "S")
        self.assertEqual(User(username="123").initial, "?")
        image = BytesIO()
        Image.new("RGB", (3, 3)).save(image, "PNG")
        with TemporaryDirectory() as folder, override_settings(MEDIA_ROOT=folder):
            fake = SimpleUploadedFile("me.png", b"not an image", content_type="image/png")
            self.assertEqual(self.sales.post("/settings/", {"bio": "x", "avatar": fake}).status_code, 200)
            photo = SimpleUploadedFile("me.png", image.getvalue(), content_type="image/png")
            self.assertEqual(self.sales.post("/settings/", {"bio": "I trade books", "avatar": photo}).status_code, 302)
            self.seller.refresh_from_db()
            self.assertTrue(self.seller.avatar_url)
            page = self.purchases.get(f"/students/{self.seller.pk}/")
            self.assertContains(page, "I trade books")
            self.assertContains(page, self.seller.avatar_url)
            self.sales.post("/settings/", {"bio": "I trade books", "remove_avatar": "on"})
            self.seller.refresh_from_db()
            self.assertEqual(self.seller.avatar_url, "")

    def test_five_wrong_codes_lock_it_and_repeat_trades_count_once(self):
        category = Category.objects.get(name="Books")
        image = BytesIO()
        Image.new("RGB", (3, 3)).save(image, "PNG")
        with TemporaryDirectory() as folder, override_settings(MEDIA_ROOT=folder):
            for stars in (1, 5):
                item = Listing.objects.create(seller=self.seller, title="Pen", category=category, price=5)
                offer = Offer.objects.create(listing=item, buyer=self.buyer, offer_type="cash", amount=5)
                url = f"/market/offers/{offer.pk}/"
                self.sales.post(url, {"action": "accepted"})
                offer.refresh_from_db()
                code = offer.meetup.code
                send = lambda guess: self.sales.post(url, {"action": "completed", "code": guess,
                    "photo": SimpleUploadedFile("h.png", image.getvalue(), content_type="image/png")})
                for _ in range(5):
                    send("abcdef")
                self.assertContains(send(code), "Too many", status_code=400)
                self.purchases.post(url, {"action": "new_code"})
                offer.meetup.refresh_from_db()
                self.assertEqual(send(offer.meetup.code).status_code, 200)
                self.purchases.post(url, {"action": "rate", "stars": stars, "comment": "Traded fine"})
        from django.utils import timezone
        from datetime import timedelta
        from offers.models import Meetup
        self.assertEqual(self.seller.rating_summary()["count"], 0)
        Meetup.objects.update(completed_at=timezone.now() - timedelta(days=15))
        self.assertEqual(self.seller.rating_summary(), {"avg": 5, "count": 1})
        self.assertEqual((self.seller.completed_trades_count(), self.seller.trading_partners_count()), (2, 1))

    def test_staff_decisions_reach_the_student(self):
        book = Listing.objects.create(seller=self.seller, title="Lab gown", category=Category.objects.get(name="Books"), price=50)
        offer = Offer.objects.create(listing=book, buyer=self.buyer, offer_type="cash", amount=40)
        self.purchases.post(f"/market/listings/{book.pk}/report/", {"reason": "Suspicious or scam activity"})
        report = book.reports.get()
        self.assertEqual(report.reason, "scam")
        staff = Client()
        staff.force_login(User.objects.create(username="boss", email="boss@example.test", is_staff=True))
        self.assertContains(staff.get("/staff/"), self.seller.email)
        self.assertContains(staff.get("/staff/reports/"), "Suspected scam")
        staff.post(f"/staff/reports/{report.pk}/", {"action": "remove_listing"})
        offer.refresh_from_db()
        self.assertEqual(offer.status, "declined")
        self.assertContains(self.sales.get("/discover/"), "Notifications, 2 unread")
        self.assertContains(self.sales.get("/notifications/"), "A listing of yours was removed")
        self.assertNotContains(self.sales.get("/discover/"), "Notifications, 1 unread")

    def test_actions_are_written_to_the_audit_log(self):
        book = Listing.objects.create(seller=self.seller, title="=HYPERLINK(1)", category=Category.objects.get(name="Books"), price=50)
        self.purchases.post(f"/market/listings/{book.pk}/offer/", {"kind": "cash", "value": "40"})
        Client().post("/login/", {"username": "ghost@wmsu.edu.ph", "password": "nope-secret"})
        self.assertEqual(self.purchases.get("/staff/audit/").status_code, 302)
        staff = Client()
        staff.force_login(User.objects.create(username="boss", email="boss@example.test", is_staff=True))
        page = staff.get("/staff/audit/")
        for text in ("Sent offer", "Failed sign-in", "ghost@wmsu.edu.ph", "mia@example.test"):
            self.assertContains(page, text)
        self.assertNotContains(page, "nope-secret")
        self.assertNotContains(staff.get("/staff/audit/?q=Failed"), "Sent offer")
        export = staff.get("/staff/audit/?export=csv")
        self.assertContains(export, "'=HYPERLINK(1)")
        self.assertContains(staff.get("/staff/audit/?q=Exported"), "Exported audit log")

    def test_only_the_main_admin_adds_staff_who_set_their_own_password(self):
        boss = Client()
        boss.force_login(User.objects.create(username="boss", email="boss@wmsu.edu.ph", is_staff=True, is_superuser=True))
        data = {"first_name": "Lee", "last_name": "Tan", "email": "lee@wmsu.edu.ph"}
        self.assertEqual(self.purchases.post("/staff/accounts/", data).status_code, 302)
        self.assertFalse(User.objects.filter(email="lee@wmsu.edu.ph").exists())
        page = boss.post("/staff/accounts/", data, follow=True)
        link = page.context["link"][1]
        lee = User.objects.get(email="lee@wmsu.edu.ph")
        self.assertTrue(lee.is_staff and not lee.is_superuser)
        visitor = Client()
        form_url = visitor.get(link).url
        password = "Quiet!Campus8426"
        self.assertRedirects(visitor.post(form_url, {"new_password1": password, "new_password2": password}), "/staff/login/")
        self.assertContains(Client().get(link), "already used")
        self.assertTrue(visitor.login(email="lee@wmsu.edu.ph", password=password))
        self.assertEqual(visitor.get("/staff/accounts/").status_code, 403)
        boss.post(f"/staff/accounts/{lee.pk}/", {"action": "deactivate"})
        self.assertEqual(visitor.get("/staff/").status_code, 302)

    def test_students_cannot_access_a_staff_shop(self):
        self.seller.is_staff = True
        self.seller.save()
        self.assertEqual(self.purchases.get(f"/students/{self.seller.pk}/").status_code, 404)
        self.assertRedirects(self.sales.get("/profile/"), "/staff/")

class StudentRegistrationTests(TestCase):
    def setUp(self):
        cache.clear()
        self.fields = dict(first_name="Ari", last_name="Rivera", email="TY202400001@WMSU.edu.ph",
                           password1="ClearCampus!8426", password2="ClearCampus!8426")

    def test_password_needs_cases_a_number_and_a_symbol(self):
        for weak, reason in (("campusquiet!42", "uppercase"), ("CampusQuiet!!", "a number"), ("CampusQuiet4242", "a symbol")):
            response = self.client.post("/register/", {**self.fields, "password1": weak, "password2": weak})
            self.assertContains(response, reason)
        self.assertFalse(User.objects.exists())

    def test_resend_countdown_survives_refresh_and_blocks_early_requests(self):
        with patch("time.time", return_value=1700000000):
            self.client.post("/register/", self.fields)
            self.assertContains(self.client.get("/register/email/"), "Resend email in 60s")
        with patch("time.time", return_value=1700000020):
            self.client.post("/register/email/")
            self.assertEqual(len(mail.outbox), 1)
            self.assertContains(self.client.get("/register/email/"), "Resend email in 40s")
        with patch("time.time", return_value=1700000061):
            self.assertContains(self.client.get("/register/email/"), "Resend confirmation email")
            self.client.post("/register/email/")
            self.assertEqual(len(mail.outbox), 2)

    def test_account_can_sign_in_and_open_its_shop(self):
        self.assertContains(self.client.get("/login/"), 'href="/register/"')
        self.assertContains(self.client.get("/register/"), 'name="password2"')
        response = self.client.post("/register/", {**self.fields, "is_staff": "true", "verification_status": "verified"})
        self.assertRedirects(response, "/register/email/")
        link = urlsplit(mail.outbox[-1].body.splitlines()[-1]).path
        user = User.objects.get(email="ty202400001@wmsu.edu.ph")
        self.assertTrue(user.check_password(self.fields["password1"]))
        self.assertFalse(user.is_staff or user.is_superuser or user.is_verified)
        self.assertRedirects(self.client.get("/profile/"), "/register/enrollment/", fetch_redirect_response=False)
        self.assertRedirects(self.client.post("/register/enrollment/", {}), "/register/email/")
        self.client.post("/logout/")
        login = self.client.post("/login/", {"username": self.fields["email"], "password": self.fields["password1"]})
        self.assertRedirects(login, "/register/email/")
        self.assertContains(self.client.get(link), "Confirm email")
        with patch("django.core.signing.time.time", return_value=9999999999):
            self.assertContains(self.client.post(link), "expired")
        user.refresh_from_db()
        self.assertFalse(user.email_confirmed)
        self.assertRedirects(self.client.post(link), "/register/enrollment/")
        self.assertContains(self.client.post(link), "already used")
        staff = User.objects.create(username="reviewer", email="staff@example.test", is_staff=True)
        reviewer = Client()
        reviewer.force_login(staff)
        with TemporaryDirectory() as folder, override_settings(MEDIA_ROOT=folder):
            def submit():
                image = BytesIO()
                Image.new("RGB", (12, 12)).save(image, "PNG")
                return self.client.post("/register/enrollment/", {"student_id":"12345", "enrollment_proof":
                    SimpleUploadedFile("cor.png", image.getvalue(), content_type="image/png")})
            self.assertContains(self.client.post("/register/enrollment/", {"student_id":"12345"}), "This field is required")
            self.assertRedirects(submit(), "/register/enrollment/")
            req = user.verification_requests.get()
            self.assertEqual(req.student_id, "2024-00001")
            review_url = f"/staff/verification/{req.pk}/"
            self.assertContains(reviewer.get("/staff/verification/"), user.email)
            self.assertEqual(self.client.get(review_url + "proof/").status_code, 302)
            proof = reviewer.get(review_url + "proof/")
            self.assertEqual(proof.status_code, 200)
            proof.close()
            reviewer.post(review_url, {"action":"needs_info", "note":"Please show the semester."})
            self.assertContains(self.client.get("/register/enrollment/"), "Please show the semester.")
            self.assertRedirects(submit(), "/register/enrollment/")
            self.assertEqual(user.verification_requests.count(), 1)
            reviewer.post(review_url, {"action":"approve"})
            self.assertRedirects(self.client.get("/register/enrollment/"), "/discover/")
            self.assertContains(self.client.get("/profile/"), user.display_name)
        self.client.logout()
        duplicate = self.client.post("/register/", self.fields)
        self.assertContains(duplicate, "An account already uses this email")
        self.assertEqual(User.objects.filter(is_staff=False).count(), 1)

    def test_student_password_recovery_preserves_enrollment(self):
        self.client.post("/register/", self.fields)
        user = User.objects.get(email="ty202400001@wmsu.edu.ph")
        user.email_confirmed = True
        user.verification_status = "verified"
        user.save()
        self.client.logout()
        mail.outbox.clear()
        self.client.post("/password/reset/", {"email": "unknown@wmsu.edu.ph"})
        self.assertFalse(mail.outbox)
        self.assertRedirects(self.client.post("/password/reset/", {"email": user.email}), "/password/reset/sent/")
        link = urlsplit(next(line for line in mail.outbox[0].body.splitlines() if line.startswith("http"))).path
        confirm = self.client.get(link).url
        self.assertContains(self.client.post(confirm, {"new_password1": "onlylowercase", "new_password2": "onlylowercase"}), "a symbol")
        password = "NewCampus!7531"
        self.assertRedirects(self.client.post(confirm, {"new_password1": password, "new_password2": password}), "/password/reset/complete/")
        self.assertContains(self.client.get(link), "already been used")
        user.refresh_from_db()
        self.assertTrue(user.check_password(password) and user.email_confirmed and user.is_verified)

    def test_rejects_invalid_email_and_passwords(self):
        for updates in ({"email": "ari@example.com"}, {"email": "ari@wmsu.edu.ph"}, {"password2": "mismatch"},
                        {"password1": "123", "password2": "123"}):
            with self.subTest(updates=list(updates)):
                response = self.client.post("/register/", {**self.fields, **updates})
                self.assertTrue(response.context["form"].errors)
                self.assertFalse(User.objects.exists())


class SeedDemoTests(TestCase):
    def test_seeding_adds_listings_with_photos_once(self):
        with TemporaryDirectory() as folder, override_settings(MEDIA_ROOT=folder, DEBUG=True):
            for _ in range(2):
                call_command("seed_demo", password="Quiet!Campus8426", stdout=StringIO())
            self.assertEqual(Listing.objects.count(), 8)
            self.assertTrue(all(l.cover_photo.image.storage.exists(l.cover_photo.image.name) for l in Listing.objects.all()))
            self.assertTrue(User.objects.get(email="ty202400001@wmsu.example").is_verified)

class ShopFollowTests(TestCase):
    def setUp(self):
        self.viewer = User.objects.create(username="viewer", first_name="Ana", email="ana@example.test",
                                          verification_status="verified")
        self.owner = User.objects.create(username="private-login", first_name="Dixon", last_name="Trumata",
                                         email="private@example.test", student_id="2024-11111",
                                         verification_status="verified")
        self.client.force_login(self.viewer)
        self.url = f"/students/{self.owner.pk}/follow/"

    def test_search_only_returns_other_verified_shops_and_public_fields(self):
        for i, fields in enumerate([{"is_staff": True}, {"is_active": False}, {"verification_status": "pending"}]):
            attrs = {"first_name": "Dixon", "verification_status": "verified", **fields}
            hidden = User.objects.create(username=f"other{i}", email=f"other{i}@example.test", **attrs)
            self.assertEqual(self.client.post(f"/students/{hidden.pk}/follow/", {"action": "follow"}).status_code, 404)
        for q in ("dIXon", "Dixon T.", "Dixon Trumata"):
            result = self.client.get("/market/shops/", {"q": q}).json()
            self.assertEqual(result["count"], 1)
            self.assertIn("Dixon T.", result["html"])
            self.assertIn(self.url, result["html"])
            for value in (self.owner.email, self.owner.student_id, self.owner.username):
                self.assertNotIn(value, result["html"])
        for q in ("", "Ana", self.owner.email, self.owner.student_id):
            self.assertEqual(self.client.get("/market/shops/", {"q": q}).json()["count"], 0)
        self.assertContains(self.client.get("/discover/"), "Search products and shops")
        self.assertNotContains(self.client.get("/profile/"), "data-follow-url")

    def test_follow_counts_and_alerts(self):
        self.assertEqual(self.client.post(f"/students/{self.viewer.pk}/follow/", {"action": "follow"}).status_code, 400)
        self.assertEqual(self.client.get(self.url).status_code, 405)
        for _ in range(2):
            self.assertEqual(self.client.post(self.url, {"action": "follow"}).json(), {"following": True, "followers": 1})
        self.assertEqual(self.client.get("/profile/").context["following"], 1)
        self.assertContains(self.client.get(f"/students/{self.owner.pk}/"), 'id="followerCount">1')
        self.assertIn("Following", self.client.get("/market/shops/", {"q": "Dixon"}).json()["html"])
        seller = Client()
        seller.force_login(self.owner)
        image = BytesIO()
        Image.new("RGB", (4, 4)).save(image, "PNG")

        def publish():
            response = seller.post("/market/publish/", {
                "title": "New workbook", "description": "Unused book", "condition": "used",
                "category": Category.objects.get(name="Books").pk, "listing_type": "sale", "price": "250",
                "photos": SimpleUploadedFile("book.png", image.getvalue(), content_type="image/png"),
            })
            self.assertEqual(response.status_code, 200, response.content)
            return response.json()["id"]

        with TemporaryDirectory() as folder, override_settings(MEDIA_ROOT=folder):
            pk = publish()
            self.assertEqual(self.viewer.notifications.get().url, f"/listings/{pk}/")
            self.assertContains(self.client.get("/notifications/"), f'href="/listings/{pk}/"')
            self.assertEqual(self.client.post(self.url, {"action": "unfollow"}).json(), {"following": False, "followers": 0})
            publish()
            self.assertEqual(self.viewer.notifications.count(), 1)

    def test_follow_notification_and_following_feed(self):
        category = Category.objects.get(name="Books")
        other = User.objects.create(username="third", email="third@example.test", verification_status="verified")
        Listing.objects.create(seller=other, title="Other shop", category=category, price=15)
        Listing.objects.create(seller=self.owner, title="Sold", category=category, status="sold", price=15)
        for title in ("Older", "Newer"):
            Listing.objects.create(seller=self.owner, title=title, category=category, price=15)
        self.assertContains(self.client.get("/following/"), "Go to Discover")
        for _ in range(2):
            self.client.post(self.url, {"action": "follow"})
        notice = self.owner.notifications.get()
        self.assertIn("Ana", notice.body)
        self.assertEqual(notice.url, f"/students/{self.viewer.pk}/")
        self.assertFalse(other.notifications.exists())
        feed = self.client.get("/following/")
        self.assertContains(feed, "All followed shops")
        self.assertEqual([item["title"] for item in feed.context["listings"]], ["Newer", "Older"])
        self.owner.verification_status = "pending"
        self.owner.save(update_fields=["verification_status"])
        self.assertEqual(self.client.get("/following/").context["listings"], [])
        self.owner.verification_status = "verified"
        self.owner.save(update_fields=["verification_status"])
        self.client.post(self.url, {"action": "unfollow"})
        self.assertEqual(self.client.get("/following/").context["listings"], [])
        self.assertEqual(self.owner.notifications.count(), 1)
