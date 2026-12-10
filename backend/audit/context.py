"""Who is making the current request. Set by the auth class and middleware, reset after each request."""
from contextvars import ContextVar

_actor = ContextVar("audit_actor", default=None)
_ip = ContextVar("audit_ip", default=None)


def set_actor(user):
    _actor.set(user)


def get_actor():
    return _actor.get()


def set_ip(ip):
    return _ip.set(ip)


def get_ip():
    return _ip.get()


def reset():
    _actor.set(None)
    _ip.set(None)
