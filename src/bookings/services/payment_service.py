"""Payment gateway abstraction and simulated Razorpay implementation."""

import hashlib
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Optional

from django.utils import timezone

from bookings.models import Booking


@dataclass(frozen=True)
class PaymentResult:
    """Normalized payment confirmation record returned by a PaymentGateway."""

    gateway: str
    order_id: str
    payment_id: str
    signature: str
    amount: str
    currency: str
    status: str
    paid_at: str


class PaymentGateway(ABC):
    """Abstract payment gateway interface for order creation and confirmation."""

    @abstractmethod
    def create_order(self, booking: Booking) -> dict[str, Any]:
        """Initialize a payment order for a booking."""

    @abstractmethod
    def confirm_payment(
        self,
        booking: Booking,
        *,
        order_id: Optional[str] = None,
        payment_id: Optional[str] = None,
        signature: Optional[str] = None,
    ) -> PaymentResult:
        """Verify/simulate a payment callback and return normalized confirmation."""


class MockRazorpayGateway(PaymentGateway):
    """Simulated Razorpay order creation and payment confirmation callback."""

    gateway_name = "RAZORPAY_SIMULATED"
    currency = "INR"

    def create_order(self, booking: Booking) -> dict[str, Any]:
        order_id = f"order_{uuid.uuid4().hex[:14]}"
        amount_paise = int(booking.total_amount * 100)
        return {
            "gateway": self.gateway_name,
            "order_id": order_id,
            "amount": f"{booking.total_amount:.2f}",
            "amount_paise": amount_paise,
            "currency": self.currency,
            "receipt": f"booking_{booking.id}",
            "status": "CREATED",
        }

    def confirm_payment(
        self,
        booking: Booking,
        *,
        order_id: Optional[str] = None,
        payment_id: Optional[str] = None,
        signature: Optional[str] = None,
    ) -> PaymentResult:
        resolved_order_id = order_id or f"order_{uuid.uuid4().hex[:14]}"
        resolved_payment_id = payment_id or f"pay_rzp_{uuid.uuid4().hex[:14]}"
        resolved_signature = signature or hashlib.sha256(
            f"{resolved_order_id}|{resolved_payment_id}".encode("utf-8")
        ).hexdigest()

        return PaymentResult(
            gateway=self.gateway_name,
            order_id=resolved_order_id,
            payment_id=resolved_payment_id,
            signature=resolved_signature,
            amount=f"{booking.total_amount:.2f}",
            currency=self.currency,
            status="CAPTURED",
            paid_at=timezone.now().isoformat(),
        )
