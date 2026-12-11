from datetime import timedelta

from django.utils import timezone
from rest_framework import serializers

from organization.serializers import CaseInsensitiveUniqueMixin

from .models import COUNTED, LeaveRequest, LeaveType
from .rules import days_used, working_days

MAX_SPAN_DAYS = 60
MAX_BACKDATE_DAYS = 7


class LeaveTypeSerializer(CaseInsensitiveUniqueMixin, serializers.ModelSerializer):
    unique_field = "name"
    annual_quota = serializers.IntegerField(min_value=0, max_value=366)

    class Meta:
        model = LeaveType
        fields = ["id", "name", "annual_quota", "is_active", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate_name(self, value):
        return self._check_unique(value)


class LeaveRequestSerializer(serializers.ModelSerializer):
    employee_code = serializers.CharField(source="employee.employee_id", read_only=True)
    employee_name = serializers.SerializerMethodField()
    leave_type_name = serializers.CharField(source="leave_type.name", read_only=True)

    class Meta:
        model = LeaveRequest
        fields = [
            "id", "employee", "employee_code", "employee_name", "leave_type", "leave_type_name",
            "start_date", "end_date", "days", "reason", "status",
            "decided_by", "decided_at", "decision_note", "created_at",
        ]
        read_only_fields = [
            "id", "employee", "days", "status", "decided_by", "decided_at", "decision_note", "created_at",
        ]

    def get_employee_name(self, obj):
        return f"{obj.employee.first_name} {obj.employee.last_name}".strip()

    def validate_reason(self, value):
        return value.strip()

    def validate_leave_type(self, value):
        if not value.is_active:
            raise serializers.ValidationError("This leave type is not active.")
        return value

    def validate(self, attrs):
        employee = self.context["employee"]  # set by the view, never taken from the request body
        start, end, leave_type = attrs["start_date"], attrs["end_date"], attrs["leave_type"]
        today = timezone.localdate()
        if end < start:
            raise serializers.ValidationError({"end_date": "End date cannot be before start date."})
        if start < today - timedelta(days=MAX_BACKDATE_DAYS):
            raise serializers.ValidationError({"start_date": f"Cannot start more than {MAX_BACKDATE_DAYS} days in the past."})
        if start.year != end.year:
            raise serializers.ValidationError({"end_date": "A request must stay within one calendar year. Split it into two."})
        if (end - start).days + 1 > MAX_SPAN_DAYS:
            raise serializers.ValidationError({"end_date": f"A request can cover at most {MAX_SPAN_DAYS} days."})
        days = working_days(start, end)
        if days == 0:
            raise serializers.ValidationError("The selected dates have no working days (Saturday and Sunday are not counted).")
        clash = LeaveRequest.objects.filter(
            employee=employee, status__in=COUNTED, start_date__lte=end, end_date__gte=start
        ).exists()
        if clash:
            raise serializers.ValidationError("You already have a pending or approved leave on these dates.")
        remaining = leave_type.annual_quota - days_used(employee, leave_type, start.year)
        if days > remaining:
            raise serializers.ValidationError(f"Not enough {leave_type.name} balance: {max(remaining, 0)} day(s) left for {start.year}, requested {days}.")
        attrs["days"] = days
        return attrs

    def create(self, validated_data):
        return LeaveRequest.objects.create(employee=self.context["employee"], **validated_data)


class DecisionSerializer(serializers.Serializer):
    note = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")
