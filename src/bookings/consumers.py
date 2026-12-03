"""WebSocket consumers for real-time fleet availability and booking updates."""

from typing import Any

from channels.generic.websocket import AsyncJsonWebsocketConsumer

from bookings.utils import AVAILABILITY_GROUP


class AvailabilityConsumer(AsyncJsonWebsocketConsumer):
    """Broadcast live booking creation, confirmation, and cancellation events."""

    async def connect(self) -> None:
        await self.channel_layer.group_add(AVAILABILITY_GROUP, self.channel_name)
        await self.accept()

    async def disconnect(self, close_code: int) -> None:
        await self.channel_layer.group_discard(AVAILABILITY_GROUP, self.channel_name)

    async def availability_event(self, event: dict[str, Any]) -> None:
        """Forward broadcast payload from channel layer to WebSocket client."""
        await self.send_json(event["payload"])
