"""Shared pytest fixtures for Fleet & Rental Operations backend tests."""

from decimal import Decimal
from typing import Callable

import pytest
from rest_framework.test import APIClient

from users.models import User
from vehicles.models import Vehicle


@pytest.fixture(autouse=True)
def use_in_memory_channel_layer(settings) -> None:
    """Use InMemoryChannelLayer during tests so Redis is not required."""
    settings.CHANNEL_LAYERS = {
        "default": {
            "BACKEND": "channels.layers.InMemoryChannelLayer",
        }
    }


@pytest.fixture
def api_client() -> APIClient:
    """Return a clean DRF APIClient instance."""
    return APIClient()


@pytest.fixture
def create_user(db) -> Callable[..., User]:
    """Factory fixture creating Manager or Coordinator users."""

    def _create_user(
        *,
        email: str,
        name: str = "Test User",
        role: str = User.Role.COORDINATOR,
        branch_name: str = "Mumbai",
        password: str = "Password@123",
        is_superuser: bool = False,
        is_staff: bool = False,
    ) -> User:
        if is_superuser:
            return User.objects.create_superuser(
                email=email,
                name=name,
                branch_name=branch_name,
                password=password,
            )
        return User.objects.create_user(
            email=email,
            name=name,
            role=role,
            branch_name=branch_name,
            password=password,
            is_staff=is_staff,
        )

    return _create_user


@pytest.fixture
def manager_mumbai(create_user) -> User:
    return create_user(
        email="mgr.mumbai@test.com",
        name="Mumbai Manager",
        role=User.Role.MANAGER,
        branch_name="Mumbai",
    )


@pytest.fixture
def coordinator_mumbai(create_user) -> User:
    return create_user(
        email="coord.mumbai@test.com",
        name="Mumbai Coordinator",
        role=User.Role.COORDINATOR,
        branch_name="Mumbai",
    )


@pytest.fixture
def create_vehicle(db) -> Callable[..., Vehicle]:
    """Factory fixture creating fleet vehicles."""

    def _create_vehicle(
        *,
        branch_name: str = "Mumbai",
        registration_number: str = "MH01TEST01",
        model_name: str = "Toyota Innova Crysta",
        category: str = Vehicle.Category.SUV,
        daily_rate: Decimal = Decimal("3500.00"),
        status: str = Vehicle.Status.AVAILABLE,
    ) -> Vehicle:
        return Vehicle.objects.create(
            branch_name=branch_name,
            registration_number=registration_number,
            model_name=model_name,
            category=category,
            daily_rate=daily_rate,
            status=status,
        )

    return _create_vehicle
