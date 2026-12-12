import secrets
from datetime import date, datetime, timedelta, timezone as dt_tz
from zoneinfo import ZoneInfo

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import Role, User
from attendance.models import AttendanceRecord
from audit.models import Action, AuditLog
from employees.models import Employee
from leave.models import LeaveRequest, LeaveStatus, LeaveType

pytestmark = pytest.mark.django_db
URL = "/api/attendance/"
IST = ZoneInfo("Asia/Kolkata")


class Clock:
    def __init__(self):
        self.now = datetime(2026, 3, 4, 9, 0, tzinfo=IST)  # a Wednesday morning

    def set(self, y, m, d, hh=9, mm=0):
        self.now = datetime(y, m, d, hh, mm, tzinfo=IST)

    def advance(self, **kw):
        self.now += timedelta(**kw)


@pytest.fixture
def clock(monkeypatch):
    c = Clock()
    real_localtime = timezone.localtime
    monkeypatch.setattr(timezone, "now", lambda: c.now.astimezone(dt_tz.utc))
    monkeypatch.setattr(timezone, "localdate", lambda *a, **k: real_localtime(c.now).date())
    return c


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


def test_login_required():
    for method, path in [("get", URL), ("get", f"{URL}today/"), ("post", f"{URL}check-in/"), ("post", f"{URL}check-out/"), ("get", f"{URL}summary/")]:
        assert getattr(APIClient(), method)(path).status_code == 401


def test_check_in_uses_server_time_and_ignores_client_values(clock):
    _, emp, client = make_person()
    res = client.post(f"{URL}check-in/", {"check_in": "2000-01-01T00:00:00Z", "date": "2000-01-01", "employee": 999})
    assert res.status_code == 201
    rec = AttendanceRecord.objects.get()
    assert rec.employee_id == emp.pk and rec.date == date(2026, 3, 4)
    assert rec.check_in == clock.now and rec.check_out is None
    assert res.json()["worked_minutes"] is None and res.json()["incomplete"] is False


def test_check_in_twice_is_refused(clock):
    _, _, client = make_person()
    assert client.post(f"{URL}check-in/").status_code == 201
    clock.advance(minutes=5)
    res = client.post(f"{URL}check-in/")
    assert res.status_code == 400 and "already checked in" in str(res.json())
    assert AttendanceRecord.objects.count() == 1


def test_database_blocks_duplicate_day_and_bad_times(clock):
    _, emp, _ = make_person()
    AttendanceRecord.objects.create(employee=emp, date=date(2026, 3, 4), check_in=clock.now)
    with pytest.raises(IntegrityError), transaction.atomic():
        AttendanceRecord.objects.create(employee=emp, date=date(2026, 3, 4), check_in=clock.now)
    with pytest.raises(IntegrityError), transaction.atomic():
        AttendanceRecord.objects.create(employee=emp, date=date(2026, 3, 5), check_in=clock.now, check_out=clock.now - timedelta(hours=1))


def test_user_without_employee_record_cannot_check_in(clock):
    client = login(make_user(Role.EMPLOYEE))
    assert client.post(f"{URL}check-in/").status_code == 400
    assert client.post(f"{URL}check-out/").status_code == 400
    assert client.get(f"{URL}today/").status_code == 400


def test_check_out_flow_and_worked_minutes(clock):
    _, _, client = make_person()
    assert client.post(f"{URL}check-out/").status_code == 400  # not checked in
    client.post(f"{URL}check-in/")
    clock.advance(hours=8, minutes=30)
    res = client.post(f"{URL}check-out/")
    assert res.status_code == 200 and res.json()["worked_minutes"] == 510
    assert client.post(f"{URL}check-out/").status_code == 400  # twice
    assert client.get(f"{URL}today/").json()["record"]["worked_minutes"] == 510


def test_today_is_null_before_check_in(clock):
    _, _, client = make_person()
    res = client.get(f"{URL}today/")
    assert res.status_code == 200 and res.json() == {"record": None}
    client.post(f"{URL}check-in/")
    assert client.get(f"{URL}today/").json()["record"]["check_out"] is None


def test_check_out_next_day_is_refused_and_old_record_is_flagged_incomplete(clock):
    _, _, client = make_person()
    client.post(f"{URL}check-in/")
    clock.set(2026, 3, 5, 9, 0)
    assert client.post(f"{URL}check-out/").status_code == 400
    listing = client.get(URL).json()["results"]
    assert listing[0]["incomplete"] is True
    assert client.post(f"{URL}check-in/").status_code == 201  # new day works


def test_check_in_blocked_only_by_approved_leave_covering_today(clock):
    _, emp, client = make_person()
    lt = LeaveType.objects.get(name="Casual Leave")
    for status, start, end in [
        (LeaveStatus.PENDING, date(2026, 3, 4), date(2026, 3, 4)),
        (LeaveStatus.REJECTED, date(2026, 3, 4), date(2026, 3, 4)),
        (LeaveStatus.APPROVED, date(2026, 3, 5), date(2026, 3, 6)),   # tomorrow
    ]:
        LeaveRequest.objects.create(employee=emp, leave_type=lt, start_date=start, end_date=end, days=1, status=status)
    assert client.post(f"{URL}check-in/").status_code == 201
    clock.set(2026, 3, 5)
    res = client.post(f"{URL}check-in/")
    assert res.status_code == 400 and "approved leave" in str(res.json())


def test_visibility_and_filters(clock):
    mgr_user, mgr, mgr_client = make_person(Role.MANAGER, name="Boss")
    _, emp, client = make_person(manager=mgr)
    _, other, other_client = make_person(name="Other")
    for c in (client, other_client, mgr_client):
        c.post(f"{URL}check-in/")
    clock.set(2026, 3, 5)
    client.post(f"{URL}check-in/")
    hr = login(make_user(Role.HR))
    assert client.get(URL).json()["count"] == 2
    assert mgr_client.get(URL).json()["count"] == 3   # self + report (2 days)
    assert other_client.get(URL).json()["count"] == 1
    assert hr.get(URL).json()["count"] == 4
    assert hr.get(f"{URL}?employee={emp.pk}").json()["count"] == 2
    assert hr.get(f"{URL}?from=2026-03-05").json()["count"] == 1
    assert hr.get(f"{URL}?to=2026-03-04").json()["count"] == 3
    for bad in ("employee=abc", "from=yesterday", "to=05-03-2026"):
        assert hr.get(f"{URL}?{bad}").status_code == 400
    mine = client.get(URL).json()["results"][0]["id"]
    assert other_client.get(f"{URL}{mine}/").status_code == 404


def test_records_cannot_be_created_edited_or_deleted_directly(clock):
    _, _, client = make_person()
    client.post(f"{URL}check-in/")
    rec = AttendanceRecord.objects.get()
    assert client.post(URL, {"check_in": "2026-03-04T10:00:00Z"}).status_code == 405
    assert client.patch(f"{URL}{rec.pk}/", {"check_out": "2026-03-04T10:00:00Z"}).status_code == 405
    assert client.delete(f"{URL}{rec.pk}/").status_code == 405


def test_only_hr_or_admin_can_correct_and_reason_is_required(clock):
    mgr_user, mgr, mgr_client = make_person(Role.MANAGER, name="Boss")
    _, emp, client = make_person(manager=mgr)
    client.post(f"{URL}check-in/")
    rec = AttendanceRecord.objects.get()
    clock.advance(hours=10)
    body = {"check_out": "2026-03-04T12:30:00Z", "note": "forgot to check out"}
    assert client.post(f"{URL}{rec.pk}/correct/", body).status_code == 403
    assert mgr_client.post(f"{URL}{rec.pk}/correct/", body).status_code == 403
    hr_user, hr_emp, hr = make_person(Role.HR, name="Hira")
    assert hr.post(f"{URL}{rec.pk}/correct/", {"check_out": body["check_out"]}).status_code == 400
    assert hr.post(f"{URL}{rec.pk}/correct/", {"check_out": body["check_out"], "note": "  "}).status_code == 400
    assert hr.post(f"{URL}{rec.pk}/correct/", {"note": "nothing to change"}).status_code == 400
    res = hr.post(f"{URL}{rec.pk}/correct/", body)
    assert res.status_code == 200 and res.json()["note"] == "forgot to check out"
    rec.refresh_from_db()
    assert rec.check_out is not None


def test_correction_validation(clock):
    _, _, client = make_person()
    client.post(f"{URL}check-in/")
    rec = AttendanceRecord.objects.get()
    clock.advance(hours=9)
    hr = login(make_user(Role.HR))
    url = f"{URL}{rec.pk}/correct/"
    assert hr.post(url, {"check_out": "2026-03-04T02:00:00Z", "note": "x"}).status_code == 400   # before check-in (03:30Z)
    assert hr.post(url, {"check_out": "2026-03-05T12:00:00Z", "note": "x"}).status_code == 400   # future
    assert hr.post(url, {"check_in": "2026-03-03T05:00:00Z", "note": "x"}).status_code == 400    # other day
    assert hr.post(url, {"check_out": "not a time", "note": "x"}).status_code == 400
    rec.refresh_from_db()
    assert rec.check_out is None


def test_nobody_corrects_their_own_attendance(clock):
    _, _, hr = make_person(Role.HR, name="Hira")
    hr.post(f"{URL}check-in/")
    rec = AttendanceRecord.objects.get()
    clock.advance(hours=3)
    assert hr.post(f"{URL}{rec.pk}/correct/", {"check_out": "2026-03-04T05:00:00Z", "note": "me"}).status_code == 403
    other_hr = login(make_user(Role.ADMIN))
    assert other_hr.post(f"{URL}{rec.pk}/correct/", {"check_out": "2026-03-04T05:00:00Z", "note": "fix"}).status_code == 200


def test_unrelated_manager_cannot_correct_or_see(clock):
    _, _, client = make_person()
    _, _, other_mgr = make_person(Role.MANAGER, name="Other")
    client.post(f"{URL}check-in/")
    rec = AttendanceRecord.objects.get()
    clock.advance(hours=3)
    assert other_mgr.post(f"{URL}{rec.pk}/correct/", {"check_out": "2026-03-04T05:00:00Z", "note": "x"}).status_code == 403


def test_summary(clock):
    mgr_user, mgr, mgr_client = make_person(Role.MANAGER, name="Boss")
    _, emp, client = make_person(manager=mgr)
    client.post(f"{URL}check-in/"); clock.advance(hours=8); client.post(f"{URL}check-out/")      # 4 Mar: 480 min
    clock.set(2026, 3, 5); client.post(f"{URL}check-in/"); clock.advance(hours=7, minutes=15); client.post(f"{URL}check-out/")  # 435
    clock.set(2026, 3, 6); client.post(f"{URL}check-in/")                                          # left open
    clock.set(2026, 3, 9)
    data = client.get(f"{URL}summary/?month=2026-03").json()
    assert data == {"employee": emp.pk, "month": "2026-03", "days_present": 3, "total_minutes": 915, "incomplete_days": 1}
    assert client.get(f"{URL}summary/").json()["month"] == "2026-03"           # default = current month
    assert client.get(f"{URL}summary/?month=2026-02").json()["days_present"] == 0
    assert mgr_client.get(f"{URL}summary/?month=2026-03&employee={emp.pk}").json()["days_present"] == 3
    assert client.get(f"{URL}summary/?employee={mgr.pk}").status_code == 400    # cannot see boss
    for bad in ("month=2026-13", "month=26-03", "month=march", "month=2026-3"):
        assert client.get(f"{URL}summary/?{bad}").status_code == 400
    assert client.get(f"{URL}summary/?employee=abc").status_code == 400


def test_attendance_actions_are_audited(clock):
    user, emp, client = make_person()
    client.post(f"{URL}check-in/")
    clock.advance(hours=8)
    client.post(f"{URL}check-out/")
    created = AuditLog.objects.get(entity="attendance.attendancerecord", action=Action.CREATE)
    assert created.actor_id == user.pk
    updated = AuditLog.objects.get(entity="attendance.attendancerecord", action=Action.UPDATE)
    assert updated.actor_id == user.pk and list(updated.changes) == ["check_out"]


def test_correction_is_audited_with_old_and_new_value(clock):
    _, _, client = make_person()
    client.post(f"{URL}check-in/")
    rec = AttendanceRecord.objects.get()
    clock.advance(hours=10)
    hr_user = make_user(Role.HR)
    login(hr_user).post(f"{URL}{rec.pk}/correct/", {"check_out": "2026-03-04T12:00:00Z", "note": "forgot"})
    entry = AuditLog.objects.filter(entity="attendance.attendancerecord", action=Action.UPDATE).latest("id")
    assert entry.actor_id == hr_user.pk
    assert entry.changes["check_out"][0] is None and entry.changes["note"] == ["", "forgot"]


def test_list_query_count_is_constant(clock, django_assert_num_queries):
    _, emp, client = make_person()
    for i in range(10):
        AttendanceRecord.objects.create(employee=emp, date=date(2026, 2, 1) + timedelta(days=i), check_in=clock.now)
    client.get(URL)
    with django_assert_num_queries(3):  # logged-in user + count + one page
        client.get(URL)
