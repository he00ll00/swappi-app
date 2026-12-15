from django.utils import timezone
from . import trades
from functools import wraps

from django.contrib.auth import login
from django.db import IntegrityError, transaction
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods
from accounts.forms import EnrollmentForm, StudentRegistrationForm
from accounts.models import User, VerificationRequest
from moderation.audit import record
from .student_auth import send_confirmation

from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.views import LoginView
from django.core.exceptions import ValidationError
from django.shortcuts import redirect, render
from django.templatetags.static import static
from django.urls import reverse

def splash(request):
    if request.user.is_staff:
        return redirect('moderation:dashboard')
    return render(request, "core/splash.html")


class StudentLoginForm(AuthenticationForm):
    def clean_username(self):
        return self.cleaned_data["username"].strip().lower()

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if user.is_staff:
            raise ValidationError('Use the staff sign-in at /staff/login/.', code='staff_account')


class StudentLoginView(LoginView):
    template_name = 'core/login.html'
    authentication_form = StudentLoginForm
    redirect_authenticated_user = True

    def get_success_url(self):
        if self.request.user.is_staff:
            return reverse('moderation:dashboard')
        if not self.request.user.email_confirmed and not self.request.user.is_verified:
            target = self.get_redirect_url()
            if target.startswith(reverse("verify_email") + "confirm/"):
                return target
            return reverse("verify_email")
        if not self.request.user.is_verified:
            return reverse('enrollment')
        return super().get_success_url()


@sensitive_post_parameters("password1", "password2")
@require_http_methods(["GET", "POST"])
def register(request):
    if request.user.is_authenticated:
        return redirect("moderation:dashboard" if request.user.is_staff else "enrollment")
    form = StudentRegistrationForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                user = form.save()
        except IntegrityError:
            if not User.objects.filter(email__iexact=form.cleaned_data["email"]).exists():
                raise
            form.add_error("email", "An account already uses this email. Try logging in.")
        else:
            record(user, "Created account", user.email)
            login(request, user)
            send_confirmation(request)
            return redirect("verify_email")
    return render(request, "core/register.html", {"form": form, "step": 1})


@login_required
@require_http_methods(["GET", "POST"])
@transaction.atomic
def enrollment(request):
    user = User.objects.select_for_update().get(pk=request.user.pk)
    if user.is_staff or user.is_verified:
        return redirect("moderation:dashboard" if user.is_staff else "discover")
    if not user.email_confirmed:
        return redirect("verify_email")
    latest = user.verification_requests.order_by("-created_at", "-pk").first()
    can_submit = user.verification_status in (User.Verification.UNVERIFIED, User.Verification.NEEDS_INFO)
    form = EnrollmentForm(request.POST if request.method == "POST" else None, request.FILES if request.method == "POST" else None,
                          email=user.email, initial={"student_id": latest.student_id if latest else user.student_id})
    if can_submit and request.method == "POST" and form.is_valid():
        # A replacement supersedes the proof previously returned for correction.
        if latest and latest.status == VerificationRequest.Status.NEEDS_INFO:
            latest.student_id = form.cleaned_data["student_id"]
            latest.enrollment_proof = form.cleaned_data["enrollment_proof"]
            latest.status = VerificationRequest.Status.PENDING
            latest.admin_note = ""
            latest.reviewed_by = latest.reviewed_at = None
            latest.save()
        else:
            VerificationRequest.objects.create(user=user, **form.cleaned_data)
        user.verification_status = User.Verification.PENDING
        user.save(update_fields=["verification_status"])
        record(user, "Submitted enrollment proof", user.email)
        return redirect("enrollment")
    return render(request, "core/enrollment.html", {"form": form, "can_submit": can_submit, "latest": latest, "step": 3 if can_submit else 4})


def student_required(view):
    @login_required
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if request.user.is_staff:
            return redirect('moderation:dashboard')
        if request.user.restricted:
            return redirect("restriction")
        if request.user.is_verified and request.user.renewal_due and request.user.renewal_due <= timezone.localdate():
            trades.maintain()
            request.user.refresh_from_db()
        if not request.user.is_verified:
            return redirect('enrollment')
        return view(request, *args, **kwargs)

    return wrapped


def _listings(user):
    from listings.models import Listing
    from .market import listing_rows
    return listing_rows(Listing.objects.filter(status="active", seller__in=trades.eligible()).exclude(seller=user))


@student_required
def discover(request):
    return render(request, "core/discover.html", {"listings": _listings(request.user), "active": "discover"})


@student_required
def offers(request):
    return render(request, "core/offers.html", {"active": "offers"})


@student_required
def matches(request):
    return render(request, "core/matches.html", {"listings": _listings(request.user), "active": "matches"})


@student_required
def create_listing(request):
    return render(request, "core/create.html", {"active": "create"})



@student_required
def my_listings(request):
    return render(request, "core/mylistings.html", {"active": "mylistings",
        "expired": request.user.listings.filter(status="expired")})


@student_required
def saved(request):
    from .market import listing_rows
    from listings.models import Listing
    saved_items = Listing.objects.filter(saves__user=request.user)
    rows = listing_rows(saved_items.filter(seller__in=trades.eligible()).exclude(status__in=["removed", "draft"]))
    visible = {item["id"] for item in rows}
    rows.extend({"id": pk, "status": "unavailable", "title": "Unavailable listing"}
                for pk in saved_items.values_list("pk", flat=True) if pk not in visible)
    return render(request, "core/saved.html", {"listings": rows, "active": "saved"})


@login_required
def restriction(request):
    if not request.user.restricted:
        return redirect("discover")
    if request.method == "POST":
        text = request.POST.get("appeal", "").strip()[:500]
        if text and not request.user.appeal:
            request.user.appeal = text
            request.user.save(update_fields=["appeal"])
            record(request.user, "Appealed restriction", request.user.email)
        return redirect("restriction")
    return render(request, "core/restriction.html")


@student_required
@require_http_methods(["POST"])
@transaction.atomic
def deactivate(request):
    from django.contrib.auth import logout
    if not request.user.check_password(request.POST.get("password", "")):
        return render(request, "core/deactivate.html", {"error": "Enter your current password."})
    trades.pause_account(request.user)
    request.user.is_active = False
    request.user.save(update_fields=["is_active"])
    record(request.user, "Deactivated account", request.user.email)
    logout(request)
    return redirect("login")
