import logging
import time
from math import ceil
from smtplib import SMTPException, SMTPAuthenticationError, SMTPRecipientsRefused

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordResetForm, SetPasswordForm
from django.contrib.auth.views import PasswordResetConfirmView, PasswordResetView
from django.core import signing
from django.core.cache import cache
from django.core.mail import send_mail
from django.shortcuts import redirect, render
from django.urls import reverse, reverse_lazy
from django.views.decorators.http import require_http_methods

from accounts.forms import validate_student_password
from accounts.models import User


EMAIL_SALT = "swappi.student-email.v1"
RESEND_SECONDS = 60
logger = logging.getLogger(__name__)


def resend_key(user):
    return f"confirmation-resend:{user.pk}"


def send_confirmation(request):
    user = request.user
    key = resend_key(user)
    if not cache.add(key, time.time() + RESEND_SECONDS, RESEND_SECONDS):
        messages.info(request, "Please wait for the countdown to finish before requesting another link.")
        return
    token = signing.dumps([user.pk, user.email], salt=EMAIL_SALT)
    url = request.build_absolute_uri(reverse("confirm_email", args=[token]))
    failure = "Email delivery failed. Check your connection and retry."
    try:
        sent = send_mail("Verify your Swappi email", f"Sign in to your Swappi account and confirm your email within 24 hours.\n\n{url}",
                         settings.DEFAULT_FROM_EMAIL, [user.email])
    except (SMTPException, OSError) as exc:
        logger.warning("Verification email failed: %s (SMTP %s)", type(exc).__name__, getattr(exc, "smtp_code", "unknown"))
        if isinstance(exc, SMTPAuthenticationError):
            failure = "Swappi could not sign in to its email service. Contact staff before retrying."
        elif isinstance(exc, SMTPRecipientsRefused):
            failure = "The email service rejected this address. Check your WMSU email or contact staff."
        sent = 0
    if not sent:
        cache.delete(key)
        messages.error(request, failure)
    elif settings.MAILERS["default"]["BACKEND"].endswith("console.EmailBackend"):
        messages.info(request, "Local email mode is active. Open the link in the Django terminal.")
    else:
        messages.success(request, "The sending server accepted your email. Check your inbox and spam folder.")


@login_required
@require_http_methods(["GET", "POST"])
def verify_email(request):
    user = request.user
    if user.is_staff or user.email_confirmed or user.is_verified:
        return redirect("enrollment")
    if request.method == "POST":
        send_confirmation(request)
        return redirect("verify_email")
    deadline = cache.get(resend_key(user), 0)
    remaining = max(0, ceil(deadline - time.time()))
    return render(request, "core/verify_email.html", {"step": 2, "resend_seconds": remaining})


@login_required
@require_http_methods(["GET", "POST"])
def confirm_email(request, token):
    user = request.user
    if user.is_staff:
        return redirect("moderation:dashboard")
    try:
        identity = signing.loads(token, salt=EMAIL_SALT, max_age=86400)
    except signing.BadSignature:
        identity = None
    valid = identity == [user.pk, user.email] and not user.email_confirmed
    if valid and request.method == "POST":
        User.objects.filter(pk=user.pk, email=user.email, email_confirmed=False).update(email_confirmed=True)
        return redirect("enrollment")
    return render(request, "core/confirm_email.html", {"step": 2, "valid": valid})


class StudentResetForm(PasswordResetForm):
    def get_users(self, email):
        return (user for user in super().get_users(email) if not user.is_staff)


class StudentSetPasswordForm(SetPasswordForm):
    def clean_new_password1(self):
        return validate_student_password(self.cleaned_data["new_password1"])


class StudentResetView(PasswordResetView):
    form_class = StudentResetForm
    template_name = "core/recovery.html"
    email_template_name = "core/recovery_email.txt"
    subject_template_name = "core/recovery_subject.txt"
    success_url = reverse_lazy("reset_sent")
    extra_context = {"heading": "Reset your password", "button": "Send reset link"}


class StudentResetConfirmView(PasswordResetConfirmView):
    form_class = StudentSetPasswordForm
    template_name = "core/recovery.html"
    success_url = reverse_lazy("reset_complete")
    extra_context = {"heading": "Choose a new password", "button": "Save password"}

    def get_user(self, uidb64):
        user = super().get_user(uidb64)
        return user if user and user.is_active and not user.is_staff else None
