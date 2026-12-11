from datetime import timedelta

from django.db.models import Sum

from .models import COUNTED, LeaveRequest, LeaveStatus


def working_days(start, end):
    """Monday to Friday between start and end, both included. No public-holiday calendar yet."""
    days, current = 0, start
    while current <= end:
        if current.weekday() < 5:
            days += 1
        current += timedelta(days=1)
    return days


def days_used(employee, leave_type, year, statuses=COUNTED):
    return (
        LeaveRequest.objects.filter(employee=employee, leave_type=leave_type, start_date__year=year, status__in=statuses)
        .aggregate(total=Sum("days"))["total"]
        or 0
    )


def balances(employee, leave_types, year):
    """One query for all types: quota, approved, pending and remaining days."""
    rows = (
        LeaveRequest.objects.filter(employee=employee, start_date__year=year, status__in=COUNTED)
        .values("leave_type_id", "status")
        .annotate(total=Sum("days"))
    )
    used = {(r["leave_type_id"], r["status"]): r["total"] for r in rows}
    result = []
    for lt in leave_types:
        approved = used.get((lt.pk, LeaveStatus.APPROVED), 0)
        pending = used.get((lt.pk, LeaveStatus.PENDING), 0)
        result.append(
            {"leave_type": lt.pk, "leave_type_name": lt.name, "year": year, "quota": lt.annual_quota,
             "approved": approved, "pending": pending, "remaining": lt.annual_quota - approved - pending}
        )
    return result
