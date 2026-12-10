import secrets
from datetime import date

import pytest
from rest_framework.test import APIClient

from accounts.models import Role, User
from audit.models import Action, AuditLog
from employees.models import Employee
from organization.models import Department

pytestmark = pytest.mark.django_db


def make_user(role, username=None):
    password = secrets.token_urlsafe(16)
    user = User.objects.create_user(username or f"u{secrets.token_hex(4)}", password=password, role=role)
    user.plain_password = password
    return user


def real_login(user):
    """Log in through the API so the audit actor is picked up like in production."""
    client = APIClient()
    res = client.post("/api/auth/login/", {"username": user.username, "password": user.plain_password})
    assert res.status_code == 200
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.json()['access']}")
    return client


def logs(**filters):
    return AuditLog.objects.filter(**filters)


def test_department_changes_are_logged_with_actor_and_ip():
    hr = make_user(Role.HR)
    client = real_login(hr)
    dept_id = client.post("/api/departments/", {"name": "Finance"}).json()["id"]
    client.patch(f"/api/departments/{dept_id}/", {"name": "Finance Ops"})
    client.delete(f"/api/departments/{dept_id}/")  # soft delete = update of is_active

    entries = list(logs(entity="organization.department").order_by("id"))
    assert [e.action for e in entries] == [Action.CREATE, Action.UPDATE, Action.UPDATE]
    assert all(e.actor_id == hr.pk and e.actor_username == hr.username for e in entries)
    assert all(e.ip_address == "127.0.0.1" for e in entries)
    assert entries[1].changes == {"name": ["Finance", "Finance Ops"]}
    assert entries[2].changes == {"is_active": [True, False]}


def test_failed_request_writes_no_log():
    client = real_login(make_user(Role.HR))
    before = AuditLog.objects.count()
    assert client.post("/api/departments/", {"name": ""}).status_code == 400
    assert client.post("/api/departments/", {"name": "Ok"}).status_code == 201
    assert AuditLog.objects.count() == before + 1
    employee_client = real_login(make_user(Role.EMPLOYEE))
    before = AuditLog.objects.count()
    assert employee_client.post("/api/departments/", {"name": "Nope"}).status_code == 403
    assert AuditLog.objects.count() == before


def test_unchanged_save_is_not_logged():
    dept = Department.objects.create(name="Ops")
    count = AuditLog.objects.count()
    dept.save()
    assert AuditLog.objects.count() == count


def test_employee_create_logged_once_with_id_and_masked_private_fields():
    client = real_login(make_user(Role.HR))
    res = client.post("/api/employees/", {
        "first_name": "Ravi", "work_email": "ravi@example.com", "date_of_joining": "2024-03-01",
        "phone": "+91 98765 43210", "date_of_birth": "1995-05-05",
    })
    assert res.status_code == 201
    entries = list(logs(entity="employees.employee"))
    assert len(entries) == 1
    entry = entries[0]
    assert entry.action == Action.CREATE and "EMP-" in entry.object_repr
    assert entry.changes["employee_id"][1].startswith("EMP-")
    assert entry.changes["phone"] == [None, "***"] and entry.changes["date_of_birth"] == [None, "***"]
    assert "98765" not in str(entry.changes) and "1995" not in str(entry.changes)


def test_private_field_update_is_logged_without_values():
    emp = Employee.objects.create(first_name="A", work_email="a@example.com", date_of_joining=date(2024, 1, 1), phone="+91 11111 11111")
    emp.phone = "+91 22222 22222"
    emp.save()
    entry = logs(entity="employees.employee", action=Action.UPDATE).get()
    assert entry.changes == {"phone": ["***", "***"]}


def test_employee_deactivation_logs_employee_and_login_change():
    user = make_user(Role.EMPLOYEE)
    emp = Employee.objects.create(first_name="L", work_email="l@example.com", date_of_joining=date(2024, 1, 1), user=user)
    emp.status = "INACTIVE"
    emp.save()
    assert logs(entity="employees.employee", action=Action.UPDATE).get().changes == {"status": ["ACTIVE", "INACTIVE"]}
    assert logs(entity="accounts.user", action=Action.UPDATE).get().changes == {"is_active": [True, False]}


def test_password_change_is_logged_but_hash_never_stored():
    user = make_user(Role.EMPLOYEE)
    old_hash = user.password
    user.set_password(secrets.token_urlsafe(16))
    user.save()
    entry = logs(entity="accounts.user", action=Action.UPDATE).get()
    assert entry.changes == {"password": ["***", "***"]}
    assert old_hash not in str(AuditLog.objects.values_list("changes", flat=True))
    assert user.password not in str(list(AuditLog.objects.values_list("changes", flat=True)))


def test_role_change_is_logged():
    user = make_user(Role.EMPLOYEE)
    user.role = Role.HR
    user.save()
    assert logs(entity="accounts.user", action=Action.UPDATE).get().changes == {"role": ["EMPLOYEE", "HR"]}


def test_hard_delete_is_logged():
    dept = Department.objects.create(name="Temp")
    pk = dept.pk
    dept.delete()
    entry = logs(action=Action.DELETE).get()
    assert entry.object_id == str(pk) and entry.changes["name"] == ["Temp", None]


def test_login_success_failure_and_logout_are_logged():
    user = make_user(Role.EMPLOYEE, "asha")
    client = APIClient()
    wrong = secrets.token_urlsafe(12)
    assert client.post("/api/auth/login/", {"username": "asha", "password": wrong}).status_code == 401
    assert client.post("/api/auth/login/", {"username": "ghost", "password": wrong}).status_code == 401
    res = client.post("/api/auth/login/", {"username": "asha", "password": user.plain_password})
    assert res.status_code == 200
    assert client.post("/api/auth/logout/", {"refresh": res.json()["refresh"]}).status_code == 204

    assert [e.action for e in AuditLog.objects.order_by("id") if e.action in (Action.LOGIN, Action.LOGIN_FAILED, Action.LOGOUT)] == [
        Action.LOGIN_FAILED, Action.LOGIN_FAILED, Action.LOGIN, Action.LOGOUT,
    ]
    failed = list(logs(action=Action.LOGIN_FAILED).order_by("id"))
    assert failed[0].object_repr == "asha" and failed[1].object_repr == "unknown user"
    everything = str(list(AuditLog.objects.values()))
    assert wrong not in everything and user.plain_password not in everything


def test_password_typed_into_username_box_is_not_stored():
    secret = "MyS3cret-typed-as-username"
    APIClient().post("/api/auth/login/", {"username": secret, "password": "x"})
    assert secret not in str(list(AuditLog.objects.values()))


def test_deactivated_user_login_attempt_is_logged():
    user = make_user(Role.EMPLOYEE, "gone")
    user.is_active = False
    user.save()
    assert APIClient().post("/api/auth/login/", {"username": "gone", "password": user.plain_password}).status_code == 401
    assert logs(action=Action.LOGIN_FAILED, object_repr="gone").count() == 1


def test_audit_logs_cannot_be_changed_or_deleted():
    entry = AuditLog.objects.create(action=Action.LOGIN, object_repr="x")
    entry.object_repr = "y"
    with pytest.raises(PermissionError):
        entry.save()
    with pytest.raises(PermissionError):
        entry.delete()
    with pytest.raises(PermissionError):
        AuditLog.objects.all().update(object_repr="z")
    with pytest.raises(PermissionError):
        AuditLog.objects.all().delete()
    entry.refresh_from_db()
    assert entry.object_repr == "x"


def test_audit_api_is_admin_only_and_read_only():
    assert APIClient().get("/api/audit-logs/").status_code == 401
    for role in (Role.HR, Role.MANAGER, Role.EMPLOYEE):
        assert real_login(make_user(role)).get("/api/audit-logs/").status_code == 403
    admin = real_login(make_user(Role.ADMIN))
    assert admin.get("/api/audit-logs/").status_code == 200
    assert admin.post("/api/audit-logs/", {"action": "LOGIN"}).status_code == 405
    entry = AuditLog.objects.first()
    assert admin.delete(f"/api/audit-logs/{entry.pk}/").status_code == 405
    assert admin.patch(f"/api/audit-logs/{entry.pk}/", {"action": "LOGOUT"}).status_code == 405


def test_audit_api_filters():
    hr_user = make_user(Role.HR)
    hr = real_login(hr_user)
    hr.post("/api/departments/", {"name": "Alpha"})
    hr.post("/api/designations/", {"title": "Beta"})
    admin = real_login(make_user(Role.ADMIN))
    base = "/api/audit-logs/"
    assert admin.get(f"{base}?entity=organization.department").json()["count"] == 1
    assert admin.get(f"{base}?action=LOGIN").json()["count"] == 2
    assert admin.get(f"{base}?actor={hr_user.pk}&action=CREATE").json()["count"] == 2
    assert admin.get(f"{base}?search=alpha").json()["count"] == 1
    assert admin.get(f"{base}?from=2999-01-01").json()["count"] == 0
    assert admin.get(f"{base}?to=2999-01-01").json()["count"] >= 4
    assert admin.get(f"{base}?from=2999-01-01T10:00:00").json()["count"] == 0
    assert admin.get(f"{base}?from=2000-01-01T10:00:00%2B00:00").json()["count"] >= 4
    for bad in ("actor=abc", "action=BOGUS", "from=yesterday", "to=31-12-2026"):
        assert admin.get(f"{base}?{bad}").status_code == 400


def test_audit_list_newest_first_and_paginated(django_assert_num_queries):
    for i in range(30):
        AuditLog.objects.create(action=Action.LOGIN, object_repr=f"n{i}")
    admin = real_login(make_user(Role.ADMIN))
    page = admin.get("/api/audit-logs/").json()
    assert len(page["results"]) == 25
    assert page["results"][0]["id"] > page["results"][-1]["id"]
    with django_assert_num_queries(3):  # login user lookup + count + one page
        admin.get("/api/audit-logs/")


def test_context_does_not_leak_between_requests():
    hr = real_login(make_user(Role.HR))
    hr.post("/api/departments/", {"name": "First"})
    Department.objects.create(name="Made by script")  # no request, so no actor
    entry = logs(entity="organization.department", object_repr="Made by script").get()
    assert entry.actor_id is None and entry.ip_address is None
