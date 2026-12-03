"""URL routes for authentication endpoints."""

from django.urls import path

from authentications.views import LoginView, LogoutView, RegisterView

app_name = "authentications"

urlpatterns = [
    path("register/", RegisterView.as_view(), name="register"),
    path("login/", LoginView.as_view(), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),
]
