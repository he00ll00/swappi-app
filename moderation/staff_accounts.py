"""Staff are added by the main admin, never by self-registration."""
from functools import wraps
from uuid import uuid4

from django import forms
from django.contrib import messages
from django.contrib.auth.tokens import default_token_generator
from django.contrib.auth.views import PasswordResetConfirmView
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from django.views.decorators.http import require_POST

from accounts.models import User
from .audit import record
from .views import queue_counts, staff_required


def admin_only(view):
    @staff_required
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not request.user.is_superuser:
            raise PermissionDenied
        return view(request, *args, **kwargs)

    return wrapped


class NewStaffForm(forms.Form):
    first_name = forms.CharField(max_length=150)
    last_name = forms.CharField(max_length=150)
    email = forms.EmailField(label="Work email")

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if email.rsplit("@", 1)[-1] != "wmsu.edu.ph":
            raise forms.ValidationError("Use a @wmsu.edu.ph email address.")
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account already uses this email.")
        return email


def _setup_link(request, person):
    """A one-time link: it stops working once used, or after the reset timeout."""
    return request.build_absolute_uri(reverse("moderation:set_password", args=[
        urlsafe_base64_encode(force_bytes(person.pk)), default_token_generator.make_token(person)]))


@admin_only
def staff_list(request):
    form = NewStaffForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        person = User(username=uuid4().hex, is_staff=True, **form.cleaned_data)
        # A random password nobody knows: the setup link is the only way in.
        person.set_password(uuid4().hex + uuid4().hex)
        person.save()
        record(request.user, "Added staff account", person.email)
        request.session["setup_link"] = [person.email, _setup_link(request, person)]
        return redirect("moderation:staff_list")
    link = request.session.pop("setup_link", None)  # shown once
    return render(request, "moderation/staff_accounts.html", {
        **queue_counts(), "section": "staff", "form": form, "link": link,
        "people": User.objects.filter(is_staff=True).order_by("-is_superuser", "first_name")})


@admin_only
@require_POST
def staff_action(request, pk):
    # The main admin cannot be switched off or re-linked from this page.
    person = get_object_or_404(User, pk=pk, is_staff=True, is_superuser=False)
    action = request.POST.get("action")
    if action in ("deactivate", "reactivate"):
        person.is_active = action == "reactivate"
        person.save(update_fields=["is_active"])
        record(request.user, f"{action.title()}d staff account", person.email)
        messages.success(request, f"{person.email} {action}d.")
    elif action == "link" and person.is_active:
        record(request.user, "Created password setup link", person.email)
        request.session["setup_link"] = [person.email, _setup_link(request, person)]
    return redirect("moderation:staff_list")


class SetPasswordView(PasswordResetConfirmView):
    template_name = "moderation/set_password.html"
    success_url = reverse_lazy("moderation:login")

    def form_valid(self, form):
        response = super().form_valid(form)
        record(form.user, "Set own password", form.user.email, category="security", request=self.request)
        messages.success(self.request, "Password saved. Sign in with it now.")
        return response
