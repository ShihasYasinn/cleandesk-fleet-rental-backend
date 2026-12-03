"""Database seed command creating sample branches, users, vehicles, and bookings."""

from datetime import timedelta
from decimal import Decimal
from typing import Any

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from bookings.models import Booking
from bookings.utils import calculate_booking_pricing
from users.models import User
from vehicles.models import Vehicle


class Command(BaseCommand):
    """Idempotently populate sample branches, users, vehicles, and bookings."""

    help = "Seed sample branches, Superadmin/Manager/Coordinator accounts, vehicles, and bookings."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument(
            "--reset",
            action="store_true",
            help="Delete existing bookings, vehicles, and non-superuser accounts before seeding.",
        )

    @transaction.atomic
    def handle(self, *args: Any, **options: Any) -> None:
        if options.get("reset"):
            Booking.objects.all().delete()
            Vehicle.objects.all().delete()
            User.objects.filter(is_superuser=False).delete()
            self.stdout.write(self.style.WARNING("Cleared existing seeded data."))

        superadmin, created = User.objects.get_or_create(
            email="superadmin@cleandesk.com",
            defaults={
                "name": "System Superadmin",
                "branch_name": "HQ",
                "role": User.Role.MANAGER,
                "is_staff": True,
                "is_superuser": True,
                "is_active": True,
            },
        )
        if created:
            superadmin.set_password("Admin@123")
            superadmin.save(update_fields=["password"])

        users_spec = [
            ("Rahul Sharma", "manager.mumbai@cleandesk.com", User.Role.MANAGER, "Mumbai"),
            ("Ananya Rao", "manager.bengaluru@cleandesk.com", User.Role.MANAGER, "Bengaluru"),
            ("Vikram Mehta", "manager.delhi@cleandesk.com", User.Role.MANAGER, "Delhi"),
            ("Priya Nair", "coord.mumbai@cleandesk.com", User.Role.COORDINATOR, "Mumbai"),
            ("Karthik Iyer", "coord.bengaluru@cleandesk.com", User.Role.COORDINATOR, "Bengaluru"),
            ("Sneha Kapoor", "coord.delhi@cleandesk.com", User.Role.COORDINATOR, "Delhi"),
        ]

        users_by_email: dict[str, User] = {}
        for name, email, role, branch_name in users_spec:
            user, was_created = User.objects.get_or_create(
                email=email,
                defaults={
                    "name": name,
                    "role": role,
                    "branch_name": branch_name,
                    "is_active": True,
                },
            )
            if was_created:
                user.set_password("Password@123")
                user.save(update_fields=["password"])
            users_by_email[email] = user

        vehicles_spec = [
            ("Mumbai", "MH01AB1001", "Honda City ZX", Vehicle.Category.SEDAN, Decimal("2200.00"), Vehicle.Status.AVAILABLE),
            ("Mumbai", "MH01AB1002", "Toyota Innova Crysta", Vehicle.Category.SUV, Decimal("3500.00"), Vehicle.Status.AVAILABLE),
            ("Mumbai", "MH01AB1003", "Mercedes-Benz E-Class", Vehicle.Category.LUXURY, Decimal("8500.00"), Vehicle.Status.AVAILABLE),
            ("Mumbai", "MH01AB1004", "Tata Ace Gold", Vehicle.Category.COMMERCIAL, Decimal("1800.00"), Vehicle.Status.MAINTENANCE),
            ("Bengaluru", "KA01CD2001", "Maruti Suzuki Ciaz", Vehicle.Category.SEDAN, Decimal("2000.00"), Vehicle.Status.AVAILABLE),
            ("Bengaluru", "KA01CD2002", "Mahindra XUV700", Vehicle.Category.SUV, Decimal("3800.00"), Vehicle.Status.AVAILABLE),
            ("Bengaluru", "KA01CD2003", "BMW 5 Series", Vehicle.Category.LUXURY, Decimal("9500.00"), Vehicle.Status.AVAILABLE),
            ("Bengaluru", "KA01CD2004", "Ashok Leyland Dost", Vehicle.Category.COMMERCIAL, Decimal("2100.00"), Vehicle.Status.INACTIVE),
            ("Delhi", "DL01EF3001", "Hyundai Verna SX", Vehicle.Category.SEDAN, Decimal("2400.00"), Vehicle.Status.AVAILABLE),
            ("Delhi", "DL01EF3002", "Toyota Fortuner 4x4", Vehicle.Category.SUV, Decimal("4800.00"), Vehicle.Status.AVAILABLE),
            ("Delhi", "DL01EF3003", "Audi A6 Matrix", Vehicle.Category.LUXURY, Decimal("9000.00"), Vehicle.Status.AVAILABLE),
            ("Delhi", "DL01EF3004", "Mahindra Bolero Pik-Up", Vehicle.Category.COMMERCIAL, Decimal("2300.00"), Vehicle.Status.AVAILABLE),
        ]

        vehicles_by_reg: dict[str, Vehicle] = {}
        for branch_name, reg, model_name, category, rate, status in vehicles_spec:
            vehicle, _ = Vehicle.objects.get_or_create(
                registration_number=reg,
                defaults={
                    "branch_name": branch_name,
                    "model_name": model_name,
                    "category": category,
                    "daily_rate": rate,
                    "status": status,
                },
            )
            vehicles_by_reg[reg] = vehicle

        today = timezone.localdate()
        bookings_spec = [
            (
                "MH01AB1002",
                "coord.mumbai@cleandesk.com",
                "Apex Logistics Pvt Ltd",
                "+919820011223",
                today + timedelta(days=2),
                today + timedelta(days=4),
                Booking.Status.CONFIRMED,
                "pay_rzp_seed0001",
            ),
            (
                "MH01AB1001",
                "coord.mumbai@cleandesk.com",
                "Horizon Media Corp",
                "+919820044556",
                today + timedelta(days=5),
                today + timedelta(days=6),
                Booking.Status.PENDING,
                None,
            ),
            (
                "KA01CD2002",
                "coord.bengaluru@cleandesk.com",
                "TechNova Solutions",
                "+919845077889",
                today + timedelta(days=1),
                today + timedelta(days=3),
                Booking.Status.CONFIRMED,
                "pay_rzp_seed0002",
            ),
            (
                "DL01EF3002",
                "coord.delhi@cleandesk.com",
                "NorthStar Exports",
                "+919811099001",
                today - timedelta(days=5),
                today - timedelta(days=3),
                Booking.Status.COMPLETED,
                "pay_rzp_seed0003",
            ),
            (
                "DL01EF3001",
                "coord.delhi@cleandesk.com",
                "Metro Travels",
                "+919811022334",
                today + timedelta(days=7),
                today + timedelta(days=8),
                Booking.Status.CANCELLED,
                None,
            ),
        ]

        created_bookings = 0
        for reg, coord_email, cust_name, cust_phone, start_d, end_d, status, pay_ref in bookings_spec:
            vehicle = vehicles_by_reg[reg]
            coordinator = users_by_email[coord_email]
            exists = Booking.objects.filter(
                vehicle=vehicle,
                start_date=start_d,
                end_date=end_d,
                customer_name=cust_name,
            ).exists()
            if not exists:
                _, total_amount, incentive = calculate_booking_pricing(
                    vehicle.daily_rate, start_d, end_d
                )
                Booking.objects.create(
                    vehicle=vehicle,
                    coordinator=coordinator,
                    customer_name=cust_name,
                    customer_phone=cust_phone,
                    start_date=start_d,
                    end_date=end_d,
                    total_amount=total_amount,
                    coordinator_incentive=incentive,
                    status=status,
                    payment_ref=pay_ref,
                )
                created_bookings += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Seed complete: {User.objects.count()} users, {Vehicle.objects.count()} vehicles, "
                f"{Booking.objects.count()} bookings ({created_bookings} newly created)."
            )
        )
