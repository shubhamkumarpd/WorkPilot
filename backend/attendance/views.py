import re
from calendar import monthrange
from datetime import date

from django.db import IntegrityError, transaction
from django.db.models import Count, DurationField, ExpressionWrapper, F, Sum
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from accounts.models import Role
from employees.models import Employee, Status
from employees.scope import visible_employees
from leave.models import LeaveRequest, LeaveStatus

from .models import AttendanceRecord
from .serializers import AttendanceSerializer, CorrectionSerializer

MONTH_RE = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")


def _active_employee(user):
    employee = Employee.objects.filter(user=user, status=Status.ACTIVE).first()
    if employee is None:
        raise ValidationError("No active employee record is linked to your login.")
    return employee


def _date_param(params, name):
    value = params.get(name)
    if not value:
        return None
    parsed = parse_date(value)
    if parsed is None:
        raise ValidationError({name: "Use a date like 2026-12-31."})
    return parsed


class AttendanceViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Employees check in and out for themselves. Visibility: Admin/HR all, Manager self + reports, Employee self.
    Only Admin/HR can correct a record (reason required, never their own)."""

    serializer_class = AttendanceSerializer

    def get_queryset(self):
        qs = AttendanceRecord.objects.filter(employee__in=visible_employees(self.request.user)).select_related("employee")
        p = self.request.query_params
        employee = p.get("employee")
        if employee:
            if not employee.isdigit():
                raise ValidationError({"employee": "Must be a number."})
            qs = qs.filter(employee_id=int(employee))
        if (start := _date_param(p, "from")) is not None:
            qs = qs.filter(date__gte=start)
        if (end := _date_param(p, "to")) is not None:
            qs = qs.filter(date__lte=end)
        return qs

    @action(detail=False, methods=["post"], url_path="check-in")
    def check_in(self, request):
        employee = _active_employee(request.user)
        now = timezone.now()
        today = timezone.localdate()
        on_leave = LeaveRequest.objects.filter(
            employee=employee, status=LeaveStatus.APPROVED, start_date__lte=today, end_date__gte=today
        ).exists()
        if on_leave:
            raise ValidationError("You are on approved leave today.")
        try:
            with transaction.atomic():
                record = AttendanceRecord.objects.create(employee=employee, date=today, check_in=now)
        except IntegrityError:  # already checked in today (also covers two taps at the same moment)
            raise ValidationError("You have already checked in today.")
        return Response(self.get_serializer(record).data, status=201)

    @action(detail=False, methods=["post"], url_path="check-out")
    def check_out(self, request):
        employee = _active_employee(request.user)
        with transaction.atomic():
            record = AttendanceRecord.objects.select_for_update().select_related("employee").filter(
                employee=employee, date=timezone.localdate()
            ).first()
            if record is None:
                raise ValidationError("You have not checked in today.")
            if record.check_out is not None:
                raise ValidationError("You have already checked out today.")
            record.check_out = max(timezone.now(), record.check_in)
            record.save()
        return Response(self.get_serializer(record).data)

    @action(detail=False, methods=["get"])
    def today(self, request):
        employee = _active_employee(request.user)
        record = AttendanceRecord.objects.select_related("employee").filter(employee=employee, date=timezone.localdate()).first()
        return Response({"record": self.get_serializer(record).data if record else None})

    @action(detail=True, methods=["post"])
    def correct(self, request, pk=None):
        if request.user.role not in (Role.ADMIN, Role.HR):
            raise PermissionDenied("Only HR or Admin can correct attendance.")
        with transaction.atomic():
            visible = self.get_object()
            record = AttendanceRecord.objects.select_for_update(of=("self",)).select_related("employee").get(pk=visible.pk)
            if record.employee.user_id == request.user.pk:
                raise PermissionDenied("You cannot correct your own attendance.")
            data = CorrectionSerializer(data=request.data, context={"record": record})
            data.is_valid(raise_exception=True)
            for field in ("check_in", "check_out"):
                if field in data.validated_data:
                    setattr(record, field, data.validated_data[field])
            record.note = data.validated_data["note"]
            record.save()
        return Response(self.get_serializer(record).data)

    @action(detail=False, methods=["get"])
    def summary(self, request):
        """?month=2026-12 (default this month) and optional ?employee=<id> for someone you may see."""
        month = request.query_params.get("month")
        today = timezone.localdate()
        if month:
            match = MONTH_RE.match(month)
            if not match:
                raise ValidationError({"month": "Use the format 2026-12."})
            year, mon = int(match.group(1)), int(match.group(2))
        else:
            year, mon = today.year, today.month
        employee_id = request.query_params.get("employee")
        if employee_id and not employee_id.isdigit():
            raise ValidationError({"employee": "Must be a number."})
        people = visible_employees(request.user)
        employee = people.filter(pk=int(employee_id)).first() if employee_id else people.filter(user=request.user).first()
        if employee is None:
            raise ValidationError("No employee found for this summary.")
        first, last = date(year, mon, 1), date(year, mon, monthrange(year, mon)[1])
        records = AttendanceRecord.objects.filter(employee=employee, date__range=(first, last))
        worked = ExpressionWrapper(F("check_out") - F("check_in"), output_field=DurationField())
        agg = records.aggregate(days=Count("id"), closed=Count("check_out"), total=Sum(worked))
        total = agg["total"]
        incomplete = records.filter(check_out__isnull=True, date__lt=today).count()
        return Response({
            "employee": employee.pk, "month": f"{year:04d}-{mon:02d}",
            "days_present": agg["days"],
            "total_minutes": int(total.total_seconds() // 60) if total else 0,
            "incomplete_days": incomplete,
        })
