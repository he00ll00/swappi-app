"""The audit trail: who did what, and when. Entries are written once and never edited."""
from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed

from .models import AuditLog


def record(actor, action, target="", detail="", category=None, request=None):
    signed_in = actor if actor and actor.is_authenticated else None
    if category is None:
        category = AuditLog.Category.STAFF if signed_in and signed_in.is_staff else AuditLog.Category.STUDENT
    AuditLog.objects.create(
        actor=signed_in, actor_email=signed_in.email if signed_in else "", category=category,
        action=action[:60], target=str(target or "")[:150], detail=str(detail or "")[:255],
        ip=request.META.get("REMOTE_ADDR") or None if request else None)


def _signed_in(sender, request, user, **kwargs):
    record(user, "Signed in", category=AuditLog.Category.SECURITY, request=request)


def _signed_out(sender, request, user, **kwargs):
    if user:
        record(user, "Signed out", category=AuditLog.Category.SECURITY, request=request)


def _failed(sender, credentials, request=None, **kwargs):
    # Only the account that was tried is kept, never the password.
    tried = credentials.get("email") or credentials.get("username") or ""
    record(None, "Failed sign-in", tried, category=AuditLog.Category.SECURITY, request=request)


def connect():
    user_logged_in.connect(_signed_in, dispatch_uid="audit-in")
    user_logged_out.connect(_signed_out, dispatch_uid="audit-out")
    user_login_failed.connect(_failed, dispatch_uid="audit-failed")
