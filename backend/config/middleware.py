import logging
import time

logger = logging.getLogger("hrms.request")


class RequestLogMiddleware:
    """Logs method, path, status, user id and duration. No bodies, headers or tokens."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        start = time.monotonic()
        response = self.get_response(request)
        user = getattr(request, "user", None)
        user_id = user.pk if user is not None and user.is_authenticated else "-"
        logger.info(
            "%s %s %s user=%s %.0fms",
            request.method,
            request.path,
            response.status_code,
            user_id,
            (time.monotonic() - start) * 1000,
        )
        return response
