import json
import logging
import socket
import ssl
from contextlib import nullcontext
from unittest.mock import patch

from django.db import OperationalError, ProgrammingError
from django.test import SimpleTestCase, TestCase, override_settings
from psycopg import OperationalError as DriverOperationalError
from psycopg.errors import InvalidPassword, TooManyConnections, UndefinedTable

from .database_diagnostics import classify_database_error
from .observability import SafeJSONFormatter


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


class DatabaseErrorClassificationTests(SimpleTestCase):
    def test_classifies_driver_and_transport_errors_without_messages(self):
        cases = (
            (InvalidPassword("secret password"), "authentication"),
            (TooManyConnections("private server detail"), "connection_exhausted"),
            (socket.gaierror(-2, "private host"), "dns"),
            (TimeoutError("private endpoint"), "timeout"),
            (ConnectionRefusedError("private address"), "connection_refused"),
            (ssl.SSLCertVerificationError("private certificate"), "tls_verification"),
            (OperationalError("postgres://user:secret@db/private"), "other"),
        )
        for error, expected in cases:
            with self.subTest(category=expected):
                self.assertEqual(classify_database_error(error), expected)

    def test_classifies_wrapped_driver_error_from_the_exception_chain(self):
        wrapper = OperationalError("do not log this message")
        wrapper.__cause__ = InvalidPassword("do not log this password")
        self.assertEqual(classify_database_error(wrapper), "authentication")

    def test_classifies_libpq_messages_without_returning_them(self):
        cases = (
            ("could not translate host name 'private-host'", "dns"),
            ("connection timed out to private-host", "timeout"),
            ("connection refused at private-address", "connection_refused"),
            ("SSL error: certificate verify failed for private-host", "tls_verification"),
            ("password authentication failed for user private-user", "authentication"),
            ("remaining connection slots are reserved for private role", "connection_exhausted"),
        )
        for message, expected in cases:
            with self.subTest(category=expected):
                self.assertEqual(classify_database_error(OperationalError(message)), expected)


class PreviewDatabaseReadinessTests(TestCase):
    path = "/internal/preview/database-ready/"
    header = {"HTTP_X_VERCEL_PROTECTION_BYPASS": "preview-diagnostic-test-token"}

    def get_diagnostic(self, headers=None, database_vendor="postgresql", **settings_overrides):
        options = {
            "QSTASH_MAIL_PREVIEW_ENABLED": True,
            "REGISTRATION_DB_DIAGNOSTICS": True,
            "VERCEL_AUTOMATION_BYPASS_SECRET": "preview-diagnostic-test-token",
        }
        options.update(settings_overrides)
        with (
            override_settings(**options),
            patch("core.observability.connection.vendor", database_vendor),
        ):
            return self.client.get(self.path, **(self.header if headers is None else headers))

    def test_requires_preview_gate_and_matching_vercel_bypass_header(self):
        with patch("core.observability.connection.cursor") as cursor:
            for headers in ({}, {"HTTP_X_VERCEL_PROTECTION_BYPASS": "wrong-token"}):
                with self.subTest(headers=bool(headers)):
                    response = self.get_diagnostic(headers=headers)
                    self.assertEqual(response.status_code, 404)
                    self.assertEqual(response.json(), {"status": "unavailable"})
            cursor.assert_not_called()

    def test_is_unavailable_outside_update_preview(self):
        with patch("core.observability.connection.cursor") as cursor:
            response = self.get_diagnostic(QSTASH_MAIL_PREVIEW_ENABLED=False)
        self.assertEqual(response.status_code, 404)
        cursor.assert_not_called()

    def test_is_unavailable_when_preview_diagnostics_are_disabled(self):
        with patch("core.observability.connection.cursor") as cursor:
            response = self.get_diagnostic(REGISTRATION_DB_DIAGNOSTICS=False)
        self.assertEqual(response.status_code, 404)
        cursor.assert_not_called()

    def test_executes_only_select_one_and_closes_the_connection(self):
        cursor_patch = patch("core.observability.connection.cursor")
        close_patch = patch("core.observability.connection.close")
        cursor = cursor_patch.start()
        close = close_patch.start()
        self.addCleanup(cursor_patch.stop)
        self.addCleanup(close_patch.stop)
        cursor_context = cursor.return_value.__enter__.return_value
        cursor_context.fetchone.return_value = (1,)

        response = self.get_diagnostic()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ready"})
        self.assertEqual(response["Cache-Control"], "no-store")
        cursor_context.execute.assert_called_once_with("SELECT 1")
        cursor_context.fetchone.assert_called_once_with()
        close.assert_called_once_with()

    def test_does_not_report_non_postgresql_backend_as_ready(self):
        with (
            patch("core.observability.connection.cursor") as cursor,
            patch("core.observability.connection.close") as close,
        ):
            response = self.get_diagnostic(database_vendor="sqlite")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            response.json(), {"status": "unavailable", "database_error_category": "other"}
        )
        cursor.assert_not_called()
        close.assert_called_once_with()

    def test_returns_only_safe_category_on_database_error(self):
        error = OperationalError("postgresql://private-user:secret@db/private-db")
        error.__cause__ = socket.gaierror(-2, "private-hostname")
        cursor_patch = patch("core.observability.connection.cursor")
        close_patch = patch("core.observability.connection.close")
        cursor = cursor_patch.start()
        close = close_patch.start()
        self.addCleanup(cursor_patch.stop)
        self.addCleanup(close_patch.stop)
        cursor.return_value.__enter__.return_value.execute.side_effect = error

        with self.assertLogs("veyra.operations", level="ERROR") as logs:
            response = self.get_diagnostic()

        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            response.json(), {"status": "unavailable", "database_error_category": "dns"}
        )
        self.assertEqual(response["Cache-Control"], "no-store")
        close.assert_called_once_with()
        line = SafeJSONFormatter().format(logs.records[0])
        self.assertEqual(json.loads(line)["database_error_category"], "dns")
        for value in ("private-user", "secret", "private-hostname", "private-db", "postgresql://"):
            self.assertNotIn(value, response.content.decode())
            self.assertNotIn(value, line)


class SafeLoggingTests(SimpleTestCase):
    def test_formatter_excludes_free_text_and_exception_secrets(self):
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
                self.assertEqual(payload.get("database_error_category"), "other")
                for value in ("person@example.com", "postgresql://", "secret", "SELECT", "Traceback"):
                    self.assertNotIn(value, line)
                    self.assertNotContains(response, value, status_code=500)

                with override_settings(REGISTRATION_DB_DIAGNOSTICS=False):
                    disabled = json.loads(SafeJSONFormatter().format(logs.records[-1]))
                self.assertEqual(disabled["exception_type"], error_type.__name__)
                self.assertNotIn("underlying_exception_type", disabled)
                self.assertNotIn("postgres_sqlstate", disabled)
                self.assertNotIn("registration_operation", disabled)
