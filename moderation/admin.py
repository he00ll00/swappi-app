from django.contrib import admin

from .models import AuditLog, Dispute, Report


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    list_display = ("listing", "reason", "reporter", "status", "created_at")
    list_filter = ("status", "reason")


@admin.register(Dispute)
class DisputeAdmin(admin.ModelAdmin):
    list_display = ("meetup", "reason", "raised_by", "status", "created_at")
    list_filter = ("status", "reason")


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "actor_email", "category", "action", "target")
    list_filter = ("category",)
    search_fields = ("actor_email", "action", "target")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
