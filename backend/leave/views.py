from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework import mixins, status as http, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from accounts.models import Role
from employees.models import Employee, Status
from employees.scope import visible_employees
from organization.views import SoftDeleteModelViewSet

from .models import LeaveRequest, LeaveStatus, LeaveType
from .rules import balances
from .serializers import DecisionSerializer, LeaveRequestSerializer, LeaveTypeSerializer


class LeaveTypeViewSet(SoftDeleteModelViewSet):
    queryset = LeaveType.objects.all()
    serializer_class = LeaveTypeSerializer
    search_fields = ["name"]
    ordering_fields = ["name", "annual_quota"]


def _int_param(params, name):
    value = params.get(name)
    if value is None or value == "":
        return None
    if not value.isdigit():
        raise ValidationError({name: "Must be a number."})
    return int(value)


def _date_param(params, name):
    value = params.get(name)
    if not value:
        return None
    parsed = parse_date(value)
    if parsed is None:
        raise ValidationError({name: "Use a date like 2026-12-31."})
    return parsed


class LeaveRequestViewSet(mixins.CreateModelMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Employees request leave for themselves. Their manager or HR/Admin approve or reject.
    Visibility: Admin/HR all, Manager self + direct reports, Employee self."""

    serializer_class = LeaveRequestSerializer

    def get_queryset(self):
        qs = LeaveRequest.objects.filter(employee__in=visible_employees(self.request.user)).select_related(
            "employee", "leave_type"
        )
        p = self.request.query_params
        if (value := _int_param(p, "employee")) is not None:
            qs = qs.filter(employee_id=value)
        if (value := _int_param(p, "leave_type")) is not None:
            qs = qs.filter(leave_type_id=value)
        if p.get("status"):
            if p["status"] not in LeaveStatus.values:
                raise ValidationError({"status": f"Must be one of {', '.join(LeaveStatus.values)}."})
            qs = qs.filter(status=p["status"])
        if (value := _date_param(p, "from")) is not None:
            qs = qs.filter(end_date__gte=value)
        if (value := _date_param(p, "to")) is not None:
            qs = qs.filter(start_date__lte=value)
        return qs

    def create(self, request, *args, **kwargs):
        employee = Employee.objects.filter(user=request.user, status=Status.ACTIVE).first()
        if employee is None:
            raise ValidationError("No active employee record is linked to your login.")
        with transaction.atomic():
            # Lock this employee's row so two requests sent at the same moment cannot both pass the balance check.
            Employee.objects.select_for_update().get(pk=employee.pk)
            serializer = self.get_serializer(data=request.data, context={**self.get_serializer_context(), "employee": employee})
            serializer.is_valid(raise_exception=True)
            serializer.save()
        return Response(serializer.data, status=http.HTTP_201_CREATED)

    # ---- decisions -------------------------------------------------------------------------------------------
    def _lock(self):
        """Fetch the visible request and lock it so it cannot be decided twice at once."""
        visible = self.get_object()
        return LeaveRequest.objects.select_for_update(of=("self",)).select_related("employee__manager", "leave_type").get(pk=visible.pk)

    def _can_decide(self, user, leave):
        if leave.employee.user_id == user.pk:
            return False  # nobody approves their own leave
        if user.role in (Role.ADMIN, Role.HR):
            return True
        manager = leave.employee.manager
        return manager is not None and manager.user_id == user.pk

    def _decide(self, request, new_status, note_required):
        data = DecisionSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        note = data.validated_data["note"].strip()
        if note_required and not note:
            raise ValidationError({"note": "A reason is required when rejecting."})
        with transaction.atomic():
            leave = self._lock()
            if not self._can_decide(request.user, leave):
                raise PermissionDenied("You cannot approve or reject this request.")
            if leave.status != LeaveStatus.PENDING:
                raise ValidationError(f"Only pending requests can be decided (this one is {leave.status}).")
            leave.status, leave.decided_by, leave.decided_at, leave.decision_note = new_status, request.user, timezone.now(), note
            leave.save()
        return Response(self.get_serializer(leave).data)

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        return self._decide(request, LeaveStatus.APPROVED, note_required=False)

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        return self._decide(request, LeaveStatus.REJECTED, note_required=True)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        with transaction.atomic():
            leave = self._lock()
            is_owner = leave.employee.user_id == request.user.pk
            if not (is_owner or request.user.role in (Role.ADMIN, Role.HR)):
                raise PermissionDenied("Only the employee or HR can cancel this request.")
            future_approved = leave.status == LeaveStatus.APPROVED and leave.start_date > timezone.localdate()
            if leave.status != LeaveStatus.PENDING and not future_approved:
                raise ValidationError("Only pending requests, or approved leave that has not started, can be cancelled.")
            leave.status = LeaveStatus.CANCELLED
            leave.save()
        return Response(self.get_serializer(leave).data)

    # ---- balance ---------------------------------------------------------------------------------------------
    @action(detail=False, methods=["get"])
    def balance(self, request):
        """?year=2026 (default this year) and optional ?employee=<id> for someone you are allowed to see."""
        year = _int_param(request.query_params, "year") or timezone.localdate().year
        if not 2000 <= year <= 2100:
            raise ValidationError({"year": "Must be between 2000 and 2100."})
        employee_id = _int_param(request.query_params, "employee")
        people = visible_employees(request.user)
        employee = people.filter(pk=employee_id).first() if employee_id else people.filter(user=request.user).first()
        if employee is None:
            raise ValidationError("No employee found for this balance.")
        return Response(balances(employee, LeaveType.objects.filter(is_active=True), year))
