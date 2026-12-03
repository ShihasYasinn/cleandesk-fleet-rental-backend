"""Pytest suite covering overlap prevention, incentives, RBAC, cancellation release, auth, and payment."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.management import call_command
from django.utils import timezone

from bookings.models import Booking
from users.models import User
from vehicles.models import Vehicle


@pytest.mark.django_db
def test_overlapping_date_range_double_booking_prevented(
    api_client,
    coordinator_mumbai,
    create_vehicle,
) -> None:
    """Overlapping bookings on the same vehicle fail with VEHICLE_UNAVAILABLE_FOR_DATES; non-overlapping succeed."""
    vehicle = create_vehicle(registration_number="MH01OVLP01", daily_rate=Decimal("2500.00"))
    api_client.force_authenticate(user=coordinator_mumbai)

    today = timezone.localdate()
    start_1 = today + timedelta(days=5)
    end_1 = today + timedelta(days=8)

    first_resp = api_client.post(
        "/bookings/",
        {
            "vehicle_id": vehicle.id,
            "customer_name": "Customer One",
            "customer_phone": "+919800000001",
            "start_date": start_1.isoformat(),
            "end_date": end_1.isoformat(),
        },
        format="json",
    )
    assert first_resp.status_code == 201
    assert first_resp.data["status"] is True

    for overlap_start, overlap_end in [
        (today + timedelta(days=6), today + timedelta(days=9)),
        (today + timedelta(days=4), today + timedelta(days=5)),
        (start_1, end_1),
    ]:
        conflict_resp = api_client.post(
            "/bookings/",
            {
                "vehicle_id": vehicle.id,
                "customer_name": "Customer Two",
                "customer_phone": "+919800000002",
                "start_date": overlap_start.isoformat(),
                "end_date": overlap_end.isoformat(),
            },
            format="json",
        )
        assert conflict_resp.status_code == 409
        assert conflict_resp.data["status"] is False
        assert conflict_resp.data["error_code"] == "VEHICLE_UNAVAILABLE_FOR_DATES"

    next_resp = api_client.post(
        "/bookings/",
        {
            "vehicle_id": vehicle.id,
            "customer_name": "Customer Three",
            "customer_phone": "+919800000003",
            "start_date": (today + timedelta(days=9)).isoformat(),
            "end_date": (today + timedelta(days=11)).isoformat(),
        },
        format="json",
    )
    assert next_resp.status_code == 201


@pytest.mark.django_db
def test_tiered_coordinator_incentive_calculation(
    api_client,
    coordinator_mumbai,
    create_vehicle,
) -> None:
    """Incentive is 5% for bookings under ₹10,000 and 8% for bookings ₹10,000+."""
    low_rate_vehicle = create_vehicle(registration_number="MH01INC001", daily_rate=Decimal("2000.00"))
    high_rate_vehicle = create_vehicle(registration_number="MH01INC002", daily_rate=Decimal("5000.00"))
    api_client.force_authenticate(user=coordinator_mumbai)

    today = timezone.localdate()

    low_resp = api_client.post(
        "/bookings/",
        {
            "vehicle_id": low_rate_vehicle.id,
            "customer_name": "Tier Low",
            "customer_phone": "+919811111111",
            "start_date": (today + timedelta(days=1)).isoformat(),
            "end_date": (today + timedelta(days=3)).isoformat(),
        },
        format="json",
    )
    assert low_resp.status_code == 201
    assert Decimal(low_resp.data["data"]["total_amount"]) == Decimal("6000.00")
    assert Decimal(low_resp.data["data"]["coordinator_incentive"]) == Decimal("300.00")

    high_resp = api_client.post(
        "/bookings/",
        {
            "vehicle_id": high_rate_vehicle.id,
            "customer_name": "Tier High",
            "customer_phone": "+919822222222",
            "start_date": (today + timedelta(days=1)).isoformat(),
            "end_date": (today + timedelta(days=2)).isoformat(),
        },
        format="json",
    )
    assert high_resp.status_code == 201
    assert Decimal(high_resp.data["data"]["total_amount"]) == Decimal("10000.00")
    assert Decimal(high_resp.data["data"]["coordinator_incentive"]) == Decimal("800.00")


@pytest.mark.django_db
def test_rbac_enforcement_for_coordinator_and_manager(
    api_client,
    coordinator_mumbai,
    manager_mumbai,
    create_vehicle,
) -> None:
    """COORDINATOR is blocked from adding vehicles and confirming/cancelling bookings; MANAGER cannot create bookings."""
    vehicle = create_vehicle(registration_number="MH01RBAC01")
    today = timezone.localdate()
    booking = Booking.objects.create(
        vehicle=vehicle,
        coordinator=coordinator_mumbai,
        customer_name="RBAC Customer",
        customer_phone="+919833333333",
        start_date=today + timedelta(days=2),
        end_date=today + timedelta(days=3),
        total_amount=Decimal("7000.00"),
        coordinator_incentive=Decimal("350.00"),
        status=Booking.Status.PENDING,
    )

    api_client.force_authenticate(user=coordinator_mumbai)

    add_vehicle_resp = api_client.post(
        "/vehicles/",
        {
            "branch_name": "Mumbai",
            "registration_number": "MH01RBAC99",
            "model_name": "Honda City",
            "category": "SEDAN",
            "daily_rate": "2200.00",
        },
        format="json",
    )
    assert add_vehicle_resp.status_code == 403
    assert add_vehicle_resp.data["error_code"] == "UNAUTHORIZED_ROLE"

    confirm_resp = api_client.patch(
        f"/bookings/{booking.id}/status/",
        {"status": "CONFIRMED"},
        format="json",
    )
    assert confirm_resp.status_code == 403
    assert confirm_resp.data["error_code"] == "UNAUTHORIZED_ROLE"

    analytics_resp = api_client.get("/analytics/branch-summary/")
    assert analytics_resp.status_code == 403
    assert analytics_resp.data["error_code"] == "UNAUTHORIZED_ROLE"

    api_client.force_authenticate(user=manager_mumbai)
    mgr_book_resp = api_client.post(
        "/bookings/",
        {
            "vehicle_id": vehicle.id,
            "customer_name": "Manager Attempt",
            "customer_phone": "+919844444444",
            "start_date": (today + timedelta(days=10)).isoformat(),
            "end_date": (today + timedelta(days=11)).isoformat(),
        },
        format="json",
    )
    assert mgr_book_resp.status_code == 403
    assert mgr_book_resp.data["error_code"] == "UNAUTHORIZED_ROLE"


@pytest.mark.django_db
def test_booking_cancellation_releases_availability(
    api_client,
    coordinator_mumbai,
    manager_mumbai,
    create_vehicle,
) -> None:
    """Cancelling an active booking releases the vehicle for those dates."""
    vehicle = create_vehicle(registration_number="MH01REL001", daily_rate=Decimal("3000.00"))
    today = timezone.localdate()
    start_d = (today + timedelta(days=4)).isoformat()
    end_d = (today + timedelta(days=6)).isoformat()

    api_client.force_authenticate(user=coordinator_mumbai)
    create_resp = api_client.post(
        "/bookings/",
        {
            "vehicle_id": vehicle.id,
            "customer_name": "First Renter",
            "customer_phone": "+919855555555",
            "start_date": start_d,
            "end_date": end_d,
        },
        format="json",
    )
    assert create_resp.status_code == 201
    booking_id = create_resp.data["data"]["id"]

    avail_while_booked = api_client.get(
        f"/vehicles/?available_from={start_d}&available_to={end_d}"
    )
    assert avail_while_booked.status_code == 200
    assert all(item["id"] != vehicle.id for item in avail_while_booked.data["data"])

    api_client.force_authenticate(user=manager_mumbai)
    cancel_resp = api_client.patch(
        f"/bookings/{booking_id}/status/",
        {"status": "CANCELLED"},
        format="json",
    )
    assert cancel_resp.status_code == 200
    assert cancel_resp.data["data"]["status"] == "CANCELLED"

    api_client.force_authenticate(user=coordinator_mumbai)
    avail_after_cancel = api_client.get(
        f"/vehicles/?available_from={start_d}&available_to={end_d}"
    )
    assert avail_after_cancel.status_code == 200
    assert any(item["id"] == vehicle.id for item in avail_after_cancel.data["data"])

    rebook_resp = api_client.post(
        "/bookings/",
        {
            "vehicle_id": vehicle.id,
            "customer_name": "Second Renter",
            "customer_phone": "+919866666666",
            "start_date": start_d,
            "end_date": end_d,
        },
        format="json",
    )
    assert rebook_resp.status_code == 201


@pytest.mark.django_db
def test_register_payment_simulation_and_branch_analytics(
    api_client,
    manager_mumbai,
    create_vehicle,
) -> None:
    """Verify /auth/register/, /bookings/{id}/pay/, and /analytics/branch-summary/ end-to-end."""
    reg_resp = api_client.post(
        "/auth/register/",
        {
            "name": "New Coord",
            "email": "new.coord@test.com",
            "role": "BOOKING COORDINATOR",
            "branch_name": "Mumbai",
            "password": "Password@123",
        },
        format="json",
    )
    assert reg_resp.status_code == 201
    token = reg_resp.data["data"]["access"]

    vehicle = create_vehicle(registration_number="MH01PAY001", daily_rate=Decimal("4000.00"))
    today = timezone.localdate()

    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    book_resp = api_client.post(
        "/bookings/",
        {
            "vehicle_id": vehicle.id,
            "customer_name": "Pay Customer",
            "customer_phone": "+919877777777",
            "start_date": (today + timedelta(days=1)).isoformat(),
            "end_date": (today + timedelta(days=3)).isoformat(),
        },
        format="json",
    )
    assert book_resp.status_code == 201
    booking_id = book_resp.data["data"]["id"]

    pay_resp = api_client.post(f"/bookings/{booking_id}/pay/", {}, format="json")
    assert pay_resp.status_code == 200
    assert pay_resp.data["data"]["booking"]["status"] == "CONFIRMED"
    assert pay_resp.data["data"]["booking"]["payment_ref"].startswith("pay_rzp_")
    assert pay_resp.data["data"]["payment"]["status"] == "CAPTURED"

    api_client.credentials()
    api_client.force_authenticate(user=manager_mumbai)
    summary_resp = api_client.get("/analytics/branch-summary/")
    assert summary_resp.status_code == 200
    assert Decimal(summary_resp.data["data"]["kpis"]["total_revenue"]) == Decimal("12000.00")
    assert Decimal(summary_resp.data["data"]["kpis"]["total_incentives"]) == Decimal("960.00")
    assert len(summary_resp.data["data"]["coordinator_leaderboard"]) == 1


@pytest.mark.django_db
def test_seed_data_command_is_idempotent() -> None:
    """Running seed_data multiple times populates sample branches, users, vehicles, and bookings without duplicates."""
    call_command("seed_data")
    first_counts = (User.objects.count(), Vehicle.objects.count(), Booking.objects.count())

    call_command("seed_data")
    second_counts = (User.objects.count(), Vehicle.objects.count(), Booking.objects.count())

    assert first_counts == (7, 12, 5)
    assert second_counts == first_counts
