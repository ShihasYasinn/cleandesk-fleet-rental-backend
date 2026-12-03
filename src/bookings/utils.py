"""Booking domain utilities for pricing, incentive tiers, overlap checks, and WS sync."""

from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional

from django.db.models import QuerySet

from bookings.models import Booking
from commons.utils import broadcast_channel_event

AVAILABILITY_GROUP = "availability_updates"
INCENTIVE_THRESHOLD = Decimal("10000.00")
STANDARD_INCENTIVE_RATE = Decimal("0.05")
HIGH_TIER_INCENTIVE_RATE = Decimal("0.08")


def calculate_booking_pricing(
    daily_rate: Decimal,
    start_date: date,
    end_date: date,
) -> tuple[int, Decimal, Decimal]:
    """Compute inclusive rental days, total_amount, and tiered coordinator_incentive.

    Incentive tiers:
      - 5% for bookings under ₹10,000
      - 8% for bookings ₹10,000 and above
    """
    rental_days = (end_date - start_date).days + 1
    total_amount = (Decimal(rental_days) * daily_rate).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    incentive_rate = (
        HIGH_TIER_INCENTIVE_RATE
        if total_amount >= INCENTIVE_THRESHOLD
        else STANDARD_INCENTIVE_RATE
    )
    coordinator_incentive = (total_amount * incentive_rate).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    return rental_days, total_amount, coordinator_incentive


def find_overlapping_bookings(
    vehicle_id: int,
    start_date: date,
    end_date: date,
    *,
    exclude_booking_id: Optional[int] = None,
) -> QuerySet[Booking]:
    """Return active bookings (PENDING/CONFIRMED) overlapping `[start_date, end_date]`."""
    qs = Booking.objects.filter(
        vehicle_id=vehicle_id,
        status__in=Booking.ACTIVE_BLOCKING_STATUSES,
        start_date__lte=end_date,
        end_date__gte=start_date,
    )
    if exclude_booking_id is not None:
        qs = qs.exclude(pk=exclude_booking_id)
    return qs


def broadcast_booking_update(
    booking: Booking,
    *,
    event_type: str,
    message: str,
) -> None:
    """Broadcast a real-time booking/availability update to connected WebSocket clients."""
    payload = {
        "event_type": event_type,
        "booking_id": booking.id,
        "vehicle_id": booking.vehicle_id,
        "registration_number": booking.vehicle.registration_number,
        "model_name": booking.vehicle.model_name,
        "branch_name": booking.vehicle.branch_name,
        "vehicle_status": booking.vehicle.status,
        "booking_status": booking.status,
        "availability_released": booking.status == Booking.Status.CANCELLED,
        "start_date": booking.start_date.isoformat(),
        "end_date": booking.end_date.isoformat(),
        "total_amount": str(booking.total_amount),
        "coordinator_incentive": str(booking.coordinator_incentive),
        "message": message,
    }
    broadcast_channel_event(AVAILABILITY_GROUP, "availability_event", payload)
