"""URL routes for fleet vehicle management endpoints."""

from django.urls import path

from vehicles.views import (
    VehicleBranchListView,
    VehicleDetailView,
    VehicleListCreateView,
)

app_name = "vehicles"

urlpatterns = [
    path("", VehicleListCreateView.as_view(), name="vehicle-list-create"),
    path("branch/<str:branch_name>/", VehicleBranchListView.as_view(), name="vehicle-list-by-branch"),
    path("<int:pk>/", VehicleDetailView.as_view(), name="vehicle-detail"),
]
