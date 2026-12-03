"""Thin class-based API views for role-specific dashboards and branch analytics."""

from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from analytics.services import DashboardService
from commons.services import (
    IsBookingCoordinator,
    IsBranchManager,
    IsSuperAdmin,
)


class SuperadminDashboardView(APIView):
    """Cross-branch system analytics dashboard (Superadmin only)."""

    permission_classes = (IsAuthenticated, IsSuperAdmin)

    def get(self, request: Request, *args, **kwargs) -> Response:
        return DashboardService.get_superadmin_dashboard(request)


class BranchSummaryDashboardView(APIView):
    """Branch KPIs, utilization %, and coordinator leaderboard (Branch Manager)."""

    permission_classes = (IsAuthenticated, IsBranchManager)

    def get(self, request: Request, *args, **kwargs) -> Response:
        return DashboardService.get_branch_summary(request)


class CoordinatorDashboardView(APIView):
    """Booking Coordinator personal booking KPIs, incentives, and fleet summary."""

    permission_classes = (IsAuthenticated, IsBookingCoordinator)

    def get(self, request: Request, *args, **kwargs) -> Response:
        return DashboardService.get_coordinator_dashboard(request)
