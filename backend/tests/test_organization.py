import secrets

import pytest
from rest_framework.test import APIClient

from accounts.models import Role, User
from organization.models import Department, Designation

pytestmark = pytest.mark.django_db


def client_for(role):
    user = User.objects.create_user(f"u_{role}_{secrets.token_hex(3)}", password=secrets.token_urlsafe(16), role=role)
    client = APIClient()
    client.force_authenticate(user)
    return client


@pytest.mark.parametrize("url", ["/api/departments/", "/api/designations/"])
def test_login_required(url):
    assert APIClient().get(url).status_code == 401
    assert APIClient().post(url, {}).status_code == 401


@pytest.mark.parametrize("role", list(Role))
def test_everyone_logged_in_can_read(role):
    Department.objects.create(name="Engineering")
    res = client_for(role).get("/api/departments/")
    assert res.status_code == 200
    assert res.json()["count"] == 1


@pytest.mark.parametrize("role,expected", [(Role.ADMIN, 201), (Role.HR, 201), (Role.MANAGER, 403), (Role.EMPLOYEE, 403)])
def test_only_admin_and_hr_can_create(role, expected):
    res = client_for(role).post("/api/departments/", {"name": "Finance"})
    assert res.status_code == expected
    assert Department.objects.filter(name="Finance").exists() == (expected == 201)


@pytest.mark.parametrize("role", [Role.MANAGER, Role.EMPLOYEE])
def test_read_only_roles_cannot_change_or_delete(role):
    dept = Department.objects.create(name="Sales")
    client = client_for(role)
    assert client.patch(f"/api/departments/{dept.pk}/", {"name": "X"}).status_code == 403
    assert client.delete(f"/api/departments/{dept.pk}/").status_code == 403
    dept.refresh_from_db()
    assert dept.name == "Sales" and dept.is_active


@pytest.mark.parametrize("name", ["", "   ", "x" * 101])
def test_invalid_names_rejected(name):
    assert client_for(Role.HR).post("/api/departments/", {"name": name}).status_code == 400


def test_name_is_trimmed():
    res = client_for(Role.HR).post("/api/departments/", {"name": "  Legal  "})
    assert res.json()["name"] == "Legal"


def test_duplicate_name_rejected_ignoring_case():
    Department.objects.create(name="Engineering")
    res = client_for(Role.HR).post("/api/departments/", {"name": "engineering"})
    assert res.status_code == 400
    assert Department.objects.count() == 1


def test_update_keeps_own_name_but_not_others():
    a = Department.objects.create(name="A")
    Department.objects.create(name="B")
    client = client_for(Role.HR)
    assert client.patch(f"/api/departments/{a.pk}/", {"name": "A", "description": "ok"}).status_code == 200
    assert client.patch(f"/api/departments/{a.pk}/", {"name": "b"}).status_code == 400


def test_delete_only_deactivates():
    dept = Department.objects.create(name="Ops")
    assert client_for(Role.ADMIN).delete(f"/api/departments/{dept.pk}/").status_code == 204
    dept.refresh_from_db()
    assert dept.is_active is False


def test_filter_search_and_pagination():
    for i in range(30):
        Department.objects.create(name=f"Dept {i:02d}", is_active=i % 2 == 0)
    client = client_for(Role.EMPLOYEE)
    page = client.get("/api/departments/").json()
    assert page["count"] == 30 and len(page["results"]) == 25
    assert client.get("/api/departments/?is_active=true").json()["count"] == 15
    assert client.get("/api/departments/?is_active=false").json()["count"] == 15
    assert client.get("/api/departments/?search=Dept 07").json()["count"] == 1


def test_list_uses_constant_number_of_queries(django_assert_num_queries):
    for i in range(20):
        Department.objects.create(name=f"D{i}")
    client = client_for(Role.EMPLOYEE)
    client.get("/api/departments/")  # warm up
    with django_assert_num_queries(2):  # count + page
        client.get("/api/departments/")


def test_designation_level_validation_and_order():
    client = client_for(Role.HR)
    assert client.post("/api/designations/", {"title": "Intern", "level": 0}).status_code == 400
    assert client.post("/api/designations/", {"title": "Intern", "level": 21}).status_code == 400
    client.post("/api/designations/", {"title": "Manager", "level": 3})
    client.post("/api/designations/", {"title": "Developer", "level": 2})
    titles = [d["title"] for d in client.get("/api/designations/").json()["results"]]
    assert titles == ["Developer", "Manager"]


def test_designation_duplicate_and_soft_delete():
    Designation.objects.create(title="Developer")
    client = client_for(Role.HR)
    assert client.post("/api/designations/", {"title": "DEVELOPER"}).status_code == 400
    d = Designation.objects.get()
    assert client.delete(f"/api/designations/{d.pk}/").status_code == 204
    assert Designation.objects.filter(pk=d.pk, is_active=False).exists()


def test_form_data_is_refused_and_json_create_is_active_by_default():
    hr = client_for(Role.HR)
    # form input would silently turn a missing is_active into False, so it is not accepted at all
    assert hr.post("/api/departments/", {"name": "Form"}, format="multipart").status_code == 415
    assert not Department.objects.filter(name="Form").exists()
    res = hr.post("/api/departments/", {"name": "Json"})
    assert res.status_code == 201 and res.json()["is_active"] is True
