"""Student settings: profile photo and bio."""
from django import forms
from django.core.files.uploadedfile import UploadedFile
from django.shortcuts import redirect, render

from accounts.models import User
from .views import student_required


class ProfileForm(forms.ModelForm):
    remove_avatar = forms.BooleanField(required=False)

    class Meta:
        model = User
        # Name, email and verification stay fixed: other students rely on them.
        fields = ("avatar", "bio")
        widgets = {"avatar": forms.FileInput(attrs={"accept": "image/*"}),
                   "bio": forms.Textarea(attrs={"rows": 4})}

    def clean_avatar(self):
        avatar = self.cleaned_data.get("avatar")
        if isinstance(avatar, UploadedFile) and avatar.size > 5*1024*1024:
            raise forms.ValidationError("Choose a photo under 5 MB.")
        return avatar


@student_required
def settings_page(request):
    # A separate copy, so a rejected upload never changes the avatar shown in the page chrome.
    person = User.objects.get(pk=request.user.pk)
    old = person.avatar.name
    form = ProfileForm(request.POST or None, request.FILES or None, instance=person)
    if request.method == "POST" and form.is_valid():
        if form.cleaned_data["remove_avatar"] and "avatar" not in request.FILES:
            person.avatar = ""
        person.save(update_fields=["avatar", "bio"])
        if old and old != person.avatar.name:
            person.avatar.storage.delete(old)
        return redirect("/settings/?saved=1")
    return render(request, "core/settings.html",
                  {"form": form, "saved": request.GET.get("saved"), "active": "settings"})
