from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User, VerificationRequest


@admin.register(User)
class SwappiUserAdmin(UserAdmin):
    list_display = ("email", "first_name", "last_name", "student_id", "verification_status", "is_staff")
    list_filter = ("verification_status", "is_staff", "is_active")
    search_fields = ("email", "first_name", "last_name", "student_id")
    ordering = ("email",)
    add_fieldsets = UserAdmin.add_fieldsets + (
        ("Student account", {"fields": ("email", "first_name", "last_name")}),
    )
    fieldsets = UserAdmin.fieldsets + (
        ("WMSU student", {"fields": ("student_id", "college", "course", "year_level", "bio", "avatar",
                                     "verification_status")}),
    )


@admin.register(VerificationRequest)
class VerificationRequestAdmin(admin.ModelAdmin):
    list_display = ("user", "student_id", "status", "created_at", "reviewed_by")
    list_filter = ("status",)
    search_fields = ("user__email", "student_id")
