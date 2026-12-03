"""Thin class-based API views for booking workflow endpoints."""

from rest_framework import generics
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from bookings.models import Booking
from bookings.serializers import (
    BookingCreateSerializer,
    BookingPaymentSerializer,
    BookingResponseSerializer,
    BookingStatusUpdateSerializer,
)
from bookings.services import BookingService
from commons.services import (
    IsBookingCoordinator,
    IsBookingListOrCoordinatorCreate,
    IsBranchManager,
)


class BookingListCreateView(generics.ListCreateAPIView):
    """List bookings (paginated & filterable) or create a booking (Coordinator only)."""

    queryset = Booking.objects.select_related("vehicle", "coordinator").all()
    permission_classes = (IsAuthenticated, IsBookingListOrCoordinatorCreate)

    def get_serializer_class(self):
        if self.request.method == "POST":
            return BookingCreateSerializer
        return BookingResponseSerializer

    def get(self, request: Request, *args, **kwargs) -> Response:
        return BookingService.list_bookings(request, paginator=self.paginator)

    def post(self, request: Request, *args, **kwargs) -> Response:
        return BookingService.create_booking(request.user, request.data)


class MyBookingListView(generics.ListAPIView):
    """List paginated bookings created by the logged-in Booking Coordinator."""

    queryset = Booking.objects.select_related("vehicle", "coordinator").all()
    serializer_class = BookingResponseSerializer
    permission_classes = (IsAuthenticated, IsBookingCoordinator)

    def get(self, request: Request, *args, **kwargs) -> Response:
        return BookingService.list_bookings(request, paginator=self.paginator, only_own=True)


class BookingDetailView(generics.RetrieveAPIView):
    """Retrieve single booking details."""

    queryset = Booking.objects.select_related("vehicle", "coordinator").all()
    serializer_class = BookingResponseSerializer
    permission_classes = (IsAuthenticated,)
    lookup_url_kwarg = "pk"

    def get(self, request: Request, pk: int, *args, **kwargs) -> Response:
        return BookingService.get_booking_detail(request.user, pk)


class BookingStatusUpdateView(generics.UpdateAPIView):
    """Confirm, cancel, or complete a booking (Branch Manager only)."""

    queryset = Booking.objects.select_related("vehicle", "coordinator").all()
    serializer_class = BookingStatusUpdateSerializer
    permission_classes = (IsAuthenticated, IsBranchManager)
    lookup_url_kwarg = "pk"
    http_method_names = ["patch", "head", "options"]

    def patch(self, request: Request, pk: int, *args, **kwargs) -> Response:
        return BookingService.update_booking_status(request.user, pk, request.data)


class BookingPayView(APIView):
    """Simulate a Razorpay payment order/confirmation callback for a booking."""

    permission_classes = (IsAuthenticated,)
    serializer_class = BookingPaymentSerializer

    def post(self, request: Request, pk: int, *args, **kwargs) -> Response:
        return BookingService.pay_booking(request.user, pk, request.data)
