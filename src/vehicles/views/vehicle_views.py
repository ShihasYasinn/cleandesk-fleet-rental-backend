"""Thin class-based API views for fleet vehicle management."""

from rest_framework import generics
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response

from commons.services import IsBranchManagerOrCoordinatorReadOnly
from vehicles.models import Vehicle
from vehicles.serializers import VehicleCreateSerializer, VehicleResponseSerializer
from vehicles.services import VehicleService


class VehicleListCreateView(generics.ListCreateAPIView):
    """List vehicles (scoped by role/branch) or create a vehicle (Branch Manager only)."""

    queryset = Vehicle.objects.all()
    permission_classes = (IsAuthenticated, IsBranchManagerOrCoordinatorReadOnly)

    def get_serializer_class(self):
        if self.request.method == "POST":
            return VehicleCreateSerializer
        return VehicleResponseSerializer

    def get(self, request: Request, *args, **kwargs) -> Response:
        return VehicleService.list_vehicles(request, paginator=self.paginator)

    def post(self, request: Request, *args, **kwargs) -> Response:
        return VehicleService.create_vehicle(request.user, request.data)


class VehicleBranchListView(generics.ListAPIView):
    """List vehicles for a specific branch passed via URL path."""

    queryset = Vehicle.objects.all()
    serializer_class = VehicleResponseSerializer
    permission_classes = (IsAuthenticated, IsBranchManagerOrCoordinatorReadOnly)

    def get(self, request: Request, branch_name: str, *args, **kwargs) -> Response:
        return VehicleService.list_vehicles(
            request,
            paginator=self.paginator,
            branch_name=branch_name,
        )


class VehicleDetailView(generics.RetrieveUpdateDestroyAPIView):
    """Retrieve, update, or delete a vehicle by ID."""

    queryset = Vehicle.objects.all()
    serializer_class = VehicleResponseSerializer
    permission_classes = (IsAuthenticated, IsBranchManagerOrCoordinatorReadOnly)
    lookup_url_kwarg = "pk"

    def get(self, request: Request, pk: int, *args, **kwargs) -> Response:
        return VehicleService.get_vehicle_detail(request.user, pk)

    def put(self, request: Request, pk: int, *args, **kwargs) -> Response:
        return VehicleService.update_vehicle(request.user, pk, request.data, partial=False)

    def patch(self, request: Request, pk: int, *args, **kwargs) -> Response:
        return VehicleService.update_vehicle(request.user, pk, request.data, partial=True)

    def delete(self, request: Request, pk: int, *args, **kwargs) -> Response:
        return VehicleService.delete_vehicle(request.user, pk)
