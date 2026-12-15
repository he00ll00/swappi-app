from datetime import timedelta
from django.conf import settings
from . import trades
import secrets
from uuid import uuid4

from django import forms
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.core.paginator import Paginator
from django.db.models import Count, Exists, OuterRef, Q
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.templatetags.static import static
from django.views.decorators.http import require_POST

from accounts.models import Follow, User
from notifications.models import Notification
from notifications.utils import notify
from listings.models import Category, CategoryPrediction, Listing, ListingPhoto, SavedItem
from moderation.audit import record
from moderation.models import Dispute, Report
from offers.models import Meetup, Offer, Rating
from .views import student_required


SAMPLE_COVERS = {
    "listings/everyday-ribbed-tank-1.jpg": "tank.jpg",
    "listings/crochet-striped-top-1.jpg": "crochet.jpg",
    "listings/quilted-black-bag-1.jpg": "quilted-bag.jpg",
}


def cover_url(item):
    cover = item.cover_photo
    photo = cover.image.url if cover and cover.image and cover.image.storage.exists(cover.image.name) else None
    if not photo and cover and cover.image.name in SAMPLE_COVERS:
        photo = static("core/img/items/" + SAMPLE_COVERS[cover.image.name])
    return photo


def trust_profile(person, viewer=None):
    """What a student may know about the other side of an offer. No email or student ID."""
    rating = person.rating_summary()
    reviews = person.ratings_received.public().exclude(comment="").select_related("rater")
    if viewer:
        reviews = reviews.exclude(rater=viewer)  # their own words are already on the offer
    reviews = reviews[:2]
    return dict(avatar=person.avatar_url, initial=person.initial, online=person.is_online, presence=person.presence_label, verified=person.is_verified, college=person.college, course=person.course,
                joined=person.date_joined.strftime("%b %Y"), rating=rating["avg"], ratings=rating["count"],
                exchanges=person.completed_trades_count(), followers=verified_shops().filter(following_links__shop=person).count(),
                reviews=[dict(by=r.rater.display_name, stars=r.stars, text=r.comment) for r in reviews])


def listing_rows(query):
    rows = []
    scores = {}
    for item in query.select_related("seller", "category").prefetch_related("photos"):
        if item.seller_id not in scores:
            summary = item.seller.rating_summary()
            scores[item.seller_id] = summary["avg"] if summary["count"] else None
        photo = cover_url(item)
        rows.append(dict(id=item.pk, title=item.title, price=item.price, grade=item.get_condition_display(),
                         condition="New" if item.condition == "new" else "Pre-loved", type=item.listing_type,
                         category=item.category.name, spot=item.meetup_spot, desc=item.description, size=item.size, color=item.color,
                         looking=item.trade_for, seller=item.seller.display_name, sellerId=item.seller_id,
                         verified=item.seller.is_verified, rating=scores[item.seller_id], created=int(item.created_at.timestamp()), photo=photo, status=item.status))
    return rows


def offer_rows(user):
    rows = []
    profiles = {}
    deals = Offer.objects.filter(Q(buyer=user) | Q(listing__seller=user)).select_related(
        "listing__seller", "buyer", "offered_listing", "meetup"
    ).prefetch_related("meetup__ratings").order_by("-updated_at", "-pk")
    for offer in deals:
        meetup = getattr(offer, "meetup", None)
        sent = offer.buyer_id == user.pk
        mine = next((r for r in meetup.ratings.all() if r.rater_id == user.pk), None) if meetup else None
        rating = mine.stars if mine else None
        theirs = next((r for r in meetup.ratings.all() if r.rater_id != user.pk), None) if meetup else None
        expired = bool(meetup and offer.status == "completed" and timezone.now() >= trades.deadline(meetup, offer))
        if (offer.status != "completed" or not (mine or expired)
                or (theirs and (theirs.hidden or meetup.evidence == "flagged"))):
            theirs = None
        other = offer.other_party(user)
        if other.pk not in profiles:
            profiles[other.pk] = trust_profile(other, viewer=user)
        section = "sent" if sent else "received"
        if offer.status == Offer.Status.COMPLETED:
            section = "completed" if mine or expired else "review"
        elif offer.status not in Offer.ACTIVE_STATUSES:
            section = "closed"
        offered = offer.offered_listing
        if meetup and offer.status == "accepted" and not meetup.code:
            meetup.new_code()
        item_photo = offer.swap_photo.url if offer.swap_photo else cover_url(offered) if offered else None
        rows.append(dict(id=str(offer.pk), itemId=offer.listing_id, title=offer.listing.title, who=other.display_name,
                         traderId=other.pk, dir="sent" if sent else "received", status=offer.status, kind=offer.offer_type,
                         held=offer.held, reason=offer.closure_reason, expired=expired,
                         unavailable=offer.listing.status in ("removed", "expired"),
                         reconfirm=offer.buyer_reconfirm if sent else offer.seller_reconfirm,
                         waiting=offer.seller_reconfirm if sent else offer.buyer_reconfirm,
                         scheduled=timezone.localtime(meetup.scheduled_at).strftime("%b %d, %Y at %I:%M %p") if meetup and meetup.scheduled_at else "",
                         proposal=f"{meetup.proposed_spot} - {timezone.localtime(meetup.proposed_time):%b %d, %Y at %I:%M %p}" if meetup and meetup.proposed_time else "",
                         proposedByMe=bool(meetup and meetup.proposed_by_id == user.pk),
                         evidence=meetup.evidence if meetup else "", evidenceNote=meetup.review_note if meetup and meetup.evidence == "retry" and not sent else "",
                         deadline=timezone.localtime(trades.deadline(meetup, offer)).strftime("%b %d, %Y at %I:%M %p") if meetup and offer.status == "completed" else "",
                         ts=int(offer.created_at.timestamp()*1000), spot=meetup.location if meetup else offer.listing.meetup_spot,
                         value=offer.amount if offer.offer_type == "cash" else str(offer.offered_listing or offer.message),
                         swapPhoto=offer.swap_photo.url if offer.swap_photo else None, rating=rating, comment=mine.comment if mine else "",
                         reviewPhoto=mine.photo_url if mine else "",
                         theirReview=dict(stars=theirs.stars, text=theirs.comment, photo=theirs.photo_url) if theirs else None,
                         photo=cover_url(offer.listing), askingPrice=offer.listing.price, itemPhoto=item_photo,
                         itemId2=offered.pk if offered and offered.status == "active" else None,
                         itemDetail=" ".join(filter(None, [offered.get_condition_display() + ".", offered.damage_note, offered.description])) if offered else "",
                         note=offer.message if offered else "", trader=profiles[other.pk], section=section,
                         # only the buyer ever receives the code; the seller has to be shown it
                         code=meetup.code if meetup and sent and offer.status == "accepted" else "",
                         codeLocked=bool(meetup) and meetup.code_attempts >= Meetup.MAX_CODE_ATTEMPTS,
                         reported=bool(meetup) and meetup.disputes.filter(raised_by=user, status="open").exists()))
    return rows


def market_context(request):
    if not request.user.is_authenticated or request.user.is_staff or not request.user.is_verified or request.user.restricted:
        return {}
    from .chat import unread_count
    active = Listing.objects.filter(status="active")
    # Keep private meetup codes and review drafts off unrelated pages.
    view = request.resolver_match.url_name if request.resolver_match else ""
    offers = []
    if view == "offers":
        offers = offer_rows(request.user)
    elif view == "matches":
        offers = [dict(dir="sent", itemId=deal.listing_id, status=deal.status)
                  for deal in Offer.objects.filter(buyer=request.user, status__in=Offer.ACTIVE_STATUSES)]
    cutoff = timezone.now() - timedelta(days=settings.REVIEW_DAYS)
    pending = Offer.objects.filter(status="pending", listing__seller=request.user).count()
    due = Offer.objects.filter(Q(buyer=request.user) | Q(listing__seller=request.user),
                               status="completed", meetup__isnull=False).filter(
        Q(meetup__completed_at__gt=cutoff) | Q(meetup__completed_at__isnull=True, updated_at__gt=cutoff)
    ).exclude(meetup__ratings__rater=request.user).count()
    return {"market_state": {"user": request.user.pk, "mine": listing_rows(active.filter(seller=request.user)),
                             "saved": list(request.user.saved_items.values_list("listing_id", flat=True)),
                             "offers": offers, "offerCount": pending + due,
                             "unread": unread_count(request.user)},
            "alerts": request.user.notifications.filter(is_read=False).count(),
            "recent_notices": request.user.notifications.all()[:4],
            "meetup_spots": Listing.MEETUP_SPOTS, "categories": Category.objects.all()}


def verified_shops():
    return trades.eligible()


@student_required
def search_shops(request):
    query = request.GET.get("q", "").strip()[:150]
    shops = verified_shops().exclude(pk=request.user.pk).exclude(first_name="")
    if not query:
        shops = shops.none()
    for word in query.split()[:10]:
        term = word.rstrip(".")
        if not term:
            shops = shops.none()
            break
        shops = shops.filter(Q(first_name__icontains=term) | Q(last_name__icontains=term))
    shops = shops.annotate(
        active_count=Count("listings", filter=Q(listings__status="active")),
        followed=Exists(Follow.objects.filter(follower=request.user, shop=OuterRef("pk"))),
    ).order_by("-active_count", "first_name", "last_name", "pk")
    page = Paginator(shops, 12).get_page(request.GET.get("page"))
    return JsonResponse({
        "count": page.paginator.count,
        "html": render_to_string("core/shop_results.html", {"page": page}),
    })


@student_required
@require_POST
@transaction.atomic
def follow_shop(request, pk):
    if pk == request.user.pk:
        return problem("You cannot follow your own shop.")
    person = get_object_or_404(verified_shops(), pk=pk)
    action = request.POST.get("action")
    if action == "follow":
        if trades.blocked(request.user, person):
            return problem("Following is unavailable.")
        _, created = Follow.objects.get_or_create(follower=request.user, shop=person)
        if created:
            notify(person, Notification.Kind.SYSTEM, "New follower",
                   f"{request.user.display_name} started following your shop.",
                   reverse("student_shop", args=[request.user.pk]))
    elif action == "unfollow":
        Follow.objects.filter(follower=request.user, shop=person).delete()
    else:
        return problem("Choose follow or unfollow.")
    return JsonResponse({"following": action == "follow",
                         "followers": verified_shops().filter(following_links__shop=person).count()})


@student_required
def following(request):
    shops = verified_shops().filter(follower_links__follower=request.user)
    listings = Listing.objects.filter(seller__in=shops, status=Listing.Status.ACTIVE).order_by("-created_at", "-pk")
    return render(request, "core/following.html", {
        "active": "following", "shops": shops, "listings": listing_rows(listings),
    })


@student_required
def shop(request, pk=None):
    person = get_object_or_404(verified_shops(), pk=pk or request.user.pk)
    reviews = person.ratings_received.public().select_related(
        "rater", "meetup__offer__listing"
    ).prefetch_related("meetup__offer__listing__photos")
    counts = dict.fromkeys(range(5, 0, -1), 0)
    for review in reviews:
        review.thumbnail = cover_url(review.meetup.offer.listing)
        counts[review.stars] += 1
    return render(request, "core/shop.html", {
        "person": person, "stock": listing_rows(person.listings.filter(status="active")),
        "rating": person.rating_summary(), "reviews": reviews,
        "star_counts": counts,
        "followers": verified_shops().filter(following_links__shop=person).count(),
        "following": verified_shops().filter(follower_links__follower=person).count(),
        "followed": person.follower_links.filter(follower=request.user).exists(),
    })


class PublishForm(forms.ModelForm):
    meetup_spot = forms.ChoiceField(choices=Listing.MEETUP_SPOTS, required=False)

    def clean_meetup_spot(self):
        return self.cleaned_data["meetup_spot"] or self.instance.meetup_spot

    class Meta:
        model = Listing
        fields = ("title", "category", "condition", "listing_type", "price", "description", "trade_for", "damage_note", "meetup_spot")

    def clean(self):
        data = super().clean()
        if data.get("condition") == Listing.Condition.DAMAGED:
            if not data.get("damage_note", "").strip():
                self.add_error("damage_note", "Describe the damage so buyers know what to expect.")
        else:
            data["damage_note"] = ""
        kind = data.get("listing_type")
        if kind == Listing.ListingType.TRADE:
            data["price"] = None
        elif kind and not (data.get("price") or 0) > 0:
            self.add_error("price", "Enter a positive price.")
        if kind == Listing.ListingType.SALE:
            data["trade_for"] = ""
        elif kind and not data.get("trade_for", "").strip():
            self.add_error("trade_for", "Describe what you would swap for.")
        return data


def video_problem(video):
    """Return why this upload is not an acceptable clip, or None."""
    if video.size > 25*1024*1024:
        return "Choose a video under 25 MB."
    head = video.read(12)
    video.seek(0)
    name = video.name.lower()
    mp4 = name.endswith((".mp4", ".mov")) and head[4:8] == b"ftyp"
    webm = name.endswith(".webm") and head[:4] == bytes.fromhex("1a45dfa3")
    return None if mp4 or webm else "Choose an MP4, MOV or WebM video."


def problem(message):
    return JsonResponse({"error": message}, status=400)


@student_required
@transaction.atomic
def edit_listing(request, pk):
    # Only while active: once an offer is accepted the details must not change under the buyer.
    listing = get_object_or_404(Listing.objects.select_for_update(), pk=pk, seller=request.user, status="active")
    form = PublishForm(request.POST or None, instance=listing)
    error = ""
    if request.method == "POST" and form.is_valid():
        removed = listing.photos.filter(pk__in=[v for v in request.POST.getlist("remove_photo") if v.isdigit()])
        added = request.FILES.getlist("photos")
        video = request.FILES.get("video")
        total = listing.photos.count() - removed.count() + len(added)
        if not 1 <= total <= 6:
            error = "Keep between one and six photos."
        elif any(f.size > 5*1024*1024 for f in added):
            error = "Choose photos under 5 MB each."
        else:
            try:
                for photo in added:
                    forms.ImageField().clean(photo)
                    photo.seek(0)
            except forms.ValidationError:
                error = "Choose valid image files."
        if not error and video:
            error = video_problem(video) or ""
        if not error:
            if video:
                video.name = "video" + video.name[video.name.rindex("."):].lower()
                listing.video = video
            elif request.POST.get("remove_video"):
                listing.video = ""
            form.save()
            removed.delete()
            for photo in added:
                ListingPhoto.objects.create(listing=listing, image=photo, position=listing.photos.count())
            if not listing.photos.filter(is_cover=True).exists():
                first = listing.photos.first()
                first.is_cover = True
                first.save(update_fields=["is_cover"])
            if form.changed_data or added or request.POST.getlist("remove_photo") or video or request.POST.get("remove_video"):
                trades.edited(listing)
            record(request.user, "Edited listing", listing.title)
            return redirect("product", pk=listing.pk)
    return render(request, "core/edit.html", {"form": form, "listing": listing, "error": error, "active": "mylistings"})


@student_required
def product(request, pk):
    listing = get_object_or_404(Listing.objects.select_related("seller", "category").prefetch_related("photos"), pk=pk)
    own = listing.seller_id == request.user.pk
    if not own and (listing.status in ("draft", "removed", "expired") or not verified_shops().filter(pk=listing.seller_id).exists()):
        raise Http404
    media = [{"url": p.image.url} for p in listing.photos.all() if p.image and p.image.storage.exists(p.image.name)]
    if not media and cover_url(listing):
        media = [{"url": cover_url(listing)}]
    if listing.video and listing.video.storage.exists(listing.video.name):
        media.append({"url": listing.video.url, "video": True})
    seller = listing.seller
    return render(request, "core/product.html", dict(
        listing=listing, media=media, seller=seller, trust=trust_profile(seller), own=own,
        condition_help=Listing.CONDITION_HELP.get(listing.condition, ""), spots=Listing.MEETUP_SPOTS,
        saved=request.user.saved_items.filter(listing=listing).exists(),
        chat_offer=listing.offers.filter(buyer=request.user, status__in=Offer.ACTIVE_STATUSES).first(),
        reviews=seller.ratings_received.public().select_related("rater", "meetup__offer__listing")[:10],
        more=listing_rows(seller.listings.filter(status="active").exclude(pk=listing.pk))[:5]))


@student_required
@require_POST
@transaction.atomic
def publish(request):
    form = PublishForm(request.POST)
    if not form.is_valid():
        return problem(next(iter(form.errors.values()))[0])
    listing = form.save(commit=False)
    photos = request.FILES.getlist("photos")
    if not 1 <= len(photos) <= 6 or any(f.size > 5*1024*1024 for f in photos):
        return problem("Choose one to six photos under 5 MB each.")
    try:
        for photo in photos:
            forms.ImageField().clean(photo)
    except forms.ValidationError:
        return problem("Choose valid image files.")
    video = request.FILES.get("video")
    if video:
        reason = video_problem(video)
        if reason:
            return problem(reason)
        video.name = "video" + video.name[video.name.rindex("."):].lower()
        listing.video = video
    listing.seller = request.user
    listing.save()
    prediction_id = request.POST.get("prediction", "")
    if prediction_id.isascii() and prediction_id.isdigit() and len(prediction_id) <= 18:
        CategoryPrediction.objects.filter(
            pk=prediction_id, user=request.user, listing__isnull=True,
            title=listing.title, description=listing.description,
        ).update(listing=listing, final_category=listing.category.slug)
    for position, photo in enumerate(photos):
        ListingPhoto.objects.create(listing=listing, image=photo, position=position, is_cover=position == 0)
    followers = verified_shops().filter(following_links__shop=request.user)
    Notification.objects.bulk_create([
        Notification(user_id=pk, kind=Notification.Kind.SYSTEM,
                     title=f"{request.user.display_name} posted a new listing"[:120],
                     body=listing.title[:255], url=reverse("product", args=[listing.pk]))
        for pk in followers.values_list("pk", flat=True)
    ])
    record(request.user, "Published listing", listing.title)
    return JsonResponse({"id": listing.pk})


@student_required
@require_POST
@transaction.atomic
def listing_action(request, pk, action):
    if action == "save" and request.POST.get("saved") == "false":
        SavedItem.objects.filter(user=request.user, listing_id=pk).delete()
        return JsonResponse({"ok": True})
    listing = get_object_or_404(Listing.objects.select_for_update(), pk=pk, status="active", seller__in=verified_shops())
    if action == "save":
        if request.POST.get("saved") == "true":
            SavedItem.objects.get_or_create(listing=listing, user=request.user)
        else:
            SavedItem.objects.filter(listing=listing, user=request.user).delete()
    elif action == "remove" and listing.seller_id == request.user.pk:
        trades.close_listing(listing, "The owner removed this listing.")
        record(request.user, "Removed own listing", listing.title)

    elif action == "report" and listing.seller_id != request.user.pk:
        picked = request.POST.get("reason", "")[:255]
        reason = {"Suspicious or scam activity": "scam", "Fake or misleading photos": "misleading",
                  "Item condition is not as described": "misleading", "Prohibited item": "prohibited"}.get(picked, "other")
        Report.objects.create(listing=listing, reporter=request.user, reported_user=listing.seller,
                              reason=reason, details=picked)
        record(request.user, "Reported listing", listing.title, picked)
    elif action == "offer" and listing.seller_id != request.user.pk:
        if trades.blocked(request.user, listing.seller):
            return problem("Offers between these accounts are unavailable.")
        kind = request.POST.get("kind")
        value = request.POST.get("value", "").strip()
        offer = Offer(listing=listing, buyer=request.user, offer_type=kind)
        if Offer.objects.filter(listing=listing, buyer=request.user, status__in=Offer.ACTIVE_STATUSES).exists():
            return problem("You already have an open offer for this item.")
        try:
            if kind == "cash" and listing.is_for_sale:
                offer.amount = forms.DecimalField(min_value=0.01, max_digits=9, decimal_places=2).clean(value)
            elif kind == "swap" and listing.is_for_trade:
                if request.POST.get("swap_id"):
                    offer.offered_listing = get_object_or_404(Listing, seller=request.user, pk=request.POST["swap_id"], status="active", listing_type__in=("trade","both"))
                else:
                    offer.message = forms.CharField(max_length=300).clean(value)
                    offer.swap_photo = forms.ImageField().clean(request.FILES.get("photo"))
                    if offer.swap_photo.size > 5*1024*1024:
                        return problem("Choose a smaller photo.")
            else:
                return problem("Choose an offer type available for this listing.")
        except forms.ValidationError as exc:
            return problem(exc.messages[0])
        offer.save()
        trades.tell(offer, "New offer", f"From {request.user.display_name}", only=listing.seller)
        record(request.user, "Sent offer", listing.title, offer.get_offer_type_display())
        Meetup.objects.create(offer=offer, proposed_by=request.user, location=request.POST.get("spot","")[:60] or listing.meetup_spot,
                              scheduled_at=None)
    else:
        return problem("This action is unavailable.")
    return JsonResponse({"ok": True})


def close_competing_offers(deal, items):
    """After a successful handover, close competing offers on either side of a swap."""
    competing = Offer.objects.select_for_update().filter(
        Q(listing__in=items) | Q(offered_listing__in=items), status__in=Offer.OPEN_STATUSES
    ).select_related("listing")
    participants = {deal.buyer_id, deal.listing.seller_id}
    alerts = []
    ids = []
    for offer in competing:
        ids.append(offer.pk)
        for recipient in {offer.buyer_id, offer.listing.seller_id} - participants:
            reason = ("The seller traded this item with another student." if recipient == offer.buyer_id
                      else "The item offered in this swap was traded elsewhere.")
            alerts.append(Notification(user_id=recipient, kind=Notification.Kind.OFFER,
                                       title="Offer closed", body=f"{offer.listing.title} - {reason}"[:255],
                                       url=reverse("offers") + "#closed"))
    Offer.objects.filter(pk__in=ids).update(status=Offer.Status.TRADED_ELSEWHERE, updated_at=timezone.now())
    Meetup.objects.filter(offer_id__in=ids).update(status="cancelled")
    Notification.objects.bulk_create(alerts)


@student_required
@require_POST
@transaction.atomic
def deal_action(request, pk):
    user = request.user
    deal = get_object_or_404(Offer.objects.select_for_update().filter(Q(buyer=user) | Q(listing__seller=user)), pk=pk)
    seller = deal.listing.seller_id == user.pk
    action = request.POST.get("action")
    items = Listing.objects.select_for_update().filter(pk__in=[deal.listing_id, deal.offered_listing_id])
    if deal.status in Offer.ACTIVE_STATUSES:
        list(items.order_by("pk"))
    if deal.status in Offer.OPEN_STATUSES and action == "reconfirm":
        field = "seller_reconfirm" if seller else "buyer_reconfirm"
        if not getattr(deal, field) or deal.held:
            return problem("This confirmation is unavailable.")
        setattr(deal, field, False)
        deal.save(update_fields=[field, "updated_at"])
        trades.tell(deal, "Updated listing confirmed", only=deal.other_party(user))
        return JsonResponse({"ok": True})
    if deal.status == "accepted" and action == "cancelled":
        reason = request.POST.get("reason", "").strip()[:220]
        if not reason:
            return problem("Give a reason for cancelling the meetup.")
        trades.cancel(deal, reason)
        record(user, "Cancelled meetup", deal.listing.title, reason)
        return JsonResponse({"ok": True})
    if deal.status == "accepted" and action in ("schedule", "confirm_time", "reject_time"):
        meet = deal.meetup
        if action == "schedule":
            try:
                date = forms.DateTimeField().clean(request.POST.get("time"))
                spot = forms.ChoiceField(choices=Listing.MEETUP_SPOTS).clean(request.POST.get("spot"))
            except forms.ValidationError:
                return problem("Choose a valid meetup time and place.")
            if date <= timezone.now():
                return problem("Choose a future time.")
            meet.proposed_time, meet.proposed_spot, meet.proposed_by = date, spot, user
            title = "New meetup proposal"
        else:
            if not meet.proposed_time or meet.proposed_by == user:
                return problem("Only the other student can respond to a proposal.")
            if action == "confirm_time":
                if meet.proposed_time <= timezone.now():
                    return problem("That time has passed. Propose another time.")
                meet.scheduled_at, meet.location = meet.proposed_time, meet.proposed_spot
                meet.reminder_sent = False
                title = "Meetup confirmed"
            else:
                title = "Meetup proposal declined"
            meet.proposed_time, meet.proposed_spot = None, ""
        meet.save()
        trades.tell(deal, title, only=deal.other_party(user))
        return JsonResponse({"ok": True})
    if deal.status == "completed" and action == "resubmit" and seller:
        meet = deal.meetup
        if meet.evidence != "retry":
            return problem("No replacement was requested.")
        try:
            photo = forms.ImageField().clean(request.FILES.get("photo"))
        except forms.ValidationError:
            return problem("Please upload an image.")
        if photo.size > 5*1024*1024:
            return problem("Choose a photo under 5 MB.")
        photo.name = uuid4().hex + "." + photo.image.format.lower()
        previous = meet.handover_photo
        meet.handover_photo, meet.evidence, meet.review_note = photo, "pending", ""
        transaction.on_commit(lambda: previous.delete(save=False), robust=True)
        meet.save()
        record(user, "Replaced handover proof", deal.listing.title)
        return JsonResponse({"ok": True})
    if deal.status == "pending" and seller and action == "accepted":
        if deal.buyer_reconfirm or deal.seller_reconfirm:
            return problem("The changed listing must be confirmed first.")
        if not verified_shops().filter(pk=deal.buyer_id).exists() or trades.blocked(user, deal.buyer):
            return problem("This participant is unavailable.")
        if items.exclude(status="active").exists():
            return problem("An item is no longer available.")
        items.update(status="reserved")
        meetup, _ = Meetup.objects.get_or_create(offer=deal, defaults=dict(proposed_by=user, scheduled_at=None))
        meetup.new_code()
    elif deal.status in Offer.OPEN_STATUSES and ((seller and action == "declined") or (not seller and action == "cancelled")):
        Meetup.objects.filter(offer=deal).update(status="cancelled")
    elif deal.status == "accepted" and action == "completed":
        meetup, _ = Meetup.objects.get_or_create(offer=deal, defaults=dict(proposed_by=user, scheduled_at=None))
        if not seller:
            return problem("The seller completes the trade by entering your meetup code.")
        if items.exclude(status="reserved").exists() or not verified_shops().filter(pk=deal.buyer_id).exists():
            return problem("This trade is no longer available.")
        if meetup.code_attempts >= Meetup.MAX_CODE_ATTEMPTS:
            return problem("Too many wrong codes. Ask the buyer to get a new one.")
        try:
            photo = forms.ImageField().clean(request.FILES.get("photo"))
        except forms.ValidationError:
            return problem("Add a photo of the handover.")
        if photo.size > 5*1024*1024:
            return problem("Choose a photo under 5 MB.")
        if not meetup.code or not secrets.compare_digest(request.POST.get("code", "").strip().encode(), meetup.code.encode()):
            meetup.code_attempts += 1
            meetup.save(update_fields=["code_attempts"])
            record(user, "Wrong meetup code", deal.listing.title, f"Attempt {meetup.code_attempts}", category="security")
            return problem("That code does not match. Check the buyer's screen.")
        photo.name = uuid4().hex + "." + photo.image.format.lower()
        meetup.handover_photo = photo
        meetup.completed_at = timezone.now()
        meetup.proposed_time = None
        pair = Q(buyer=deal.buyer, listing__seller=user) | Q(buyer=user, listing__seller=deal.buyer)
        if Offer.objects.filter(pair, status="completed", updated_at__gte=timezone.now()-timedelta(days=7)).count() >= 2:
            meetup.evidence = "flagged"
            meetup.review_note = "Repeated exchanges within seven days. Check the handover."
        meetup.status = "completed"
        meetup.buyer_confirmed = meetup.seller_confirmed = True
        meetup.save()
        items.update(status="sold")
        close_competing_offers(deal, items)
    elif deal.status == "accepted" and action == "new_code" and not seller:
        meetup, _ = Meetup.objects.get_or_create(offer=deal, defaults=dict(proposed_by=user, scheduled_at=None))
        meetup.new_code()
        record(user, "New meetup code", deal.listing.title)
        return JsonResponse({"ok":True})
    elif deal.status in ("accepted", "completed") and action == "problem":
        reason = request.POST.get("reason")
        if reason not in Dispute.Reason.values:
            return problem("Choose what went wrong.")
        meetup, _ = Meetup.objects.get_or_create(offer=deal, defaults=dict(proposed_by=user, scheduled_at=None))
        if meetup.disputes.filter(raised_by=user, status="open").exists():
            return problem("You already reported this trade. Staff are reviewing it.")
        Dispute.objects.create(meetup=meetup, raised_by=user, reason=reason,
                               details=request.POST.get("details", "").strip()[:500])
        record(user, "Reported a trade problem", deal.listing.title, Dispute.Reason(reason).label)
        return JsonResponse({"ok":True})
    elif deal.status == "completed" and action == "rate":
        stars = request.POST.get("stars")
        if stars not in ("1","2","3","4","5") or not hasattr(deal,"meetup"):
            return problem("Choose one to five stars for a completed meetup.")
        if timezone.now() >= trades.deadline(deal.meetup, deal):
            return problem("The review window has closed.")
        comment = request.POST.get("comment", "").strip()[:300]
        if len(comment) < 5:
            return problem("Write a short comment about the exchange.")
        review = {"ratee": deal.other_party(user), "stars": int(stars), "comment": comment}
        photo = request.FILES.get("review_photo")
        if photo:
            if photo.size > 5 * 1024 * 1024:
                return problem("Choose a review photo up to 5 MB.")
            try:
                photo = forms.ImageField().clean(photo)
            except forms.ValidationError:
                return problem("Choose a valid review photo.")
            if photo.image.format not in ("JPEG", "PNG", "WEBP"):
                return problem("Choose a JPEG, PNG or WebP photo.")
            photo.name = uuid4().hex + "." + photo.image.format.lower()
            review["photo"] = photo
        _, created = Rating.objects.get_or_create(meetup=deal.meetup, rater=user, defaults=review)
        if not created:
            return problem("You already reviewed this trade. Submitted reviews cannot be edited.")
        trades.tell(deal, "New trade review", "Reviews open after both students post or the deadline passes.",
                    only=deal.other_party(user), section="completed" if deal.meetup.ratings.count() == 2 else "review")
        record(user, "Posted review", deal.listing.title, f"{stars} stars")
        return JsonResponse({"ok":True})
    else:
        return problem("This action is unavailable.")
    deal.status = action
    deal.save(update_fields=["status","updated_at"])
    if action == "completed":
        trades.tell(deal, "Trade completed", "You can now leave a review.", section="review")
    else:
        trades.tell(deal, f"Offer {action}", only=deal.other_party(user),
                    section="closed" if action in ("cancelled", "declined") else None)
    record(user, "Trade completed" if action == "completed" else f"Offer {action}", deal.listing.title)
    return JsonResponse({"ok":True})


@login_required
def handover_photo(request, pk):
    if not request.user.is_staff:
        raise Http404
    deal = get_object_or_404(Offer, pk=pk)
    meetup = getattr(deal, "meetup", None)
    if not meetup or not meetup.handover_photo or not meetup.handover_photo.storage.exists(meetup.handover_photo.name):
        raise Http404
    record(request.user, "Viewed handover photo", deal.listing.title)
    return FileResponse(meetup.handover_photo.open("rb"), headers={"Cache-Control": "private, no-store"})


@student_required
def notifications(request):
    items = Paginator(request.user.notifications.order_by("-created_at", "-pk"), 25).get_page(request.GET.get("page"))
    request.user.notifications.filter(pk__in=[n.pk for n in items], is_read=False).update(is_read=True)
    return render(request, "core/notifications.html", {"items": items})


@student_required
def connections(request, pk, group):
    person = get_object_or_404(verified_shops(), pk=pk)
    if group == "followers":
        shops = verified_shops().filter(following_links__shop=person)
    elif group == "following":
        shops = verified_shops().filter(follower_links__follower=person)
    else:
        raise Http404
    shops = shops.annotate(active_count=Count("listings", filter=Q(listings__status="active")),
                           followed=Exists(Follow.objects.filter(follower=request.user, shop=OuterRef("pk"))))
    return render(request, "core/connections.html", {"person": person, "group": group,
        "page": Paginator(shops.order_by("first_name", "pk"), 20).get_page(request.GET.get("page"))})


@student_required
@require_POST
def renew(request, pk):
    Listing.objects.filter(pk=pk, seller=request.user, status="expired").update(status="active", updated_at=timezone.now())
    return redirect("my_listings")


@student_required
@require_POST
def report_review(request, pk):
    review = get_object_or_404(Rating.objects.public().exclude(rater=request.user), pk=pk)
    Report.objects.get_or_create(review=review, reporter=request.user, status="open", defaults={
        "reported_user": review.rater, "reason": "other", "details": "Reported review or photo"})
    return redirect("student_shop", pk=review.ratee_id)
