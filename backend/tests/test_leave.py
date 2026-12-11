import secrets
from datetime import date, timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import Role, User
from audit.models import Action, AuditLog
from employees.models import Employee
from leave.models import LeaveRequest, LeaveStatus, LeaveType
from leave.rules import working_days

pytestmark = pytest.mark.django_db
REQ = "/api/leave-requests/"


def make_user(role):
    password = secrets.token_urlsafe(16)
    user = User.objects.create_user(f"u{secrets.token_hex(4)}", password=password, role=role)
    user.plain_password = password
    return user


def login(user):
    client = APIClient()
    res = client.post("/api/auth/login/", {"username": user.username, "password": user.plain_password})
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.json()['access']}")
    return client


def make_person(role=Role.EMPLOYEE, manager=None, name="Asha"):
    user = make_user(role)
    emp = Employee.objects.create(
        first_name=name, work_email=f"{name.lower()}{secrets.token_hex(3)}@example.com",
        date_of_joining=date(2024, 1, 1), user=user, manager=manager,
    )
    return user, emp, login(user)


TODAY = date(2026, 3, 4)  # a Wednesday in the middle of a year, so results never depend on the real date


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(timezone, "localdate", lambda *a, **k: TODAY)


def monday(weeks_ahead=2):
    return TODAY + timedelta(days=(7 - TODAY.weekday()) % 7 or 7) + timedelta(weeks=weeks_ahead - 1)


def body(lt, start=None, days=2, **kw):
    start = start or monday()
    data = {"leave_type": lt.pk, "start_date": start.isoformat(), "end_date": (start + timedelta(days=days - 1)).isoformat(), "reason": "family"}
    data.update(kw)
    return data


@pytest.fixture
def casual():
    return LeaveType.objects.get(name="Casual Leave")


@pytest.fixture
def sick():
    return LeaveType.objects.get(name="Sick Leave")


def test_default_leave_types_exist():
    assert dict(LeaveType.objects.values_list("name", "annual_quota")) == {"Casual Leave": 12, "Sick Leave": 12}


def test_working_days_skips_weekends():
    mon = date(2026, 12, 14)
    assert working_days(mon, mon + timedelta(days=6)) == 5
    assert working_days(date(2026, 12, 19), date(2026, 12, 20)) == 0  # Sat-Sun


def test_login_required():
    assert APIClient().get(REQ).status_code == 401
    assert APIClient().post(REQ, {}).status_code == 401
    assert APIClient().get("/api/leave-types/").status_code == 401


def test_leave_types_read_for_all_write_for_hr_only():
    assert login(make_user(Role.EMPLOYEE)).get("/api/leave-types/").json()["count"] == 2
    assert login(make_user(Role.EMPLOYEE)).post("/api/leave-types/", {"name": "X", "annual_quota": 1}).status_code == 403
    hr = login(make_user(Role.HR))
    assert hr.post("/api/leave-types/", {"name": "Study Leave", "annual_quota": 5}).status_code == 201
    assert hr.post("/api/leave-types/", {"name": "study leave", "annual_quota": 5}).status_code == 400
    assert hr.post("/api/leave-types/", {"name": "Bad", "annual_quota": -1}).status_code == 400
    assert hr.post("/api/leave-types/", {"name": "Bad", "annual_quota": 400}).status_code == 400


def test_employee_can_request_and_days_are_counted_by_server(casual):
    _, emp, client = make_person()
    start = monday()
    res = client.post(REQ, {**body(casual, start, days=7), "days": 99})  # Mon..Sun
    assert res.status_code == 201
    data = res.json()
    assert data["days"] == 5 and data["status"] == "PENDING" and data["employee"] == emp.pk


def test_cannot_request_for_someone_else_or_set_status(casual):
    _, emp, client = make_person()
    other_user, other, _ = make_person(name="Other")
    res = client.post(REQ, {**body(casual), "employee": other.pk, "status": "APPROVED", "days": 50})
    assert res.status_code == 201
    leave = LeaveRequest.objects.get()
    assert leave.employee_id == emp.pk and leave.status == LeaveStatus.PENDING and leave.days == 2


def test_user_without_employee_record_cannot_request(casual):
    client = login(make_user(Role.EMPLOYEE))
    assert client.post(REQ, body(casual)).status_code == 400


def test_inactive_employee_cannot_request(casual):
    user, emp, client = make_person()
    emp.status = "INACTIVE"
    emp.save()
    assert login_fails(user)


def login_fails(user):
    return APIClient().post("/api/auth/login/", {"username": user.username, "password": user.plain_password}).status_code == 401


@pytest.mark.parametrize(
    "change",
    [
        {"end_date": "2000-01-01"},                                   # before start
        {"start_date": "2020-01-01", "end_date": "2020-01-02"},       # too far in the past
        {"start_date": "31-12-2026"},                                 # bad format
        {"leave_type": 99999},                                        # unknown type
        {"reason": "x" * 501},
        {"leave_type": None},
    ],
)
def test_invalid_requests_rejected(casual, change):
    _, _, client = make_person()
    assert client.post(REQ, body(casual, **change)).status_code == 400
    assert LeaveRequest.objects.count() == 0


def test_weekend_only_request_rejected(casual):
    _, _, client = make_person()
    saturday = monday() + timedelta(days=5)
    res = client.post(REQ, body(casual, saturday, days=2))
    assert res.status_code == 400 and "no working days" in str(res.json())


def test_request_must_stay_within_one_year_and_60_days(casual):
    _, _, client = make_person()
    year_end = date(TODAY.year, 12, 30)
    assert client.post(REQ, body(casual, year_end, days=5)).status_code == 400
    assert client.post(REQ, body(casual, monday(), days=61)).status_code == 400


def test_inactive_leave_type_rejected(casual):
    casual.is_active = False
    casual.save()
    _, _, client = make_person()
    assert client.post(REQ, body(casual)).status_code == 400


def test_overlap_is_rejected_but_rejected_or_cancelled_do_not_block(casual, sick):
    _, _, client = make_person()
    first = client.post(REQ, body(casual, monday(), days=3)).json()
    assert client.post(REQ, body(sick, monday() + timedelta(days=2), days=2)).status_code == 400  # overlaps day 3
    assert client.post(f"{REQ}{first['id']}/cancel/").status_code == 200
    assert client.post(REQ, body(sick, monday() + timedelta(days=2), days=2)).status_code == 201


def test_balance_is_enforced_and_restored_after_reject(casual):
    mgr_user, mgr, mgr_client = make_person(Role.MANAGER, name="Boss")
    _, emp, client = make_person(manager=mgr)
    first = client.post(REQ, body(casual, monday(2), days=5))  # 5
    second = client.post(REQ, body(casual, monday(3), days=5))  # 10
    assert first.status_code == second.status_code == 201
    over = client.post(REQ, body(casual, monday(4), days=5))  # 15 > 12
    assert over.status_code == 400 and "2 day(s) left" in str(over.json())
    assert client.post(REQ, body(casual, monday(4), days=3)).status_code == 400  # 13 > 12
    assert mgr_client.post(f"{REQ}{second.json()['id']}/reject/", {"note": "busy period"}).status_code == 200
    assert client.post(REQ, body(casual, monday(4), days=5)).status_code == 201  # 10 again


def test_balance_endpoint(casual, sick):
    mgr_user, mgr, mgr_client = make_person(Role.MANAGER, name="Boss")
    _, emp, client = make_person(manager=mgr)
    a = client.post(REQ, body(casual, monday(2), days=3)).json()
    b = client.post(REQ, body(casual, monday(3), days=2)).json()
    mgr_client.post(f"{REQ}{a['id']}/approve/")
    rows = {r["leave_type_name"]: r for r in client.get(f"{REQ}balance/").json()}
    assert rows["Casual Leave"]["approved"] == 3 and rows["Casual Leave"]["pending"] == 2 and rows["Casual Leave"]["remaining"] == 7
    assert rows["Sick Leave"]["remaining"] == 12
    assert mgr_client.get(f"{REQ}balance/?employee={emp.pk}").status_code == 200  # manager sees report
    assert client.get(f"{REQ}balance/?employee={mgr.pk}").status_code == 400      # employee cannot see boss
    assert client.get(f"{REQ}balance/?year=1999").status_code == 400
    assert client.get(f"{REQ}balance/?year=abc").status_code == 400


def test_manager_approves_direct_report(casual):
    mgr_user, mgr, mgr_client = make_person(Role.MANAGER, name="Boss")
    _, emp, client = make_person(manager=mgr)
    leave_id = client.post(REQ, body(casual)).json()["id"]
    res = mgr_client.post(f"{REQ}{leave_id}/approve/", {"note": "enjoy"})
    assert res.status_code == 200
    leave = LeaveRequest.objects.get(pk=leave_id)
    assert leave.status == LeaveStatus.APPROVED and leave.decided_by_id == mgr_user.pk and leave.decided_at and leave.decision_note == "enjoy"


def test_hr_can_approve_anyones_leave(casual):
    _, _, client = make_person()
    hr_user, _, hr_client = make_person(Role.HR, name="Hira")
    leave_id = client.post(REQ, body(casual)).json()["id"]
    assert hr_client.post(f"{REQ}{leave_id}/approve/").status_code == 200


def test_unrelated_manager_cannot_see_or_decide(casual):
    _, _, client = make_person()
    _, _, other_mgr = make_person(Role.MANAGER, name="Other")
    leave_id = client.post(REQ, body(casual)).json()["id"]
    assert other_mgr.get(f"{REQ}{leave_id}/").status_code == 404
    assert other_mgr.post(f"{REQ}{leave_id}/approve/").status_code == 404
    assert LeaveRequest.objects.get().status == LeaveStatus.PENDING


def test_employee_cannot_approve_even_own_or_colleague_request(casual):
    _, _, client = make_person()
    leave_id = client.post(REQ, body(casual)).json()["id"]
    assert client.post(f"{REQ}{leave_id}/approve/").status_code == 403
    assert LeaveRequest.objects.get().status == LeaveStatus.PENDING


def test_nobody_can_approve_their_own_leave_not_even_hr(casual):
    _, _, hr_client = make_person(Role.HR, name="Hira")
    leave_id = hr_client.post(REQ, body(casual)).json()["id"]
    assert hr_client.post(f"{REQ}{leave_id}/approve/").status_code == 403
    admin_user, _, admin_client = make_person(Role.ADMIN, name="Adi")
    assert admin_client.post(f"{REQ}{leave_id}/approve/").status_code == 200  # a different person can


def test_reject_needs_a_reason_and_decision_is_final(casual):
    mgr_user, mgr, mgr_client = make_person(Role.MANAGER, name="Boss")
    _, _, client = make_person(manager=mgr)
    leave_id = client.post(REQ, body(casual)).json()["id"]
    assert mgr_client.post(f"{REQ}{leave_id}/reject/").status_code == 400
    assert mgr_client.post(f"{REQ}{leave_id}/reject/", {"note": "  "}).status_code == 400
    assert mgr_client.post(f"{REQ}{leave_id}/reject/", {"note": "x" * 501}).status_code == 400
    assert mgr_client.post(f"{REQ}{leave_id}/reject/", {"note": "team deadline"}).status_code == 200
    assert mgr_client.post(f"{REQ}{leave_id}/approve/").status_code == 400
    assert mgr_client.post(f"{REQ}{leave_id}/reject/", {"note": "again"}).status_code == 400
    assert LeaveRequest.objects.get().status == LeaveStatus.REJECTED


def test_cancel_rules(casual):
    mgr_user, mgr, mgr_client = make_person(Role.MANAGER, name="Boss")
    _, _, client = make_person(manager=mgr)
    _, _, colleague = make_person(name="Colleague")
    leave_id = client.post(REQ, body(casual)).json()["id"]
    assert colleague.post(f"{REQ}{leave_id}/cancel/").status_code == 404   # cannot even see it
    assert mgr_client.post(f"{REQ}{leave_id}/cancel/").status_code == 403  # manager decides, does not cancel
    assert client.post(f"{REQ}{leave_id}/cancel/").status_code == 200
    assert client.post(f"{REQ}{leave_id}/cancel/").status_code == 400      # already cancelled


def test_approved_leave_can_be_cancelled_only_before_it_starts(casual):
    mgr_user, mgr, mgr_client = make_person(Role.MANAGER, name="Boss")
    _, emp, client = make_person(manager=mgr)
    future = client.post(REQ, body(casual)).json()["id"]
    mgr_client.post(f"{REQ}{future}/approve/")
    assert client.post(f"{REQ}{future}/cancel/").status_code == 200
    started = LeaveRequest.objects.create(
        employee=emp, leave_type=casual, start_date=TODAY, end_date=TODAY, days=1, status="APPROVED"
    )
    assert client.post(f"{REQ}{started.pk}/cancel/").status_code == 400


def test_requests_cannot_be_edited_or_deleted_through_the_api(casual):
    _, _, client = make_person()
    leave_id = client.post(REQ, body(casual)).json()["id"]
    assert client.patch(f"{REQ}{leave_id}/", {"days": 1}).status_code == 405
    assert client.put(f"{REQ}{leave_id}/", body(casual)).status_code == 405
    assert client.delete(f"{REQ}{leave_id}/").status_code == 405


def test_visibility_and_filters(casual, sick):
    mgr_user, mgr, mgr_client = make_person(Role.MANAGER, name="Boss")
    _, emp, client = make_person(manager=mgr)
    _, other, other_client = make_person(name="Other")
    mine = client.post(REQ, body(casual, monday(2), days=2)).json()
    client.post(REQ, body(sick, monday(3), days=2))
    other_client.post(REQ, body(casual, monday(2), days=2))
    hr = login(make_user(Role.HR))

    assert client.get(REQ).json()["count"] == 2
    assert mgr_client.get(REQ).json()["count"] == 2           # reports only, not Other
    assert other_client.get(REQ).json()["count"] == 1
    assert hr.get(REQ).json()["count"] == 3
    assert hr.get(f"{REQ}?employee={emp.pk}").json()["count"] == 2
    assert hr.get(f"{REQ}?leave_type={sick.pk}").json()["count"] == 1
    assert hr.get(f"{REQ}?status=PENDING").json()["count"] == 3
    assert hr.get(f"{REQ}?status=APPROVED").json()["count"] == 0
    assert hr.get(f"{REQ}?from={monday(3).isoformat()}").json()["count"] == 1
    assert hr.get(f"{REQ}?to={monday(2).isoformat()}").json()["count"] == 2
    for bad in ("status=BOGUS", "employee=abc", "leave_type=x", "from=yesterday"):
        assert hr.get(f"{REQ}?{bad}").status_code == 400
    assert other_client.get(f"{REQ}{mine['id']}/").status_code == 404


def test_list_query_count_is_constant(casual, django_assert_num_queries):
    _, emp, client = make_person()
    for i in range(1, 9):
        LeaveRequest.objects.create(employee=emp, leave_type=casual, start_date=monday(i), end_date=monday(i), days=1)
    client.get(REQ)
    with django_assert_num_queries(3):  # logged-in user + count + one page (joined)
        client.get(REQ)


def test_leave_changes_are_audited_and_private_text_is_masked(casual):
    mgr_user, mgr, mgr_client = make_person(Role.MANAGER, name="Boss")
    _, emp, client = make_person(manager=mgr)
    leave_id = client.post(REQ, body(casual, reason="medical procedure")).json()["id"]
    mgr_client.post(f"{REQ}{leave_id}/approve/", {"note": "get well soon"})

    created = AuditLog.objects.get(entity="leave.leaverequest", action=Action.CREATE)
    assert created.actor_username == emp.user.username
    assert created.changes["reason"] == [None, "***"]
    update = AuditLog.objects.get(entity="leave.leaverequest", action=Action.UPDATE)
    assert update.actor_id == mgr_user.pk
    assert update.changes["status"] == ["PENDING", "APPROVED"]
    assert update.changes["decision_note"] == ["", "***"] or update.changes["decision_note"] == [None, "***"]
    assert "medical" not in str(list(AuditLog.objects.values_list("changes", flat=True)))
    assert "get well" not in str(list(AuditLog.objects.values_list("changes", flat=True)))


def test_employee_with_leave_cannot_be_hard_deleted(casual):
    _, emp, client = make_person()
    client.post(REQ, body(casual))
    from django.db.models import ProtectedError
    with pytest.raises(ProtectedError):
        emp.delete()
