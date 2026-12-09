import re
from datetime import date

from rest_framework import serializers

from accounts.models import Role

from .models import Employee, Status

PHONE_RE = re.compile(r"^\+?[0-9][0-9 \-]{6,18}$")
MIN_AGE_YEARS = 16
PRIVATE_FIELDS = ("date_of_birth", "phone")


def years_before(d: date, years: int) -> date:
    try:
        return d.replace(year=d.year - years)
    except ValueError:  # 29 Feb
        return d.replace(year=d.year - years, day=28)


class EmployeeSerializer(serializers.ModelSerializer):
    department_name = serializers.CharField(source="department.name", read_only=True, default=None)
    designation_title = serializers.CharField(source="designation.title", read_only=True, default=None)
    manager_name = serializers.SerializerMethodField()

    class Meta:
        model = Employee
        fields = [
            "id", "employee_id", "user", "first_name", "last_name", "work_email", "phone",
            "date_of_birth", "date_of_joining", "department", "department_name",
            "designation", "designation_title", "manager", "manager_name", "status",
            "created_at", "updated_at",
        ]
        read_only_fields = ["id", "employee_id", "created_at", "updated_at"]

    def get_manager_name(self, obj):
        return f"{obj.manager.first_name} {obj.manager.last_name}".strip() if obj.manager else None

    def to_representation(self, obj):
        data = super().to_representation(obj)
        # Date of birth and phone are private: only Admin/HR and the person themself see them.
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user and user.role not in (Role.ADMIN, Role.HR) and obj.user_id != user.pk:
            for field in PRIVATE_FIELDS:
                data.pop(field, None)
        return data

    def validate_first_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("This field may not be blank.")
        return value

    def validate_last_name(self, value):
        return value.strip()

    def validate_work_email(self, value):
        value = value.strip()
        qs = Employee.objects.filter(work_email__iexact=value)
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("Already exists.")
        return value

    def validate_phone(self, value):
        value = value.strip()
        if value and not PHONE_RE.match(value):
            raise serializers.ValidationError("Enter a valid phone number.")
        return value

    def validate_department(self, value):
        if value is not None and not value.is_active:
            raise serializers.ValidationError("Department is inactive.")
        return value

    def validate_designation(self, value):
        if value is not None and not value.is_active:
            raise serializers.ValidationError("Designation is inactive.")
        return value

    def validate(self, attrs):
        dob = attrs.get("date_of_birth", getattr(self.instance, "date_of_birth", None))
        joined = attrs.get("date_of_joining", getattr(self.instance, "date_of_joining", None))
        if dob:
            if dob >= date.today():
                raise serializers.ValidationError({"date_of_birth": "Must be in the past."})
            if joined and dob > years_before(joined, MIN_AGE_YEARS):
                raise serializers.ValidationError(
                    {"date_of_joining": f"Employee must be at least {MIN_AGE_YEARS} years old on joining."}
                )
        if "manager" in attrs and attrs["manager"] is not None:
            self._check_manager(attrs["manager"])
        if self.instance is not None and attrs.get("status") == Status.INACTIVE:
            request = self.context.get("request")
            if request and self.instance.user_id == request.user.pk:
                raise serializers.ValidationError({"status": "You cannot deactivate your own record."})
        return attrs

    def _check_manager(self, manager):
        if manager.status != Status.ACTIVE:
            raise serializers.ValidationError({"manager": "Manager is not active."})
        if self.instance is None:
            return
        # walk up the chain: the employee must not be their own (indirect) manager
        seen, current = set(), manager
        while current is not None and current.pk not in seen:
            if current.pk == self.instance.pk:
                raise serializers.ValidationError({"manager": "An employee cannot report to themself."})
            seen.add(current.pk)
            current = current.manager
