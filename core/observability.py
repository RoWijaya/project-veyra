import json
import logging
import re
import time
import uuid
from datetime import UTC, datetime
from secrets import compare_digest

from django.conf import settings
from django.db import connection
from django.http import JsonResponse
from django.views.decorators.http import require_GET, require_safe
from redis import Redis

from .database_diagnostics import DATABASE_ERROR_CATEGORIES, classify_database_error

logger = logging.getLogger("veyra.operations")


class SafeJSONFormatter(logging.Formatter):
    """Only emit operational fields; never interpolate arbitrary messages or exceptions."""

    def format(self, record):
        payload = {
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "event": getattr(record, "event", "application.log"),
        }
        for name in (
            "request_id",
            "method",
            "route",
            "status_code",
            "duration_ms",
            "event_id",
            "attempts",
            "account_cache_operation",
        ):
            if hasattr(record, name):
                payload[name] = getattr(record, name)
        qstash_status = getattr(record, "qstash_http_status", None)
        if type(qstash_status) is int and 100 <= qstash_status <= 599:
            payload["qstash_http_status"] = qstash_status
        qstash_category = getattr(record, "qstash_error_category", None)
        if qstash_category in {
            "authentication_rejected", "bad_request", "rate_limited", "other",
        }:
            payload["qstash_error_category"] = qstash_category
        database_category = getattr(record, "database_error_category", None)
        if isinstance(database_category, str) and database_category in DATABASE_ERROR_CATEGORIES:
            payload["database_error_category"] = database_category
        if record.exc_info and record.exc_info[0]:
            payload["exception_type"] = record.exc_info[0].__name__
            if record.name == "django.request" and settings.REGISTRATION_DB_DIAGNOSTICS:
                self.add_registration_diagnostics(payload, record)
        return json.dumps(payload)

    @staticmethod
    def add_registration_diagnostics(payload, record):
        request = getattr(record, "request", None)
        failure = getattr(request, "registration_db_failure", None)
        # Match the exception itself so a later request failure cannot inherit this operation.
        if failure is None or failure[0] is not record.exc_info[1]:
            return
        error, operation = failure
        payload["registration_operation"] = operation
        if request_id := getattr(request, "request_id", None):
            payload["request_id"] = request_id
        payload["database_error_category"] = classify_database_error(error)
        if cause := error.__cause__:
            payload["underlying_exception_type"] = type(cause).__name__
            sqlstate = getattr(cause, "sqlstate", None)
            if isinstance(sqlstate, str) and re.fullmatch(r"[A-Z0-9]{5}", sqlstate):
                payload["postgres_sqlstate"] = sqlstate


class RequestContextMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        supplied = request.headers.get("X-Request-ID", "")
        request.request_id = (
            supplied if re.fullmatch(r"[0-9a-f]{32}", supplied) else uuid.uuid4().hex
        )
        started = time.monotonic()
        response = self.get_response(request)
        response["X-Request-ID"] = request.request_id
        match = getattr(request, "resolver_match", None)
        log = logger.error if response.status_code >= 500 else logger.info
        log(
            "HTTP request completed",
            extra={
                "event": "request.completed",
                "request_id": request.request_id,
                "method": request.method,
                "route": match.route if match else "unresolved",
                "status_code": response.status_code,
                "duration_ms": round((time.monotonic() - started) * 1000, 2),
            },
        )
        return response


@require_safe
def readiness(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        with Redis.from_url(
            settings.REDIS_URL, socket_connect_timeout=2, socket_timeout=2
        ) as client:
            client.ping()
    except Exception:
        logger.error(
            "Readiness dependency failure", extra={"event": "readiness.failed"}, exc_info=True
        )
        response = JsonResponse({"status": "unavailable"}, status=503)
    else:
        response = JsonResponse({"status": "ready"})
    response["Cache-Control"] = "no-store"
    return response


@require_GET
def preview_database_readiness(request):
    expected = settings.VERCEL_AUTOMATION_BYPASS_SECRET
    supplied = request.headers.get("x-vercel-protection-bypass", "")
    if (
        not settings.QSTASH_MAIL_PREVIEW_ENABLED
        or not settings.REGISTRATION_DB_DIAGNOSTICS
        or not expected
        or not supplied
        or not compare_digest(supplied, expected)
    ):
        response = JsonResponse({"status": "unavailable"}, status=404)
        response["Cache-Control"] = "no-store"
        return response

    category = None
    try:
        if connection.vendor != "postgresql":
            category = "other"
        else:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                if cursor.fetchone() != (1,):
                    category = "other"
    except Exception as error:
        category = classify_database_error(error)
    finally:
        try:
            connection.close()
        except Exception as error:
            category = category or classify_database_error(error)

    if category:
        logger.error(
            "Preview database readiness failed",
            extra={
                "event": "preview.database_readiness_failed",
                "request_id": getattr(request, "request_id", None),
                "database_error_category": category,
            },
        )
        response = JsonResponse(
            {"status": "unavailable", "database_error_category": category}, status=503
        )
    else:
        response = JsonResponse({"status": "ready"})
    response["Cache-Control"] = "no-store"
    return response
