"""URL routes for booking workflow endpoints."""

from django.urls import path

from bookings.views import (
    BookingDetailView,
    BookingListCreateView,
    BookingPayView,
    BookingStatusUpdateView,
    MyBookingListView,
)

app_name = "bookings"

urlpatterns = [
    path("", BookingListCreateView.as_view(), name="booking-list-create"),
    path("my-bookings/", MyBookingListView.as_view(), name="my-bookings"),
    path("<int:pk>/", BookingDetailView.as_view(), name="booking-detail"),
    path("<int:pk>/status/", BookingStatusUpdateView.as_view(), name="booking-status-update"),
    path("<int:pk>/pay/", BookingPayView.as_view(), name="booking-pay"),
]
