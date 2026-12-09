import secrets
from datetime import date, timedelta

import pytest
from django.db import IntegrityError, transaction
from rest_framework.test import APIClient

from accounts.models import Role, User
from employees.models import Employee, Status
from organization.models import Department, Designation

pytestmark = pytest.mark.django_db
URL = "/api/employees/"


def make_user(role):
    return User.objects.create_user(f"u{secrets.token_hex(4)}", password=secrets.token_urlsafe(16), role=role)


def client_for(user):
    client = APIClient()
    client.force_authenticate(user)
    return client


def make_employee(first="Asha", email=None, **kw):
    kw.setdefault("date_of_joining", date(2024, 1, 15))
    return Employee.objects.create(
        first_name=first, work_email=email or f"{first.lower()}{secrets.token_hex(3)}@example.com", **kw
    )


def payload(**kw):
    base = {"first_name": "Ravi", "last_name": "Kumar", "work_email": "ravi@example.com", "date_of_joining": "2024-03-01"}
    base.update(kw)
    return base


def test_login_required():
    assert APIClient().get(URL).status_code == 401
    assert APIClient().post(URL, payload()).status_code == 401


def test_employee_ids_are_generated_in_order():
    hr = client_for(make_user(Role.HR))
    a = hr.post(URL, payload()).json()
    b = hr.post(URL, payload(work_email="b@example.com")).json()
    assert a["employee_id"].startswith("EMP-") and b["employee_id"].startswith("EMP-")
    assert a["employee_id"] < b["employee_id"]
    assert hr.post(URL, payload(work_email="c@example.com", employee_id="EMP-9999")).json()["employee_id"] != "EMP-9999"


@pytest.mark.parametrize("role,expected", [(Role.ADMIN, 201), (Role.HR, 201), (Role.MANAGER, 403), (Role.EMPLOYEE, 403)])
def test_only_admin_and_hr_can_create(role, expected):
    assert client_for(make_user(role)).post(URL, payload()).status_code == expected


def test_visibility_by_role():
    mgr_user, emp_user = make_user(Role.MANAGER), make_user(Role.EMPLOYEE)
    boss = make_employee("Boss", user=mgr_user)
    mine = make_employee("Mine", user=emp_user, manager=boss)
    other = make_employee("Other")
    stranger = make_employee("Stranger", manager=other)

    def ids(user):
        return {e["id"] for e in client_for(user).get(URL).json()["results"]}

    assert ids(make_user(Role.HR)) == {boss.pk, mine.pk, other.pk, stranger.pk}
    assert ids(mgr_user) == {boss.pk, mine.pk}
    assert ids(emp_user) == {mine.pk}
    assert client_for(emp_user).get(f"{URL}{other.pk}/").status_code == 404
    assert client_for(mgr_user).get(f"{URL}{stranger.pk}/").status_code == 404


def test_private_fields_hidden_from_non_hr():
    mgr_user, emp_user = make_user(Role.MANAGER), make_user(Role.EMPLOYEE)
    boss = make_employee("Boss", user=mgr_user)
    mine = make_employee("Mine", user=emp_user, manager=boss, phone="+91 98765 43210", date_of_birth=date(1995, 5, 5))
    seen_by_manager = client_for(mgr_user).get(f"{URL}{mine.pk}/").json()
    assert "phone" not in seen_by_manager and "date_of_birth" not in seen_by_manager
    seen_by_self = client_for(emp_user).get(f"{URL}{mine.pk}/").json()
    assert seen_by_self["phone"] and seen_by_self["date_of_birth"]
    assert client_for(make_user(Role.HR)).get(f"{URL}{mine.pk}/").json()["phone"]


def test_me_endpoint():
    emp_user = make_user(Role.EMPLOYEE)
    assert client_for(emp_user).get(f"{URL}me/").status_code == 404
    make_employee("Me", user=emp_user)
    assert client_for(emp_user).get(f"{URL}me/").json()["first_name"] == "Me"


def test_non_hr_cannot_edit_even_own_record():
    emp_user = make_user(Role.EMPLOYEE)
    mine = make_employee("Me", user=emp_user)
    assert client_for(emp_user).patch(f"{URL}{mine.pk}/", {"first_name": "Hacker"}).status_code == 403
    assert client_for(emp_user).delete(f"{URL}{mine.pk}/").status_code == 403


@pytest.mark.parametrize(
    "bad",
    [
        {"first_name": "  "},
        {"work_email": "not-an-email"},
        {"phone": "abc"},
        {"phone": "1" * 30},
        {"date_of_joining": "31-12-2024"},
        {"date_of_birth": (date.today() + timedelta(days=1)).isoformat()},
        {"date_of_birth": "2015-01-01"},
    ],
)
def test_invalid_input_rejected(bad):
    res = client_for(make_user(Role.HR)).post(URL, payload(**bad))
    assert res.status_code == 400
    assert Employee.objects.count() == 0


def test_duplicate_email_rejected_ignoring_case():
    make_employee(email="dup@example.com")
    res = client_for(make_user(Role.HR)).post(URL, payload(work_email="DUP@example.com"))
    assert res.status_code == 400


def test_database_also_blocks_duplicate_email():
    make_employee(email="dup@example.com")
    with pytest.raises(IntegrityError), transaction.atomic():
        make_employee(email="DUP@example.com")


def test_inactive_department_and_designation_rejected():
    dept = Department.objects.create(name="Old", is_active=False)
    desg = Designation.objects.create(title="Old", is_active=False)
    hr = client_for(make_user(Role.HR))
    assert hr.post(URL, payload(department=dept.pk)).status_code == 400
    assert hr.post(URL, payload(designation=desg.pk)).status_code == 400


def test_manager_rules():
    a = make_employee("A")
    b = make_employee("B", manager=a)
    c = make_employee("C", manager=b)
    hr = client_for(make_user(Role.HR))
    assert hr.patch(f"{URL}{a.pk}/", {"manager": a.pk}).status_code == 400  # self
    assert hr.patch(f"{URL}{a.pk}/", {"manager": c.pk}).status_code == 400  # loop
    assert hr.patch(f"{URL}{c.pk}/", {"manager": a.pk}).status_code == 200
    gone = make_employee("Gone", status=Status.INACTIVE)
    assert hr.patch(f"{URL}{c.pk}/", {"manager": gone.pk}).status_code == 400


def test_delete_deactivates_employee_and_blocks_login():
    emp_user = make_user(Role.EMPLOYEE)
    emp = make_employee("Leaver", user=emp_user)
    assert client_for(make_user(Role.HR)).delete(f"{URL}{emp.pk}/").status_code == 204
    emp.refresh_from_db()
    emp_user.refresh_from_db()
    assert emp.status == Status.INACTIVE and emp_user.is_active is False


def test_reactivating_restores_login():
    emp_user = make_user(Role.EMPLOYEE)
    emp = make_employee("Back", user=emp_user, status=Status.INACTIVE)
    emp_user.refresh_from_db()
    assert emp_user.is_active is False
    assert client_for(make_user(Role.HR)).patch(f"{URL}{emp.pk}/", {"status": "ACTIVE"}).status_code == 200
    emp_user.refresh_from_db()
    assert emp_user.is_active is True


def test_hr_cannot_deactivate_own_record():
    hr_user = make_user(Role.HR)
    emp = make_employee("Self", user=hr_user)
    hr = client_for(hr_user)
    assert hr.delete(f"{URL}{emp.pk}/").status_code == 400
    assert hr.patch(f"{URL}{emp.pk}/", {"status": "INACTIVE"}).status_code == 400
    emp.refresh_from_db()
    assert emp.status == Status.ACTIVE


def test_one_login_cannot_be_linked_twice():
    user = make_user(Role.EMPLOYEE)
    make_employee("One", user=user)
    assert client_for(make_user(Role.HR)).post(URL, payload(user=user.pk)).status_code == 400


def test_department_with_employees_cannot_be_hard_deleted():
    dept = Department.objects.create(name="Eng")
    make_employee("E", department=dept)
    from django.db.models import ProtectedError
    with pytest.raises(ProtectedError):
        dept.delete()


def test_search_filter_and_pagination():
    dept = Department.objects.create(name="Eng")
    for i in range(30):
        make_employee(f"Emp{i:02d}", department=dept if i < 10 else None, status=Status.ACTIVE if i % 3 else Status.INACTIVE)
    hr = client_for(make_user(Role.HR))
    assert len(hr.get(URL).json()["results"]) == 25
    assert hr.get(f"{URL}?department={dept.pk}").json()["count"] == 10
    assert hr.get(f"{URL}?search=Emp07").json()["count"] == 1
    assert hr.get(f"{URL}?status=INACTIVE").json()["count"] == 10
    assert hr.get(f"{URL}?status=BOGUS").status_code == 400
    assert hr.get(f"{URL}?department=abc").status_code == 400


def test_list_query_count_does_not_grow(django_assert_num_queries):
    dept = Department.objects.create(name="Eng")
    desg = Designation.objects.create(title="Dev")
    boss = make_employee("Boss")
    for i in range(15):
        make_employee(f"E{i}", department=dept, designation=desg, manager=boss)
    hr = client_for(make_user(Role.HR))
    hr.get(URL)
    with django_assert_num_queries(2):  # count + one joined page query
        hr.get(URL)
