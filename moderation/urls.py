from django.contrib.auth.views import LogoutView
from django.urls import path

from . import staff_accounts, views

app_name = "moderation"

urlpatterns = [
    path("login/", views.StaffLoginView.as_view(), name="login"),
    path("logout/", LogoutView.as_view(next_page="moderation:login"), name="logout"),
    path("", views.dashboard, name="dashboard"),
    path("verification/", views.verification_queue, name="verification_queue"),
    path("verification/<int:pk>/", views.verification_decide, name="verification_decide"),
    path("verification/<int:pk>/proof/", views.verification_proof, name="verification_proof"),
    path("reports/", views.report_queue, name="report_queue"),
    path("reports/<int:pk>/", views.report_decide, name="report_decide"),
    path("audit/", views.audit_log, name="audit_log"),
    path("accounts/", staff_accounts.staff_list, name="staff_list"),
    path("accounts/<int:pk>/", staff_accounts.staff_action, name="staff_action"),
    path("set-password/<uidb64>/<token>/", staff_accounts.SetPasswordView.as_view(), name="set_password"),
    path("students/", views.students, name="students"),
    path("handovers/<int:pk>/", views.evidence, name="evidence"),
    path("handovers/", views.handovers, name="handovers"),
    path("disputes/", views.dispute_queue, name="dispute_queue"),
    path("disputes/<int:pk>/", views.dispute_decide, name="dispute_decide"),
]
