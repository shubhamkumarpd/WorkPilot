from django.db.models import Q

from accounts.models import Role

from .models import Employee


def visible_employees(user):
    """Admin/HR see everyone. Manager: self and direct reports. Employee: only self."""
    qs = Employee.objects.all()
    if user.role == Role.MANAGER:
        return qs.filter(Q(user=user) | Q(manager__user=user))
    if user.role == Role.EMPLOYEE:
        return qs.filter(user=user)
    return qs
