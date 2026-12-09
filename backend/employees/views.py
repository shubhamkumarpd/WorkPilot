from django.db.models import Q
from rest_framework import filters, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response

from accounts.models import Role
from accounts.permissions import IsAdminOrHRWriteOrReadOnly

from .models import Employee, Status
from .serializers import EmployeeSerializer


class EmployeeViewSet(viewsets.ModelViewSet):
    """Admin/HR: see and manage everyone.
    Manager: sees themself and direct reports. Employee: sees only themself.
    DELETE deactivates the employee (and their login) instead of removing the record."""

    serializer_class = EmployeeSerializer
    permission_classes = [IsAdminOrHRWriteOrReadOnly]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ["first_name", "last_name", "employee_id", "work_email"]
    ordering_fields = ["employee_id", "first_name", "date_of_joining"]

    def get_queryset(self):
        user = self.request.user
        qs = Employee.objects.select_related("department", "designation", "manager")
        if user.role == Role.MANAGER:
            qs = qs.filter(Q(user=user) | Q(manager__user=user))
        elif user.role == Role.EMPLOYEE:
            qs = qs.filter(user=user)
        params = self.request.query_params
        for name in ("department", "designation"):
            value = params.get(name)
            if value:
                if not value.isdigit():
                    raise ValidationError({name: "Must be a number."})
                qs = qs.filter(**{f"{name}_id": int(value)})
        status = params.get("status")
        if status:
            if status not in Status.values:
                raise ValidationError({"status": f"Must be one of {', '.join(Status.values)}."})
            qs = qs.filter(status=status)
        return qs

    def perform_destroy(self, instance):
        if instance.user_id == self.request.user.pk:
            raise ValidationError("You cannot deactivate your own record.")
        instance.status = Status.INACTIVE
        instance.save()

    @action(detail=False, methods=["get"])
    def me(self, request):
        employee = self.get_queryset().filter(user=request.user).first()
        if employee is None:
            raise NotFound("No employee record is linked to your login.")
        return Response(self.get_serializer(employee).data)
