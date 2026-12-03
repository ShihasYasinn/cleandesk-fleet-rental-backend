"""WebSocket URL routing for bookings and live availability sync."""

from django.urls import path

from bookings.consumers import AvailabilityConsumer

websocket_urlpatterns = [
    path("ws/availability/", AvailabilityConsumer.as_asgi(), name="ws-availability"),
]
