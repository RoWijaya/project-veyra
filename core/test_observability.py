import json
import logging
from contextlib import nullcontext
from unittest.mock import patch

from django.db import OperationalError, ProgrammingError
from django.test import SimpleTestCase, TestCase, override_settings
from psycopg import OperationalError as DriverOperationalError
from psycopg.errors import UndefinedTable


class OperationalEndpointTests(TestCase):
    def test_live_readiness_checks_postgresql_and_redis(self):
        response = self.client.get("/readyz/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ready"})
        self.assertEqual(response["Cache-Control"], "no-store")

    def test_redis_failure_is_unready_without_exposing_exception(self):
        with patch("redis.Redis.ping", side_effect=ConnectionError("secret-password")):
            response = self.client.get("/readyz/")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"status": "unavailable"})
        self.assertNotContains(response, "secret-password", status_code=503)
        self.assertEqual(self.client.get("/healthz/").status_code, 200)

    def test_request_ids_are_generated_and_untrusted_input_is_replaced(self):
        response = self.client.get("/healthz/", HTTP_X_REQUEST_ID="bad secret value")
        self.assertRegex(response["X-Request-ID"], r"^[0-9a-f]{32}$")
        valid = "a" * 32
        self.assertEqual(
            self.client.get("/healthz/", HTTP_X_REQUEST_ID=valid)["X-Request-ID"], valid
        )


class SafeLoggingTests(SimpleTestCase):
    def test_formatter_excludes_free_text_and_exception_secrets(self):
        from .observability import SafeJSONFormatter

        record = logging.LogRecord("veyra", logging.ERROR, "", 0, "password=secret", (), None)
        record.event = "request.completed"
        record.request_id = "a" * 32
        record.status_code = 500
        record.authorization = "Bearer secret"
        payload = json.loads(SafeJSONFormatter().format(record))
        self.assertEqual(payload["event"], "request.completed")
        self.assertNotIn("secret", json.dumps(payload))

    @override_settings(DEBUG=False, REGISTRATION_DB_DIAGNOSTICS=True)
    def test_registration_logs_only_safe_driver_metadata(self):
        from .observability import SafeJSONFormatter

        sensitive = "person@example.com postgresql://user:secret@example.com/db SELECT * FROM private"
        cases = (
            (OperationalError, DriverOperationalError, None, "registration.transaction_start"),
            (ProgrammingError, UndefinedTable, "42P01", "registration.user_save"),
        )
        self.client.raise_request_exception = False
        for error_type, driver_type, sqlstate, operation in cases:
            with self.subTest(error=error_type.__name__):
                error = error_type(sensitive)
                error.__cause__ = driver_type(sensitive)
                with (
                    patch("core.views.RegistrationForm") as form,
                    patch("core.views.transaction.atomic", return_value=nullcontext()) as atomic,
                    self.assertLogs("django.request", level="ERROR") as logs,
                ):
                    form.return_value.is_valid.return_value = True
                    form.return_value.save.return_value.email = "person@example.com"
                    if operation == "registration.transaction_start":
                        atomic.side_effect = error
                    else:
                        form.return_value.save.return_value.save.side_effect = error
                    response = self.client.post("/register/", {"first_name": "Example"})

                line = SafeJSONFormatter().format(logs.records[-1])
                payload = json.loads(line)
                self.assertEqual(response.status_code, 500)
                self.assertEqual(payload["exception_type"], error_type.__name__)
                self.assertEqual(payload["underlying_exception_type"], driver_type.__name__)
                self.assertEqual(payload["registration_operation"], operation)
                self.assertEqual(payload["request_id"], response["X-Request-ID"])
                self.assertEqual(payload.get("postgres_sqlstate"), sqlstate)
                for value in ("person@example.com", "postgresql://", "secret", "SELECT", "Traceback"):
                    self.assertNotIn(value, line)
                    self.assertNotContains(response, value, status_code=500)

                with override_settings(REGISTRATION_DB_DIAGNOSTICS=False):
                    disabled = json.loads(SafeJSONFormatter().format(logs.records[-1]))
                self.assertEqual(disabled["exception_type"], error_type.__name__)
                self.assertNotIn("underlying_exception_type", disabled)
                self.assertNotIn("postgres_sqlstate", disabled)
                self.assertNotIn("registration_operation", disabled)
