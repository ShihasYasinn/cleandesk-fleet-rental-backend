"""URL routes for analytics and role-based dashboard endpoints."""

from django.urls import path

from analytics.views import (
    BranchSummaryDashboardView,
    CoordinatorDashboardView,
    SuperadminDashboardView,
)

app_name = "analytics"

urlpatterns = [
    path("superadmin-dashboard/", SuperadminDashboardView.as_view(), name="superadmin-dashboard"),
    path("branch-summary/", BranchSummaryDashboardView.as_view(), name="branch-summary"),
    path("manager-dashboard/", BranchSummaryDashboardView.as_view(), name="manager-dashboard"),
    path("coordinator-dashboard/", CoordinatorDashboardView.as_view(), name="coordinator-dashboard"),
]
