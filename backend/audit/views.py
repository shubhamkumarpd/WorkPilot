from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime
from rest_framework import viewsets
from rest_framework.exceptions import ValidationError

from accounts.permissions import IsAdmin

from .models import Action, AuditLog
from .serializers import AuditLogSerializer


def _parse_time(name, value):
    """Returns (value, is_day). A plain date filters by calendar day; a date and time must include a timezone or is read as server time."""
    day = parse_date(value)
    if day is not None:
        return day, True
    parsed = parse_datetime(value)
    if parsed is None:
        raise ValidationError({name: "Use a date like 2026-12-31 or a full date and time."})
    if timezone.is_naive(parsed):
        parsed = timezone.make_aware(parsed)
    return parsed, False


class AuditLogViewSet(viewsets.ReadOnlyModelViewSet):
    """Admin only. Read only: filter with ?actor=<id>&action=&entity=&object_id=&from=&to=&search="""

    serializer_class = AuditLogSerializer
    permission_classes = [IsAdmin]

    def get_queryset(self):
        qs = AuditLog.objects.all()
        p = self.request.query_params
        if p.get("actor"):
            if not p["actor"].isdigit():
                raise ValidationError({"actor": "Must be a number."})
            qs = qs.filter(actor_id=int(p["actor"]))
        if p.get("action"):
            if p["action"] not in Action.values:
                raise ValidationError({"action": f"Must be one of {', '.join(Action.values)}."})
            qs = qs.filter(action=p["action"])
        if p.get("entity"):
            qs = qs.filter(entity=p["entity"])
        if p.get("object_id"):
            qs = qs.filter(object_id=p["object_id"])
        if p.get("search"):
            qs = qs.filter(object_repr__icontains=p["search"])
        if p.get("from"):
            value, is_day = _parse_time("from", p["from"])
            qs = qs.filter(**({"timestamp__date__gte": value} if is_day else {"timestamp__gte": value}))
        if p.get("to"):
            value, is_day = _parse_time("to", p["to"])
            qs = qs.filter(**({"timestamp__date__lte": value} if is_day else {"timestamp__lte": value}))
        return qs
