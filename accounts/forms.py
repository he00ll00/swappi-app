import re
from uuid import uuid4

from django import forms
from django.contrib.auth.forms import UserCreationForm

from .models import User


def student_id_from_email(email):
    match = re.fullmatch(r"[a-z]{2}([0-9]{4})([0-9]{5})@wmsu[.]edu[.]ph", email.lower())
    return "-".join(match.groups()) if match else None


def validate_student_password(password):
    missing = [rule for rule, met in (
        ("lowercase and uppercase letters", any(c.islower() for c in password) and any(c.isupper() for c in password)),
        ("a number", any(c.isdigit() for c in password)),
        ("a symbol", any(not c.isalnum() and not c.isspace() for c in password)),
    ) if not met]
    if missing:
        raise forms.ValidationError("Add " + ", ".join(missing) + ".")
    return password


class EnrollmentForm(forms.Form):
    student_id = forms.CharField(label="Student ID number", max_length=20)
    enrollment_proof = forms.ImageField(label="Certificate of Registration (COR)",
        help_text="Upload a clear JPEG or PNG of your current COR, up to 5 MB.",
        widget=forms.FileInput(attrs={"accept": "image/jpeg,image/png"}))

    def __init__(self, *args, email, **kwargs):
        super().__init__(*args, **kwargs)
        expected = student_id_from_email(email)
        if expected:
            self.initial["student_id"] = expected
            self.fields["student_id"].disabled = True

    def clean_enrollment_proof(self):
        proof = self.cleaned_data["enrollment_proof"]
        if proof.size > 5 * 1024 * 1024 or proof.image.format not in ("JPEG", "PNG"):
            raise forms.ValidationError("Choose a JPEG or PNG image up to 5 MB.")
        proof.name = uuid4().hex + (".jpg" if proof.image.format == "JPEG" else ".png")
        return proof


class StudentRegistrationForm(UserCreationForm):
    first_name = forms.CharField(max_length=150, widget=forms.TextInput(attrs={"autocomplete": "given-name"}))
    last_name = forms.CharField(max_length=150, widget=forms.TextInput(attrs={"autocomplete": "family-name"}))
    email = forms.EmailField(label="WMSU email", widget=forms.EmailInput(attrs={"autocomplete": "email"}))

    class Meta:
        model = User
        fields = ("first_name", "last_name", "email")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # start at the top of the form, not on the email (the username field)
        self.fields["email"].widget.attrs.pop("autofocus", None)
        self.fields["first_name"].widget.attrs["autofocus"] = True

    def clean_password1(self):
        password = self.cleaned_data.get("password1") or ""
        return validate_student_password(password)

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if not student_id_from_email(email):
            raise forms.ValidationError("Enter two letters, your four-digit entry year and five-digit student number, followed by @wmsu.edu.ph.")
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account already uses this email. Try logging in.")
        return email

    def save(self, commit=True):
        self.instance.username = uuid4().hex
        return super().save(commit=commit)
