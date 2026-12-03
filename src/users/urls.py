"""URL routes for superadmin user management endpoints."""

from django.urls import path

from users.views import UserDetailView, UserListCreateView

app_name = "users"

urlpatterns = [
    path("", UserListCreateView.as_view(), name="user-list-create"),
    path("<int:pk>/", UserDetailView.as_view(), name="user-detail"),
]
