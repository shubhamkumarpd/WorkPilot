from . import context


class AuditContextMiddleware:
    """Remembers the caller's IP for audit entries and clears the context after the request."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        context.reset()
        # REMOTE_ADDR only: X-Forwarded-For can be faked by the caller. Behind a proxy this is the proxy's address.
        context.set_ip(request.META.get("REMOTE_ADDR") or None)
        try:
            return self.get_response(request)
        finally:
            context.reset()
