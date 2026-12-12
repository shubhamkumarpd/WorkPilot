from datetime import date, datetime
from decimal import Decimal

from django.db.models.signals import post_delete, post_save, pre_delete, pre_save
from django.dispatch import receiver

from accounts.models import User
from attendance.models import AttendanceRecord
from employees.models import Employee
from leave.models import LeaveRequest, LeaveType
from organization.models import Department, Designation

from .models import Action
from .services import record

MASK = "***"

# Only these fields are written to the log. Masked fields record THAT they changed, never the value.
TRACKED = {
    Department: {"fields": ["name", "description", "is_active"], "mask": []},
    Designation: {"fields": ["title", "level", "is_active"], "mask": []},
    Employee: {
        "fields": [
            "employee_id", "user_id", "first_name", "last_name", "work_email", "phone", "date_of_birth",
            "date_of_joining", "department_id", "designation_id", "manager_id", "status",
        ],
        "mask": ["phone", "date_of_birth"],
    },
    AttendanceRecord: {"fields": ["employee_id", "date", "check_in", "check_out", "note"], "mask": []},
    LeaveType: {"fields": ["name", "annual_quota", "is_active"], "mask": []},
    # reason and decision note can contain health details, so only the fact that they changed is logged
    LeaveRequest: {
        "fields": ["employee_id", "leave_type_id", "start_date", "end_date", "days", "status", "decided_by_id", "reason", "decision_note"],
        "mask": ["reason", "decision_note"],
    },
    User: {
        "fields": ["username", "email", "first_name", "last_name", "role", "is_active", "is_staff", "is_superuser", "password"],
        "mask": ["password"],
    },
}


def _plain(value):
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, (date, datetime, Decimal)):
        return str(value)
    return str(value)


def _snapshot(obj, config):
    return {f: _plain(getattr(obj, f)) for f in config["fields"]}


def _entity(model):
    return model._meta.label_lower


def _repr(instance):
    return str(instance) if not isinstance(instance, User) else instance.get_username()


def _masked(values, config):
    return {k: (MASK if k in config["mask"] and v not in (None, "") else v) for k, v in values.items()}


def _on_pre_save(sender, instance, raw=False, **kwargs):
    if raw or sender not in TRACKED or instance.pk is None or instance._state.adding:
        instance._audit_old = None
        return
    config = TRACKED[sender]
    row = sender.objects.filter(pk=instance.pk).first()
    instance._audit_old = _snapshot(row, config) if row else None


def _on_post_save(sender, instance, created, raw=False, **kwargs):
    if raw or sender not in TRACKED:
        return
    config = TRACKED[sender]
    new = _snapshot(instance, config)
    # Employee gets its ID in a second save; log the creation once the ID exists.
    if sender is Employee and new["employee_id"] is None:
        instance._audit_pending_create = True
        return
    if created or getattr(instance, "_audit_pending_create", False):
        instance._audit_pending_create = False
        changes = {k: [None, v] for k, v in _masked(new, config).items() if v not in (None, "")}
        action = Action.CREATE
    else:
        old = getattr(instance, "_audit_old", None) or {}
        diff = {k: [old.get(k), v] for k, v in new.items() if old.get(k) != v}
        if not diff:
            return  # nothing really changed
        masked_old, masked_new = _masked({k: v[0] for k, v in diff.items()}, config), _masked({k: v[1] for k, v in diff.items()}, config)
        changes = {k: [masked_old[k], masked_new[k]] for k in diff}
        action = Action.UPDATE
    record(action, entity=_entity(sender), object_id=instance.pk, object_repr=_repr(instance), changes=changes)


def _on_pre_delete(sender, instance, **kwargs):
    if sender in TRACKED:
        instance._audit_old = _snapshot(instance, TRACKED[sender])


def _on_post_delete(sender, instance, **kwargs):
    if sender not in TRACKED:
        return
    config = TRACKED[sender]
    old = _masked(getattr(instance, "_audit_old", None) or {}, config)
    record(
        Action.DELETE, entity=_entity(sender), object_id=instance.pk, object_repr=_repr(instance),
        changes={k: [v, None] for k, v in old.items() if v not in (None, "")},
    )


for _model in TRACKED:
    uid = f"audit_{_model._meta.label_lower}"
    pre_save.connect(_on_pre_save, sender=_model, dispatch_uid=f"{uid}_pre_save", weak=False)
    post_save.connect(_on_post_save, sender=_model, dispatch_uid=f"{uid}_post_save", weak=False)
    pre_delete.connect(_on_pre_delete, sender=_model, dispatch_uid=f"{uid}_pre_delete", weak=False)
    post_delete.connect(_on_post_delete, sender=_model, dispatch_uid=f"{uid}_post_delete", weak=False)
