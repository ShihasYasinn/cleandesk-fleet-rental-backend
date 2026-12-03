"""Thin class-based API views for superadmin user management."""

from rest_framework import generics
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response

from commons.services import IsSuperAdmin
from users.models import User
from users.serializers import UserCreateSerializer, UserResponseSerializer
from users.services import UserService


class UserListCreateView(generics.ListCreateAPIView):
    """List all users (paginated) or create a new user (Superadmin only)."""

    queryset = User.objects.all()
    permission_classes = (IsAuthenticated, IsSuperAdmin)

    def get_serializer_class(self):
        if self.request.method == "POST":
            return UserCreateSerializer
        return UserResponseSerializer

    def get(self, request: Request, *args, **kwargs) -> Response:
        return UserService.list_users(request, paginator=self.paginator)

    def post(self, request: Request, *args, **kwargs) -> Response:
        return UserService.create_user(request.data)


class UserDetailView(generics.RetrieveUpdateDestroyAPIView):
    """Retrieve, update, or delete a user by ID (Superadmin only)."""

    queryset = User.objects.all()
    serializer_class = UserResponseSerializer
    permission_classes = (IsAuthenticated, IsSuperAdmin)
    lookup_url_kwarg = "pk"

    def get(self, request: Request, pk: int, *args, **kwargs) -> Response:
        return UserService.get_user_detail(pk)

    def put(self, request: Request, pk: int, *args, **kwargs) -> Response:
        return UserService.update_user(pk, request.data, partial=False)

    def patch(self, request: Request, pk: int, *args, **kwargs) -> Response:
        return UserService.update_user(pk, request.data, partial=True)

    def delete(self, request: Request, pk: int, *args, **kwargs) -> Response:
        return UserService.delete_user(pk, acting_user=request.user)
