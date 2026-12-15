from datetime import timedelta
from io import BytesIO
from tempfile import TemporaryDirectory

from PIL import Image
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from accounts.models import User
from listings.models import Category, Listing, SavedItem
from moderation.models import Dispute, Report
from notifications.models import Notification
from offers.models import Offer, Meetup, Rating
from . import trades
from .market import offer_rows


class WorkflowTests(TestCase):
    def setUp(self):
        self.buyer, self.seller, self.third, self.staff = [
            User.objects.create(username=name, email=name+"@example.test", first_name=name,
                                is_staff=name == "Staff", verification_status="verified")
            for name in ["Buyer", "Seller", "Third", "Staff"]]
        self.item = Listing.objects.create(seller=self.seller, title="Calculus", category=Category.objects.first(), price=25)
        self.offer = Offer.objects.create(buyer=self.buyer, listing=self.item, offer_type="cash", amount=20)
        self.url = f"/market/offers/{self.offer.pk}/"
        self.admin = Client()
        self.admin.force_login(self.staff)
        self.client.force_login(self.seller)

    def accept(self):
        self.assertEqual(self.client.post(self.url, {"action": "accepted"}).status_code, 200)
        self.offer.refresh_from_db()
        return self.offer.meetup

    def test_pending_listing_removal(self):
        self.client.post(f"/market/listings/{self.item.pk}/remove/")
        self.assertEqual(offer_rows(self.buyer)[0]["section"], "closed")
        self.assertTrue(self.buyer.notifications.filter(url="/offers/#closed").exists())

    def test_reservation_hold_and_release(self):
        other = Offer.objects.create(listing=self.item, buyer=self.third, offer_type="cash", amount=18)
        self.accept()
        self.assertTrue(offer_rows(self.third)[0]["held"])
        self.assertEqual(self.client.post(self.url, {"action":"cancelled"}).status_code, 400)
        self.client.force_login(self.buyer)
        self.client.post(self.url, {"action":"cancelled", "reason":"Schedule conflict"})
        self.assertFalse(offer_rows(self.third)[0]["held"])
        self.client.force_login(self.seller)
        self.assertEqual(self.client.post(f"/market/offers/{other.pk}/", {"action":"accepted"}).status_code, 200)

    def test_schedule_consent_and_one_reminder(self):
        meet = self.accept()
        data = {"action":"schedule", "time":(timezone.localtime()+timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M"),
                "spot":"University Library"}
        self.assertEqual(self.client.post(self.url, data).status_code, 200)
        self.assertEqual(self.client.post(self.url, {"action":"confirm_time"}).status_code, 400)
        self.client.force_login(self.buyer)
        self.assertEqual(self.client.post(self.url, {"action":"confirm_time"}).status_code, 200)
        meet.refresh_from_db()
        self.assertEqual(meet.location, "University Library")
        trades.maintain()
        trades.maintain()
        self.assertEqual(self.seller.notifications.filter(title="Upcoming meetup").count(), 1)

    def test_staff_removal_stops_accepted_swap(self):
        second = Listing.objects.create(seller=self.buyer, title="Book", category=self.item.category, price=12)
        self.offer.offered_listing = second
        self.offer.save()
        self.accept()
        report = Report.objects.create(listing=self.item, reporter=self.third, reason="scam")
        self.admin.post(f"/staff/reports/{report.pk}/", {"action":"remove_listing"})
        self.item.refresh_from_db()
        second.refresh_from_db()
        self.offer.refresh_from_db()
        self.assertEqual((self.item.status, second.status, self.offer.status), ("removed", "active", "cancelled"))

    def test_changes_need_confirmation(self):
        trades.edited(self.item)
        self.assertEqual(self.client.post(self.url, {"action":"accepted"}).status_code, 400)
        self.client.force_login(self.buyer)
        self.assertEqual(self.client.post(self.url, {"action":"reconfirm"}).status_code, 200)
        self.client.force_login(self.seller)
        self.accept()

    def test_chat_block_and_report(self):
        url = f"/messages/{self.offer.pk}/safety/"
        self.client.post(url, {"action":"block"})
        self.client.post(url, {"action":"report"})
        self.assertContains(self.admin.get("/staff/reports/"), "Reported chat")
        self.client.force_login(self.buyer)
        self.assertContains(self.client.get(f"/messages/{self.offer.pk}/"), "Messaging is blocked.")
        self.assertEqual(self.client.post(self.url+"message/", {"body":"hello"}).status_code, 400)

    def test_no_show_suspension_and_appeal(self):
        self.buyer.no_shows = 1
        self.buyer.save()
        meet = self.accept()
        case = Dispute.objects.create(meetup=meet, reason="missed_meetup", raised_by=self.seller)
        self.admin.post(f"/staff/disputes/{case.pk}/", {"action":"no_show", "note":"Confirmed by staff"})
        self.client.force_login(self.buyer)
        self.assertRedirects(self.client.get("/discover/"), "/access/")
        self.client.post("/access/", {"appeal":"Please review"})
        self.assertContains(self.admin.get("/staff/students/"), "Please review")
        self.admin.post("/staff/students/", {"student":self.buyer.pk, "action":"restore", "note":"Reviewed"})
        self.assertEqual(self.client.get("/discover/").status_code, 200)

    def test_deadline_and_proof(self):
        meet = self.accept()
        stream = BytesIO()
        Image.new("RGB", (3, 3)).save(stream, "PNG")
        def photo():
            return SimpleUploadedFile("photo.png", stream.getvalue(), content_type="image/png")
        with TemporaryDirectory() as root, override_settings(MEDIA_ROOT=root):
            self.client.post(self.url, {"action":"completed", "code":meet.code, "photo":photo()})
            path = f"/staff/handovers/{meet.pk}/"
            self.admin.post(path, {"state":"retry", "note":"Blurry photo"})
            self.assertEqual(self.client.post(self.url, {"action":"resubmit", "photo":photo()}).status_code, 200)
            self.admin.post(path, {"state":"verified"})
            self.client.post(self.url, {"action":"rate", "stars":5, "comment":"Helpful buyer"})
            self.assertFalse(Rating.objects.public().exists())
            Meetup.objects.filter(pk=meet.pk).update(completed_at=timezone.now()-timedelta(days=15))
            self.assertContains(self.client.get(f"/students/{self.buyer.pk}/"), "Verified trade")
            self.client.force_login(self.buyer)
            self.assertEqual(self.client.post(self.url, {"action":"rate", "stars":4, "comment":"Too late"}).status_code, 400)
            self.client.post(f"/reviews/{Rating.objects.get().pk}/report/")
            self.admin.post(f"/staff/reports/{Report.objects.get().pk}/", {"action":"hide_review"})
            self.assertFalse(Rating.objects.public().exists())

    def test_expiry_and_eligibility(self):
        Listing.objects.filter(pk=self.item.pk).update(updated_at=timezone.now()-timedelta(days=100))
        trades.maintain()
        self.item.refresh_from_db()
        self.assertEqual(self.item.status, "active")
        self.offer.delete()
        trades.maintain()
        self.assertContains(self.client.get("/my-listings/"), "Renew listing")
        self.client.post(f"/listings/{self.item.pk}/renew/")
        self.client.force_login(self.third)
        self.assertEqual(len(self.client.get("/discover/").context["listings"]), 1)
        self.seller.renewal_due = timezone.localdate()
        self.seller.save()
        trades.maintain()
        self.assertEqual(self.client.get("/discover/").context["listings"], [])
        self.assertEqual(self.client.get(f"/listings/{self.item.pk}/").status_code, 404)

    def test_paging_and_unavailable_saves(self):
        Notification.objects.bulk_create([Notification(user=self.seller,title=str(i)) for i in range(27)])
        self.assertContains(self.client.get("/notifications/"), "Next")
        self.assertEqual(self.seller.notifications.filter(is_read=False).count(), 2)
        SavedItem.objects.create(user=self.third, listing=self.item)
        self.client.force_login(self.third)
        Listing.objects.filter(pk=self.item.pk).update(status="reserved")
        self.assertEqual(self.client.get("/saved/").context["listings"][0]["status"], "reserved")
        self.client.post(f"/market/listings/{self.item.pk}/save/", {"saved":"false"})
        self.assertFalse(SavedItem.objects.exists())

    def test_meetup_code_only_on_offers_page(self):
        self.accept()
        self.client.force_login(self.buyer)
        for path in ("/discover/", "/profile/", "/saved/", "/matches/"):
            self.assertNotContains(self.client.get(path), '"code":')
        self.assertTrue(self.client.get("/offers/").context["market_state"]["offers"][0]["code"])

    def test_connections_and_deactivation(self):
        self.client.post(f"/students/{self.buyer.pk}/follow/", {"action":"follow"})
        self.assertContains(self.client.get(f"/students/{self.buyer.pk}/connections/followers/"), "Seller")
        self.seller.set_password("Example_Student923")
        self.seller.save()
        self.client.force_login(self.seller)
        self.assertContains(self.client.post("/deactivate/", {"password":"wrong"}), "Enter your current password.")
        self.assertRedirects(self.client.post("/deactivate/", {"password":"Example_Student923"}), "/login/")
        self.seller.refresh_from_db()
        self.assertFalse(self.seller.is_active)
        self.offer.refresh_from_db()
        self.assertEqual(self.offer.status, "cancelled")

    def test_retry_after_delivery_failure(self):
        from unittest.mock import patch
        from smtplib import SMTPAuthenticationError
        from django.core.cache import cache
        from .student_auth import resend_key
        self.seller.verification_status = "unverified"
        self.seller.save()
        cache.delete(resend_key(self.seller))
        with self.assertLogs("core.student_auth", level="WARNING"), patch(
            "core.student_auth.send_mail", side_effect=SMTPAuthenticationError(535, b"refused")
        ):
            response = self.client.post("/register/email/", follow=True)
        self.assertContains(response, "Contact staff before retrying")
        self.assertEqual(response.context["resend_seconds"], 0)
