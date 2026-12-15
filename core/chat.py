"""Traderie-style messaging: one conversation per offer, between its two students."""
from django.db.models import Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from offers.models import Message, Offer
from . import trades
from moderation.models import Report
from .market import cover_url, problem, trust_profile
from .views import student_required

# Once a trade is over (completed, declined, cancelled or withdrawn) its chat is
# archived: the history stays readable but takes no new messages.
OPEN_FOR_CHAT = list(Offer.ACTIVE_STATUSES)


def my_offers(user):
    return Offer.objects.filter(Q(buyer=user) | Q(listing__seller=user)).select_related(
        "listing__seller", "buyer", "offered_listing")


def unread_count(user):
    return Message.objects.filter(
        Q(offer__buyer=user) | Q(offer__listing__seller=user), is_read=False,
        offer__status__in=OPEN_FOR_CHAT).exclude(sender=user).count()


def message_rows(offer, user, after=0):
    """Messages newer than `after`; whatever the other student sent is now read."""
    found = list(offer.messages.filter(pk__gt=after))
    offer.messages.filter(pk__in=[m.pk for m in found], is_read=False).exclude(sender=user).update(is_read=True)
    return [dict(id=m.pk, mine=m.sender_id == user.pk, body=m.body,
                 at=timezone.localtime(m.created_at).strftime("%b %d, %I:%M %p")) for m in found]


def summary(offer):
    if offer.offer_type == "cash":
        return f"₱{offer.amount:,.0f} cash" if offer.amount is not None else "Cash offer"
    return f"Swap: {offer.offered_listing or offer.message or 'item'}"


@student_required
def ping(request):
    """Keeps an open tab counted as online; the middleware does the recording."""
    return HttpResponse(status=204)


@student_required
def inbox(request, pk=None):
    user = request.user
    current = get_object_or_404(my_offers(user), pk=pk) if pk else None
    thread = None
    if current:
        other = current.other_party(user)
        blocked = trades.blocked(user, other)
        thread = dict(blocked=blocked, blocked_by_me=user.blocked.filter(pk=other.pk).exists(),
            offer=current, other=other, trust=trust_profile(other), summary=summary(current),
            photo=cover_url(current.listing), messages=message_rows(current, user),
            item_photo=current.swap_photo.url if current.swap_photo
            else cover_url(current.offered_listing) if current.offered_listing else None,
            can_decide=current.status == "pending" and current.listing.seller_id == user.pk and not (
                current.held or current.buyer_reconfirm or current.seller_reconfirm or blocked),
            open=current.status in OPEN_FOR_CHAT and not blocked)

    archived = current.status not in OPEN_FOR_CHAT if current else request.GET.get("view") == "archived"
    conversations = []
    for offer in my_offers(user).prefetch_related("messages", "listing__photos"):
        history = list(offer.messages.all())
        closed = offer.status not in OPEN_FOR_CHAT
        # Declined or cancelled offers nobody wrote about would only clutter the archive.
        if closed != archived or (closed and not history and offer.status != "completed" and offer != current):
            continue
        last = history[-1] if history else None
        conversations.append(dict(
            offer=offer, other=offer.other_party(user), photo=cover_url(offer.listing),
            preview=last.body if last else summary(offer),
            when=last.created_at if last else offer.created_at,
            unread=sum(1 for m in history if not m.is_read and m.sender_id != user.pk)))
    conversations.sort(key=lambda c: c["when"], reverse=True)

    return render(request, "core/messages.html",
                  {"conversations": conversations, "thread": thread, "archived": archived, "active": "messages"})


@student_required
def poll(request, pk):
    offer = get_object_or_404(my_offers(request.user), pk=pk)
    after = request.GET.get("after", "0")
    return JsonResponse({"blocked": trades.blocked(request.user, offer.other_party(request.user)), "messages": message_rows(offer, request.user, int(after) if after.isdigit() else 0),
                         "status": offer.status,
                         "online": offer.other_party(request.user).is_online,
                         "presence": offer.other_party(request.user).presence_label})


@student_required
@require_POST
def send(request, pk):
    offer = get_object_or_404(my_offers(request.user), pk=pk)
    if trades.blocked(request.user, offer.other_party(request.user)):
        return problem("Messaging is blocked.")
    body = request.POST.get("body", "").strip()
    if offer.status not in OPEN_FOR_CHAT:
        return problem("This offer is closed, so you can no longer message about it.")
    if not body or len(body) > 1000:
        return problem("Write a message of up to 1000 characters.")
    Message.objects.create(offer=offer, sender=request.user, body=body)
    return JsonResponse({"ok": True})


@student_required
@require_POST
def safety(request, pk):
    from django.shortcuts import redirect
    offer = get_object_or_404(my_offers(request.user), pk=pk)
    other = offer.other_party(request.user)
    action = request.POST.get("action")
    if action == "block":
        request.user.blocked.add(other)
        request.user.follower_links.filter(follower=other).delete()
        request.user.following_links.filter(shop=other).delete()
    elif action == "unblock":
        request.user.blocked.remove(other)
    elif action == "report":
        Report.objects.get_or_create(conversation=offer, reporter=request.user, status="open", defaults={
            "reported_user": other, "reason": "harassment", "details": "Reported conversation"})
    return redirect("chat", pk=pk)
