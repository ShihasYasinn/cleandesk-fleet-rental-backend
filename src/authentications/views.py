"""Thin class-based API views for authentication (register, login, logout)."""

from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from authentications.services import AuthService


class RegisterView(APIView):
    """Register a new Manager or Coordinator account and return JWT tokens."""

    permission_classes = (AllowAny,)
    authentication_classes = ()

    def post(self, request: Request, *args, **kwargs) -> Response:
        return AuthService.register(request.data)


class LoginView(APIView):
    """Authenticate with email and password to receive JWT tokens."""

    permission_classes = (AllowAny,)
    authentication_classes = ()

    def post(self, request: Request, *args, **kwargs) -> Response:
        return AuthService.login(request, request.data)


class LogoutView(APIView):
    """Log out the current user and blacklist the submitted refresh token."""

    permission_classes = (IsAuthenticated,)

    def post(self, request: Request, *args, **kwargs) -> Response:
        return AuthService.logout(request.data)
