import logging
import os
import secrets
import subprocess
import sys

import pytest
from rest_framework.test import APIClient

from accounts.models import User

BACKEND_DIR = os.path.dirname(os.path.dirname(__file__))


def settings_value(name, **env):
    full_env = {**os.environ, "DJANGO_SECRET_KEY": "k" * 60, **env}
    out = subprocess.run(
        [sys.executable, "-c", f"import config.settings as s; print(repr(getattr(s, '{name}', None)))"],
        cwd=BACKEND_DIR, env=full_env, capture_output=True, text=True,
    )
    return out


def test_production_settings_are_secure():
    assert settings_value("SECURE_SSL_REDIRECT", DJANGO_DEBUG="false").stdout.strip() == "True"
    assert settings_value("SESSION_COOKIE_SECURE", DJANGO_DEBUG="false").stdout.strip() == "True"
    assert int(settings_value("SECURE_HSTS_SECONDS", DJANGO_DEBUG="false").stdout) > 0


def test_short_secret_key_rejected_in_production():
    res = settings_value("DEBUG", DJANGO_DEBUG="false", DJANGO_SECRET_KEY="short")
    assert res.returncode != 0
    assert "at least 50 characters" in res.stderr


def test_debug_mode_has_no_ssl_redirect():
    assert settings_value("SECURE_SSL_REDIRECT", DJANGO_DEBUG="true").stdout.strip() == "None"


@pytest.mark.django_db
def test_request_log_has_no_secrets(caplog):
    password = secrets.token_urlsafe(16)
    User.objects.create_user("asha", password=password)
    with caplog.at_level(logging.INFO, logger="hrms.request"):
        APIClient().post("/api/auth/login/", {"username": "asha", "password": password})
    text = caplog.text
    assert "POST /api/auth/login/ 200" in text
    assert password not in text
    assert "access" not in text


@pytest.mark.django_db
def test_request_log_records_user_id(caplog):
    user = User.objects.create_user("asha", password=secrets.token_urlsafe(16))
    client = APIClient()
    client.force_authenticate(user)
    with caplog.at_level(logging.INFO, logger="hrms.request"):
        client.get("/api/auth/me/")
    assert f"user={user.pk}" in caplog.text


@pytest.mark.django_db
def test_refresh_token_cannot_be_reused():
    password = secrets.token_urlsafe(16)
    User.objects.create_user("asha", password=password)
    client = APIClient()
    refresh = client.post("/api/auth/login/", {"username": "asha", "password": password}).json()["refresh"]
    assert client.post("/api/auth/refresh/", {"refresh": refresh}).status_code == 200
    assert client.post("/api/auth/refresh/", {"refresh": refresh}).status_code == 401


@pytest.mark.django_db
def test_logout_blacklists_refresh_token():
    password = secrets.token_urlsafe(16)
    User.objects.create_user("asha", password=password)
    client = APIClient()
    refresh = client.post("/api/auth/login/", {"username": "asha", "password": password}).json()["refresh"]
    assert client.post("/api/auth/logout/", {"refresh": refresh}).status_code == 204
    assert client.post("/api/auth/refresh/", {"refresh": refresh}).status_code == 401


@pytest.mark.django_db
def test_logout_rejects_garbage_token():
    assert APIClient().post("/api/auth/logout/", {"refresh": "nonsense"}).status_code == 400
    assert APIClient().post("/api/auth/logout/", {}).status_code == 400
