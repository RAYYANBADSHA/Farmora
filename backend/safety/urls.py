from django.urls import path

from .views import (
    AdminReportListView, AdminReportResolveView, BlockListCreateView, ContactMessageView, ReportCreateView, UnblockView,
)

app_name = "safety"

urlpatterns = [
    path("reports/", ReportCreateView.as_view(), name="report-create"),
    path("contact/", ContactMessageView.as_view(), name="contact"),
    path("admin/reports/", AdminReportListView.as_view(), name="admin-reports"),
    path("admin/reports/<uuid:pk>/resolve/", AdminReportResolveView.as_view(), name="admin-report-resolve"),
    path("blocks/", BlockListCreateView.as_view(), name="blocks"),
    path("blocks/<uuid:user_id>/", UnblockView.as_view(), name="unblock"),
]
