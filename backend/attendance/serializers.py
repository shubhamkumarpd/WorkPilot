from django.utils import timezone
from rest_framework import serializers

from .models import AttendanceRecord


class AttendanceSerializer(serializers.ModelSerializer):
    employee_code = serializers.CharField(source="employee.employee_id", read_only=True)
    employee_name = serializers.SerializerMethodField()
    worked_minutes = serializers.IntegerField(read_only=True)
    incomplete = serializers.SerializerMethodField()

    class Meta:
        model = AttendanceRecord
        fields = ["id", "employee", "employee_code", "employee_name", "date", "check_in", "check_out", "worked_minutes", "incomplete", "note"]
        read_only_fields = fields

    def get_employee_name(self, obj):
        return f"{obj.employee.first_name} {obj.employee.last_name}".strip()

    def get_incomplete(self, obj):
        """Forgot to check out: the day is over and there is no check-out."""
        return obj.check_out is None and obj.date < timezone.localdate()


class CorrectionSerializer(serializers.Serializer):
    """HR/Admin fix for a wrong or missing time. A reason is mandatory."""

    check_in = serializers.DateTimeField(required=False)
    check_out = serializers.DateTimeField(required=False)
    note = serializers.CharField(max_length=200)

    def validate_note(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("A reason is required for a correction.")
        return value

    def validate(self, attrs):
        if "check_in" not in attrs and "check_out" not in attrs:
            raise serializers.ValidationError("Provide check_in and/or check_out.")
        record = self.context["record"]
        check_in = attrs.get("check_in", record.check_in)
        check_out = attrs.get("check_out", record.check_out)
        now = timezone.now()
        if check_in > now or (check_out is not None and check_out > now):
            raise serializers.ValidationError("Times cannot be in the future.")
        if timezone.localtime(check_in).date() != record.date:
            raise serializers.ValidationError({"check_in": "Check-in must stay on the same day as the record."})
        if check_out is not None and check_out < check_in:
            raise serializers.ValidationError({"check_out": "Check-out cannot be before check-in."})
        return attrs
