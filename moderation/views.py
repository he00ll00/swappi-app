import csv

from django.contrib import messages
from django.contrib.admin.forms import AdminAuthenticationForm
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.views import LoginView
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.models import User, VerificationRequest
from listings.models import Listing
from notifications.utils import notify
from offers.models import Offer
from .audit import record
from .models import AuditLog, Dispute, Report

staff_required = staff_member_required(login_url="moderation:login")
OPEN_VERIFICATIONS = (VerificationRequest.Status.PENDING, VerificationRequest.Status.NEEDS_INFO)
OPEN_REPORTS = (Report.Status.OPEN, Report.Status.REVIEWING)


class StaffLoginView(LoginView):
    template_name = "moderation/login.html"
    authentication_form = AdminAuthenticationForm
    next_page = "moderation:dashboard"

    def get(self, request, *args, **kwargs):
        if request.user.is_active and request.user.is_staff:
            return redirect(self.get_success_url())
        return super().get(request, *args, **kwargs)


def queue_counts():
    """Shown on the dashboard and as sidebar badges on every staff page."""
    return {
        "pending_verifications": VerificationRequest.objects.filter(status__in=OPEN_VERIFICATIONS).count(),
        "open_reports": Report.objects.filter(status__in=OPEN_REPORTS).count(),
        "open_disputes": Dispute.objects.filter(status=Dispute.Status.OPEN).count(),
    }


@staff_required
def dashboard(request):
    students = User.objects.filter(is_staff=False)
    return render(request, "moderation/dashboard.html", {
        **queue_counts(), "section": "overview",
        "students": students.order_by("-date_joined")[:8],
        "activity": AuditLog.objects.all()[:10],
        "totals": {"verified": students.filter(verification_status=User.Verification.VERIFIED).count(),
                   "listings": Listing.objects.filter(status=Listing.Status.ACTIVE).count(),
                   "trades": Offer.objects.filter(status=Offer.Status.COMPLETED).count()},
    })


@staff_required
def verification_queue(request):
    queue = VerificationRequest.objects.filter(status__in=OPEN_VERIFICATIONS).select_related("user")
    return render(request, "moderation/verification_queue.html", {**queue_counts(), "queue": queue, "section": "verification"})


@staff_required
def verification_proof(request, pk):
    proof = get_object_or_404(VerificationRequest, pk=pk).enrollment_proof
    if not proof:
        raise Http404
    try:
        record(request.user, "Viewed enrollment proof", f"Request #{pk}")
        return FileResponse(proof.open("rb"))
    except FileNotFoundError as error:
        raise Http404 from error


@staff_required
@require_POST
@transaction.atomic
def verification_decide(request, pk):
    req = get_object_or_404(
        VerificationRequest.objects.select_for_update().select_related("user"), pk=pk, status__in=OPEN_VERIFICATIONS
    )
    action = request.POST.get("action")
    note = request.POST.get("note", "")[:255]
    user = req.user
    mapping = {
        "approve": (VerificationRequest.Status.APPROVED, User.Verification.VERIFIED,
                    "You're verified!", "Your WMSU student account is ready."),
        "needs_info": (VerificationRequest.Status.NEEDS_INFO, User.Verification.NEEDS_INFO,
                       "We need a bit more info", note or "Please upload a clearer photo of your COR."),
        "reject": (VerificationRequest.Status.REJECTED, User.Verification.REJECTED,
                   "Verification not approved", note or "We couldn't confirm your current enrollment."),
    }
    if action not in mapping:
        messages.error(request, "Unknown action.")
        return redirect("moderation:verification_queue")
    req.status, user.verification_status, title, body = mapping[action]
    req.admin_note, req.reviewed_by, req.reviewed_at = note, request.user, timezone.now()
    req.save()
    user.save(update_fields=["verification_status"])
    notify(user, "verification", title, body)
    record(request.user, f"Verification: {req.get_status_display()}", user.email, note)
    messages.success(request, f"{user.display_name}: {req.get_status_display()}.")
    return redirect("moderation:verification_queue")


@staff_required
def report_queue(request):
    queue = Report.objects.filter(status__in=OPEN_REPORTS).select_related(
        "listing", "reporter", "reported_user"
    )
    return render(request, "moderation/report_queue.html", {**queue_counts(), "queue": queue, "section": "reports"})


@staff_required
@require_POST
@transaction.atomic
def report_decide(request, pk):
    report = get_object_or_404(Report.objects.select_for_update(), pk=pk, status__in=OPEN_REPORTS)
    action = request.POST.get("action")
    if action == "remove_listing" and report.listing:
        report.listing.status = Listing.Status.REMOVED
        report.listing.save(update_fields=["status", "updated_at"])
        notify(report.listing.seller, "system", "A listing of yours was removed",
               f"“{report.listing.title}” was removed after review: {report.get_reason_display()}.")
        report.status = Report.Status.RESOLVED
        # Offers on a removed item can no longer happen.
        Offer.objects.filter(Q(listing=report.listing) | Q(offered_listing=report.listing),
                             status__in=Offer.OPEN_STATUSES).update(status=Offer.Status.DECLINED)
    elif action == "dismiss":
        report.status = Report.Status.DISMISSED
    elif action == "reviewing":
        report.status = Report.Status.REVIEWING
    else:
        messages.error(request, "Unknown action.")
        return redirect("moderation:report_queue")
    report.resolution_note = request.POST.get("note", "")[:255]
    report.handled_by = request.user
    if report.status in (Report.Status.RESOLVED, Report.Status.DISMISSED):
        report.resolved_at = timezone.now()
    report.save()
    record(request.user, f"Report: {'listing removed' if action == 'remove_listing' else report.get_status_display().lower()}",
           report.listing or report.reported_user, report.resolution_note)
    messages.success(request, "Report updated.")
    return redirect("moderation:report_queue")


@staff_required
def dispute_queue(request):
    queue = Dispute.objects.filter(status=Dispute.Status.OPEN).select_related(
        "meetup__offer__listing", "meetup__offer__buyer", "raised_by"
    )
    return render(request, "moderation/dispute_queue.html", {**queue_counts(), "queue": queue, "section": "disputes"})


@staff_required
@require_POST
@transaction.atomic
def dispute_decide(request, pk):
    dispute = get_object_or_404(Dispute.objects.select_for_update(), pk=pk, status=Dispute.Status.OPEN)
    action = request.POST.get("action")
    if action not in ("resolve", "dismiss"):
        messages.error(request, "Unknown action.")
        return redirect("moderation:dispute_queue")
    dispute.status = Dispute.Status.DISMISSED if action == "dismiss" else Dispute.Status.RESOLVED
    dispute.resolution_note = request.POST.get("note", "")[:255]
    dispute.handled_by, dispute.resolved_at = request.user, timezone.now()
    dispute.save()
    notify(dispute.raised_by, "system", "Your concern was reviewed",
           dispute.resolution_note or dispute.get_status_display())
    record(request.user, f"Dispute: {dispute.get_status_display().lower()}", dispute.meetup.offer.listing, dispute.resolution_note)
    messages.success(request, "Dispute updated.")
    return redirect("moderation:dispute_queue")


def _cell(value):
    """Stop spreadsheet apps from running typed text as a formula."""
    value = str(value or "")
    return "'" + value if value.startswith(("=", "+", "-", "@", "\t", "\r")) else value


@staff_required
def audit_log(request):
    entries = AuditLog.objects.all()
    q = request.GET.get("q", "").strip()
    if q:
        entries = entries.filter(Q(actor_email__icontains=q) | Q(action__icontains=q) | Q(target__icontains=q))
    if request.GET.get("export") == "csv":
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="swappi-audit-log.csv"'
        writer = csv.writer(response)
        writer.writerow(["When", "Who", "Type", "Action", "About", "Detail", "IP"])
        for e in entries[:5000]:
            writer.writerow([timezone.localtime(e.created_at).isoformat(sep=" ", timespec="seconds"), _cell(e.actor_email),
                             e.get_category_display(), _cell(e.action), _cell(e.target), _cell(e.detail), e.ip or ""])
        record(request.user, "Exported audit log")
        return response
    params = request.GET.copy()
    params.pop("page", None)
    params.pop("export", None)
    return render(request, "moderation/audit_log.html", {
        **queue_counts(), "section": "audit", "page": Paginator(entries, 25).get_page(request.GET.get("page")),
        "q": q, "query": params.urlencode()})
