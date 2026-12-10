from . import context
from .models import AuditLog

_UNSET = object()


def record(action, *, actor=_UNSET, entity="", object_id="", object_repr="", changes=None):
    """Write one audit entry. If it cannot be written the error is raised, so the action is not silently unlogged."""
    if actor is _UNSET:
        actor = context.get_actor()
    return AuditLog.objects.create(
        actor=actor if actor is not None and actor.pk else None,
        actor_username=actor.get_username() if actor is not None and actor.pk else "",
        action=action,
        entity=entity,
        object_id=str(object_id),
        object_repr=str(object_repr)[:200],
        changes=changes or {},
        ip_address=context.get_ip(),
    )
