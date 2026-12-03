"""Database-backed dashboard and analytics aggregation service."""

from decimal import Decimal
from typing import Any, Optional

from django.db.models import Count, DecimalField, Q, QuerySet, Sum, Value
from django.db.models.functions import Coalesce
from django.utils import timezone
from rest_framework.request import Request

from bookings.models import Booking
from bookings.serializers import BookingResponseSerializer
from commons.services import ApiResponse, AppException
from users.models import User
from vehicles.models import Vehicle

ZERO_DECIMAL = Value(Decimal("0.00"), output_field=DecimalField(max_digits=12, decimal_places=2))
REVENUE_STATUSES = (Booking.Status.CONFIRMED, Booking.Status.COMPLETED)


class DashboardService:
    """Computes live DB aggregations for Superadmin, Manager, and Coordinator dashboards."""

    @staticmethod
    def _calc_utilization_pct(booked_count: int, total_fleet: int) -> float:
        if total_fleet <= 0:
            return 0.0
        pct = (booked_count / total_fleet) * 100
        return round(min(pct, 100.0), 2)

    @staticmethod
    def _active_booked_vehicle_ids(
        vehicles_qs: QuerySet[Vehicle],
        bookings_qs: QuerySet[Booking],
    ) -> int:
        """Count distinct operational vehicles holding active (current/upcoming) bookings."""
        today = timezone.localdate()
        return (
            bookings_qs.filter(
                vehicle__in=vehicles_qs.filter(status=Vehicle.Status.AVAILABLE),
                status__in=Booking.ACTIVE_BLOCKING_STATUSES,
                end_date__gte=today,
            )
            .values("vehicle_id")
            .distinct()
            .count()
        )

    @classmethod
    def _build_branch_metrics(
        cls,
        branch_name: str,
        vehicles_qs: QuerySet[Vehicle],
        bookings_qs: QuerySet[Booking],
    ) -> dict[str, Any]:
        """Aggregate fleet, booking, revenue, incentive, and utilization metrics for one branch."""
        branch_vehicles = vehicles_qs.filter(branch_name__iexact=branch_name)
        branch_bookings = bookings_qs.filter(vehicle__branch_name__iexact=branch_name)

        fleet_agg = branch_vehicles.aggregate(
            total_fleet=Count("id"),
            available_fleet=Count("id", filter=Q(status=Vehicle.Status.AVAILABLE)),
            maintenance_fleet=Count("id", filter=Q(status=Vehicle.Status.MAINTENANCE)),
            inactive_fleet=Count("id", filter=Q(status=Vehicle.Status.INACTIVE)),
        )

        booking_agg = branch_bookings.aggregate(
            total_bookings=Count("id"),
            active_bookings=Count("id", filter=Q(status__in=Booking.ACTIVE_BLOCKING_STATUSES)),
            pending_bookings=Count("id", filter=Q(status=Booking.Status.PENDING)),
            confirmed_bookings=Count("id", filter=Q(status=Booking.Status.CONFIRMED)),
            completed_bookings=Count("id", filter=Q(status=Booking.Status.COMPLETED)),
            cancelled_bookings=Count("id", filter=Q(status=Booking.Status.CANCELLED)),
            total_revenue=Coalesce(
                Sum("total_amount", filter=Q(status__in=REVENUE_STATUSES)),
                ZERO_DECIMAL,
            ),
            pending_revenue=Coalesce(
                Sum("total_amount", filter=Q(status=Booking.Status.PENDING)),
                ZERO_DECIMAL,
            ),
            total_incentives=Coalesce(
                Sum("coordinator_incentive", filter=Q(status__in=REVENUE_STATUSES)),
                ZERO_DECIMAL,
            ),
        )

        booked_vehicles_count = cls._active_booked_vehicle_ids(branch_vehicles, branch_bookings)
        total_fleet = fleet_agg["total_fleet"] or 0

        return {
            "branch_name": branch_name,
            "total_fleet": total_fleet,
            "available_fleet": fleet_agg["available_fleet"] or 0,
            "maintenance_fleet": fleet_agg["maintenance_fleet"] or 0,
            "inactive_fleet": fleet_agg["inactive_fleet"] or 0,
            "booked_vehicles_count": booked_vehicles_count,
            "fleet_utilization_pct": cls._calc_utilization_pct(booked_vehicles_count, total_fleet),
            "total_bookings": booking_agg["total_bookings"] or 0,
            "active_bookings": booking_agg["active_bookings"] or 0,
            "pending_bookings": booking_agg["pending_bookings"] or 0,
            "confirmed_bookings": booking_agg["confirmed_bookings"] or 0,
            "completed_bookings": booking_agg["completed_bookings"] or 0,
            "cancelled_bookings": booking_agg["cancelled_bookings"] or 0,
            "total_revenue": f"{booking_agg['total_revenue']:.2f}",
            "pending_revenue": f"{booking_agg['pending_revenue']:.2f}",
            "total_incentives": f"{booking_agg['total_incentives']:.2f}",
        }

    @staticmethod
    def _build_coordinator_leaderboard(
        bookings_qs: QuerySet[Booking],
        *,
        branch_name: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        """Rank coordinators by earned incentives and generated revenue."""
        scoped_bookings = bookings_qs
        if branch_name:
            scoped_bookings = scoped_bookings.filter(vehicle__branch_name__iexact=branch_name)

        rows = (
            scoped_bookings.values(
                "coordinator_id",
                "coordinator__name",
                "coordinator__email",
                "coordinator__branch_name",
            )
            .annotate(
                total_bookings=Count("id"),
                active_bookings=Count("id", filter=Q(status__in=Booking.ACTIVE_BLOCKING_STATUSES)),
                confirmed_or_completed_bookings=Count("id", filter=Q(status__in=REVENUE_STATUSES)),
                total_revenue=Coalesce(
                    Sum("total_amount", filter=Q(status__in=REVENUE_STATUSES)),
                    ZERO_DECIMAL,
                ),
                total_incentive=Coalesce(
                    Sum("coordinator_incentive", filter=Q(status__in=REVENUE_STATUSES)),
                    ZERO_DECIMAL,
                ),
            )
            .order_by("-total_incentive", "-total_revenue", "coordinator__name")
        )

        return [
            {
                "coordinator_id": row["coordinator_id"],
                "name": row["coordinator__name"],
                "email": row["coordinator__email"],
                "branch_name": row["coordinator__branch_name"],
                "total_bookings": row["total_bookings"],
                "active_bookings": row["active_bookings"],
                "confirmed_or_completed_bookings": row["confirmed_or_completed_bookings"],
                "total_revenue": f"{row['total_revenue']:.2f}",
                "total_incentive": f"{row['total_incentive']:.2f}",
            }
            for row in rows
        ]

    @classmethod
    def get_superadmin_dashboard(cls, request: Request) -> ApiResponse:
        """Return cross-branch system overview for Superadmin."""
        branch_filter = (request.query_params.get("branch_name") or "").strip() or None

        users_qs = User.objects.all()
        vehicles_qs = Vehicle.objects.all()
        bookings_qs = Booking.objects.select_related("vehicle", "coordinator").all()

        if branch_filter:
            users_qs = users_qs.filter(branch_name__iexact=branch_filter)
            vehicles_qs = vehicles_qs.filter(branch_name__iexact=branch_filter)
            bookings_qs = bookings_qs.filter(vehicle__branch_name__iexact=branch_filter)

        users_agg = users_qs.aggregate(
            total_users=Count("id"),
            active_users=Count("id", filter=Q(is_active=True)),
            managers_count=Count("id", filter=Q(role=User.Role.MANAGER, is_superuser=False)),
            coordinators_count=Count("id", filter=Q(role=User.Role.COORDINATOR)),
            superusers_count=Count("id", filter=Q(is_superuser=True)),
        )

        fleet_agg = vehicles_qs.aggregate(
            total_vehicles=Count("id"),
            available_vehicles=Count("id", filter=Q(status=Vehicle.Status.AVAILABLE)),
            maintenance_vehicles=Count("id", filter=Q(status=Vehicle.Status.MAINTENANCE)),
            inactive_vehicles=Count("id", filter=Q(status=Vehicle.Status.INACTIVE)),
        )
        category_rows = vehicles_qs.values("category").annotate(count=Count("id"))
        by_category = {cat: 0 for cat in Vehicle.Category.values}
        for row in category_rows:
            by_category[row["category"]] = row["count"]

        bookings_agg = bookings_qs.aggregate(
            total_bookings=Count("id"),
            active_bookings=Count("id", filter=Q(status__in=Booking.ACTIVE_BLOCKING_STATUSES)),
            pending_bookings=Count("id", filter=Q(status=Booking.Status.PENDING)),
            confirmed_bookings=Count("id", filter=Q(status=Booking.Status.CONFIRMED)),
            completed_bookings=Count("id", filter=Q(status=Booking.Status.COMPLETED)),
            cancelled_bookings=Count("id", filter=Q(status=Booking.Status.CANCELLED)),
            total_revenue=Coalesce(
                Sum("total_amount", filter=Q(status__in=REVENUE_STATUSES)),
                ZERO_DECIMAL,
            ),
            pending_revenue=Coalesce(
                Sum("total_amount", filter=Q(status=Booking.Status.PENDING)),
                ZERO_DECIMAL,
            ),
            total_incentives=Coalesce(
                Sum("coordinator_incentive", filter=Q(status__in=REVENUE_STATUSES)),
                ZERO_DECIMAL,
            ),
        )

        booked_vehicles_count = cls._active_booked_vehicle_ids(vehicles_qs, bookings_qs)
        total_vehicles = fleet_agg["total_vehicles"] or 0

        branch_names = sorted(
            {
                name
                for name in vehicles_qs.values_list("branch_name", flat=True).distinct()
                if name
            }
        )
        branch_breakdown = [
            cls._build_branch_metrics(name, vehicles_qs, bookings_qs)
            for name in branch_names
        ]

        recent_bookings = bookings_qs.order_by("-created_at")[:5]

        return ApiResponse.success(
            data={
                "branch_filter": branch_filter,
                "users_summary": {
                    "total_users": users_agg["total_users"] or 0,
                    "active_users": users_agg["active_users"] or 0,
                    "managers_count": users_agg["managers_count"] or 0,
                    "coordinators_count": users_agg["coordinators_count"] or 0,
                    "superusers_count": users_agg["superusers_count"] or 0,
                },
                "fleet_summary": {
                    "total_vehicles": total_vehicles,
                    "available_vehicles": fleet_agg["available_vehicles"] or 0,
                    "maintenance_vehicles": fleet_agg["maintenance_vehicles"] or 0,
                    "inactive_vehicles": fleet_agg["inactive_vehicles"] or 0,
                    "booked_vehicles_count": booked_vehicles_count,
                    "fleet_utilization_pct": cls._calc_utilization_pct(
                        booked_vehicles_count, total_vehicles
                    ),
                    "by_category": by_category,
                },
                "bookings_summary": {
                    "total_bookings": bookings_agg["total_bookings"] or 0,
                    "active_bookings": bookings_agg["active_bookings"] or 0,
                    "pending_bookings": bookings_agg["pending_bookings"] or 0,
                    "confirmed_bookings": bookings_agg["confirmed_bookings"] or 0,
                    "completed_bookings": bookings_agg["completed_bookings"] or 0,
                    "cancelled_bookings": bookings_agg["cancelled_bookings"] or 0,
                },
                "financial_summary": {
                    "total_revenue": f"{bookings_agg['total_revenue']:.2f}",
                    "pending_revenue": f"{bookings_agg['pending_revenue']:.2f}",
                    "total_incentives": f"{bookings_agg['total_incentives']:.2f}",
                },
                "branch_breakdown": branch_breakdown,
                "coordinator_leaderboard": cls._build_coordinator_leaderboard(bookings_qs),
                "recent_bookings": BookingResponseSerializer(recent_bookings, many=True).data,
            },
            message="Superadmin dashboard retrieved successfully.",
        )

    @classmethod
    def get_branch_summary(cls, request: Request) -> ApiResponse:
        """Return Branch Manager KPI summary, utilization, and coordinator leaderboard."""
        user: User = request.user
        requested_branch = (request.query_params.get("branch_name") or "").strip() or None

        if not user.is_superuser:
            if requested_branch and requested_branch.lower() != user.branch_name.strip().lower():
                raise AppException(
                    "UNAUTHORIZED_ROLE",
                    message=f"Branch Managers can only view analytics for their own branch ({user.branch_name}).",
                )
            target_branch: Optional[str] = user.branch_name.strip()
        else:
            target_branch = requested_branch

        vehicles_qs = Vehicle.objects.all()
        bookings_qs = Booking.objects.select_related("vehicle", "coordinator").all()

        if target_branch:
            vehicles_qs = vehicles_qs.filter(branch_name__iexact=target_branch)
            bookings_qs = bookings_qs.filter(vehicle__branch_name__iexact=target_branch)
            kpis = cls._build_branch_metrics(target_branch, vehicles_qs, bookings_qs)
            branches_summary = [kpis]
        else:
            branch_names = sorted(
                {
                    name
                    for name in vehicles_qs.values_list("branch_name", flat=True).distinct()
                    if name
                }
            )
            branches_summary = [
                cls._build_branch_metrics(name, vehicles_qs, bookings_qs)
                for name in branch_names
            ]
            fleet_agg = vehicles_qs.aggregate(
                total_fleet=Count("id"),
                available_fleet=Count("id", filter=Q(status=Vehicle.Status.AVAILABLE)),
                maintenance_fleet=Count("id", filter=Q(status=Vehicle.Status.MAINTENANCE)),
                inactive_fleet=Count("id", filter=Q(status=Vehicle.Status.INACTIVE)),
            )
            booking_agg = bookings_qs.aggregate(
                total_bookings=Count("id"),
                active_bookings=Count("id", filter=Q(status__in=Booking.ACTIVE_BLOCKING_STATUSES)),
                pending_bookings=Count("id", filter=Q(status=Booking.Status.PENDING)),
                confirmed_bookings=Count("id", filter=Q(status=Booking.Status.CONFIRMED)),
                completed_bookings=Count("id", filter=Q(status=Booking.Status.COMPLETED)),
                cancelled_bookings=Count("id", filter=Q(status=Booking.Status.CANCELLED)),
                total_revenue=Coalesce(
                    Sum("total_amount", filter=Q(status__in=REVENUE_STATUSES)),
                    ZERO_DECIMAL,
                ),
                pending_revenue=Coalesce(
                    Sum("total_amount", filter=Q(status=Booking.Status.PENDING)),
                    ZERO_DECIMAL,
                ),
                total_incentives=Coalesce(
                    Sum("coordinator_incentive", filter=Q(status__in=REVENUE_STATUSES)),
                    ZERO_DECIMAL,
                ),
            )
            booked_vehicles_count = cls._active_booked_vehicle_ids(vehicles_qs, bookings_qs)
            total_fleet = fleet_agg["total_fleet"] or 0
            kpis = {
                "branch_name": "ALL",
                "total_fleet": total_fleet,
                "available_fleet": fleet_agg["available_fleet"] or 0,
                "maintenance_fleet": fleet_agg["maintenance_fleet"] or 0,
                "inactive_fleet": fleet_agg["inactive_fleet"] or 0,
                "booked_vehicles_count": booked_vehicles_count,
                "fleet_utilization_pct": cls._calc_utilization_pct(
                    booked_vehicles_count, total_fleet
                ),
                "total_bookings": booking_agg["total_bookings"] or 0,
                "active_bookings": booking_agg["active_bookings"] or 0,
                "pending_bookings": booking_agg["pending_bookings"] or 0,
                "confirmed_bookings": booking_agg["confirmed_bookings"] or 0,
                "completed_bookings": booking_agg["completed_bookings"] or 0,
                "cancelled_bookings": booking_agg["cancelled_bookings"] or 0,
                "total_revenue": f"{booking_agg['total_revenue']:.2f}",
                "pending_revenue": f"{booking_agg['pending_revenue']:.2f}",
                "total_incentives": f"{booking_agg['total_incentives']:.2f}",
            }

        pending_approvals = bookings_qs.filter(status=Booking.Status.PENDING).order_by("start_date")[:10]
        recent_bookings = bookings_qs.order_by("-created_at")[:5]

        return ApiResponse.success(
            data={
                "branch_name": target_branch or "ALL",
                "kpis": kpis,
                "branches": branches_summary,
                "coordinator_leaderboard": cls._build_coordinator_leaderboard(
                    bookings_qs, branch_name=target_branch
                ),
                "pending_approvals": BookingResponseSerializer(pending_approvals, many=True).data,
                "recent_bookings": BookingResponseSerializer(recent_bookings, many=True).data,
            },
            message="Branch summary retrieved successfully.",
        )

    @classmethod
    def get_coordinator_dashboard(cls, request: Request) -> ApiResponse:
        """Return personal booking KPIs, earned incentives, and live fleet availability."""
        user: User = request.user
        my_bookings = Booking.objects.select_related("vehicle", "coordinator").filter(
            coordinator=user
        )

        my_agg = my_bookings.aggregate(
            total_bookings=Count("id"),
            active_bookings=Count("id", filter=Q(status__in=Booking.ACTIVE_BLOCKING_STATUSES)),
            pending_bookings=Count("id", filter=Q(status=Booking.Status.PENDING)),
            confirmed_bookings=Count("id", filter=Q(status=Booking.Status.CONFIRMED)),
            completed_bookings=Count("id", filter=Q(status=Booking.Status.COMPLETED)),
            cancelled_bookings=Count("id", filter=Q(status=Booking.Status.CANCELLED)),
            total_booking_value=Coalesce(
                Sum("total_amount", filter=Q(status__in=REVENUE_STATUSES)),
                ZERO_DECIMAL,
            ),
            pending_booking_value=Coalesce(
                Sum("total_amount", filter=Q(status=Booking.Status.PENDING)),
                ZERO_DECIMAL,
            ),
            earned_incentive=Coalesce(
                Sum("coordinator_incentive", filter=Q(status__in=REVENUE_STATUSES)),
                ZERO_DECIMAL,
            ),
            pending_incentive=Coalesce(
                Sum("coordinator_incentive", filter=Q(status=Booking.Status.PENDING)),
                ZERO_DECIMAL,
            ),
        )

        today = timezone.localdate()
        all_vehicles = Vehicle.objects.all()
        busy_today_ids = (
            Booking.objects.filter(
                status__in=Booking.ACTIVE_BLOCKING_STATUSES,
                start_date__lte=today,
                end_date__gte=today,
            )
            .values_list("vehicle_id", flat=True)
            .distinct()
        )

        fleet_agg = all_vehicles.aggregate(
            total_vehicles=Count("id"),
            available_status_vehicles=Count("id", filter=Q(status=Vehicle.Status.AVAILABLE)),
            maintenance_vehicles=Count("id", filter=Q(status=Vehicle.Status.MAINTENANCE)),
        )
        available_today_count = (
            all_vehicles.filter(status=Vehicle.Status.AVAILABLE)
            .exclude(id__in=busy_today_ids)
            .count()
        )

        branch_rows = (
            all_vehicles.values("branch_name")
            .annotate(
                total_vehicles=Count("id"),
                available_vehicles=Count("id", filter=Q(status=Vehicle.Status.AVAILABLE)),
                maintenance_vehicles=Count("id", filter=Q(status=Vehicle.Status.MAINTENANCE)),
            )
            .order_by("branch_name")
        )

        recent_bookings = my_bookings.order_by("-created_at")[:10]

        return ApiResponse.success(
            data={
                "coordinator": {
                    "id": user.id,
                    "name": user.name,
                    "email": user.email,
                    "role": user.role,
                    "branch_name": user.branch_name,
                },
                "kpis": {
                    "my_total_bookings": my_agg["total_bookings"] or 0,
                    "my_active_bookings": my_agg["active_bookings"] or 0,
                    "my_pending_bookings": my_agg["pending_bookings"] or 0,
                    "my_confirmed_bookings": my_agg["confirmed_bookings"] or 0,
                    "my_completed_bookings": my_agg["completed_bookings"] or 0,
                    "my_cancelled_bookings": my_agg["cancelled_bookings"] or 0,
                    "my_total_booking_value": f"{my_agg['total_booking_value']:.2f}",
                    "my_pending_booking_value": f"{my_agg['pending_booking_value']:.2f}",
                    "my_earned_incentive": f"{my_agg['earned_incentive']:.2f}",
                    "my_pending_incentive": f"{my_agg['pending_incentive']:.2f}",
                },
                "fleet_overview": {
                    "total_vehicles": fleet_agg["total_vehicles"] or 0,
                    "available_status_vehicles": fleet_agg["available_status_vehicles"] or 0,
                    "available_today_count": available_today_count,
                    "maintenance_vehicles": fleet_agg["maintenance_vehicles"] or 0,
                    "branches": list(branch_rows),
                },
                "my_recent_bookings": BookingResponseSerializer(recent_bookings, many=True).data,
            },
            message="Coordinator dashboard retrieved successfully.",
        )
