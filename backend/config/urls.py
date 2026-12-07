from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView

from accounts import views

urlpatterns = [
    path("api/health/", views.health),
    path("api/auth/login/", views.LoginView.as_view()),
    path("api/auth/refresh/", TokenRefreshView.as_view()),
    path("api/auth/logout/", views.logout),
    path("api/auth/me/", views.me),
    path("api/users/", views.UserListView.as_view()),
]
