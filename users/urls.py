from django.urls import path

from . import views

urlpatterns = [
    path("auth/login", views.login),
    path("auth/refresh", views.refresh),
    path("auth/me", views.me),
    path("auth/change-password", views.change_password),
    path("users", views.users),
    path("users/<int:user_id>", views.user_detail),
    path("audit", views.audit),
]