import secrets

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from accounts.models import Role, User

pytestmark = pytest.mark.django_db
PASSWORD = secrets.token_urlsafe(16)


@pytest.fixture(autouse=True)
def clear_throttle():
    cache.clear()


def login(role=Role.EMPLOYEE, password=PASSWORD):
    User.objects.create_user("asha", password=PASSWORD, role=role)
    client = APIClient()
    res = client.post("/api/auth/login/", {"username": "asha", "password": password})
    return client, res


def test_health_is_public():
    assert APIClient().get("/api/health/").json() == {"status": "ok"}


def test_login_returns_tokens_and_me_works():
    client, res = login()
    assert res.status_code == 200
    assert "refresh" in res.json()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.json()['access']}")
    body = client.get("/api/auth/me/").json()
    assert body["role"] == "EMPLOYEE"
    assert "password" not in body


def test_wrong_password_rejected():
    assert login(password="wrong")[1].status_code == 401


def test_me_needs_login():
    assert APIClient().get("/api/auth/me/").status_code == 401


@pytest.mark.parametrize(
    "role,expected",
    [(Role.ADMIN, 200), (Role.HR, 200), (Role.MANAGER, 403), (Role.EMPLOYEE, 403)],
)
def test_user_list_by_role(role, expected):
    client, res = login(role)
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.json()['access']}")
    assert client.get("/api/users/").status_code == expected


def test_superuser_gets_admin_role():
    assert User.objects.create_superuser("root", password=PASSWORD).role == Role.ADMIN


def test_login_is_rate_limited():
    client = APIClient()
    codes = [
        client.post("/api/auth/login/", {"username": "x", "password": "y"}).status_code
        for _ in range(11)
    ]
    assert codes[-1] == 429
