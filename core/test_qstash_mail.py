import base64
import hashlib
import json
import time
from datetime import timedelta
from unittest.mock import Mock, patch
from uuid import uuid4

import jwt
import requests
from django.db import OperationalError, transaction
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import PasswordRecoveryDelivery, User
from .observability import SafeJSONFormatter
from .password_recovery import redirect_cipher
from .qstash_mail import MAIL_BATCH_BODY, publish_account_mail_wakeup

CURRENT_KEY = "synthetic-current-qstash-signing-key"
NEXT_KEY = "synthetic-next-qstash-signing-key"
ENDPOINT = "https://preview.example/internal/qstash/account-mail/"
WAKEUP = b'{"task":"account_mail"}'


@override_settings(
    QSTASH_MAIL_ENABLED=True,
    QSTASH_MAIL_PREVIEW_ENABLED=True,
    VERCEL_AUTOMATION_BYPASS_SECRET="synthetic-vercel-bypass-secret",
    QSTASH_TOKEN="synthetic-qstash-token",
    QSTASH_CURRENT_SIGNING_KEY=CURRENT_KEY,
    QSTASH_NEXT_SIGNING_KEY=NEXT_KEY,
    QSTASH_ENDPOINT_URL=ENDPOINT,
)
class QStashAccountMailTests(TestCase):
    def signed_request(self, body=WAKEUP, *, key=CURRENT_KEY, url=ENDPOINT):
        now = int(time.time())
        body_hash = base64.urlsafe_b64encode(hashlib.sha256(body).digest()).decode().rstrip("=")
        signature = jwt.encode({
            "iss": "Upstash", "sub": url, "exp": now + 300, "nbf": now - 5,
            "iat": now, "body": body_hash,
        }, key, algorithm="HS256")
        return self.client.post(
            reverse("qstash_account_mail"), data=body, content_type="application/json",
            HTTP_UPSTASH_SIGNATURE=signature,
        )

    def add_recovery(self, email):
        User.objects.create_user(email, "Synthetic-password-438!safe")
        now = timezone.now()
        return PasswordRecoveryDelivery.objects.create(
            recipient_ciphertext=redirect_cipher().encrypt(email.encode()).decode(),
            origin="https://preview.example", requested_at=now, next_attempt_at=now,
        )

    def test_invalid_or_missing_signature_never_runs_queue(self):
        with patch("core.qstash_views.deliver_account_mail_batch") as deliver:
            missing = self.client.post(reverse("qstash_account_mail"), data=WAKEUP, content_type="application/json")
            invalid = self.signed_request(key="synthetic-wrong-qstash-signing-key-long-enough")
        self.assertEqual(missing.status_code, 401)
        self.assertEqual(invalid.status_code, 401)
        deliver.assert_not_called()

    def test_next_signing_key_is_accepted_and_wrong_payload_is_rejected(self):
        with patch("core.qstash_views.deliver_account_mail_batch", return_value=0) as deliver:
            valid = self.signed_request(key=NEXT_KEY)
            wrong_payload = self.signed_request(body=b'{"task":"other"}')
        self.assertEqual(valid.status_code, 200)
        self.assertEqual(wrong_payload.status_code, 400)
        self.assertEqual(deliver.call_count, 1)

    def test_signature_must_match_exact_endpoint_url(self):
        with patch("core.qstash_views.deliver_account_mail_batch") as deliver:
            response = self.signed_request(url="https://attacker.example/internal/qstash/account-mail/")
        self.assertEqual(response.status_code, 401)
        deliver.assert_not_called()

    def test_disabled_endpoint_is_not_available(self):
        with override_settings(QSTASH_MAIL_ENABLED=False):
            response = self.client.get(reverse("qstash_account_mail"))
        self.assertEqual(response.status_code, 404)

    def test_transient_batch_error_returns_retryable_503_without_error_text(self):
        with (
            patch("core.qstash_views.deliver_account_mail_batch", side_effect=[OperationalError("private database detail"), 0]) as deliver,
            self.assertLogs("veyra.operations", level="ERROR") as logs,
        ):
            failed = self.signed_request()
            succeeded = self.signed_request()
        self.assertEqual(failed.status_code, 503)
        self.assertEqual(succeeded.status_code, 200)
        self.assertEqual(deliver.call_count, 2)
        safe_line = SafeJSONFormatter().format(logs.records[0])
        self.assertIn('"exception_type": "OperationalError"', safe_line)
        self.assertNotIn("private database detail", safe_line)

    def test_duplicate_request_processes_recovery_once(self):
        delivery = self.add_recovery("recovery@example.invalid")
        with patch("core.password_recovery.send_account_email", return_value=1) as send:
            first = self.signed_request()
            second = self.signed_request()
        self.assertEqual(json.loads(first.content)["processed"], 1)
        self.assertEqual(json.loads(second.content)["processed"], 0)
        send.assert_called_once()
        delivery.refresh_from_db()
        self.assertIsNotNone(delivery.finished_at)
        self.assertFalse(delivery.failed)

    def test_batch_is_bounded(self):
        deliveries = [self.add_recovery(f"recovery-{index}@example.invalid") for index in range(3)]
        with (
            patch("core.qstash_views.MAIL_BATCH_LIMIT", 2),
            patch("core.password_recovery.send_account_email", return_value=1),
        ):
            response = self.signed_request()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(json.loads(response.content)["processed"], 2)
        self.assertEqual(sum(PasswordRecoveryDelivery.objects.values_list("attempts", flat=True)), 2)
        self.assertEqual(len(deliveries), 3)

    def test_duplicate_request_does_not_reclaim_active_lease(self):
        delivery = self.add_recovery("leased@example.invalid")
        delivery.claim_token = uuid4()
        delivery.next_attempt_at = timezone.now() + timedelta(minutes=2)
        delivery.save(update_fields=["claim_token", "next_attempt_at"])
        with patch("core.password_recovery.send_account_email") as send:
            response = self.signed_request()
        self.assertEqual(json.loads(response.content)["processed"], 0)
        send.assert_not_called()

    def test_password_recovery_publishes_only_after_transaction_commit(self):
        user = User.objects.create_user("recover@example.invalid", "Synthetic-password-438!safe")
        with (
            patch("core.password_recovery.publish_account_mail_wakeup") as publish,
            self.captureOnCommitCallbacks(execute=True),
        ):
            response = self.client.post("/password-reset/", {"email": user.email})
        self.assertEqual(response.status_code, 302)
        delivery = PasswordRecoveryDelivery.objects.get()
        publish.assert_called_once_with(str(delivery.pk))

    @patch("core.qstash_mail.requests.post")
    def test_publisher_uses_dedupe_retries_timeout_and_fixed_body(self, post):
        post.return_value.raise_for_status.return_value = None
        delivery_id = str(uuid4())
        publish_account_mail_wakeup(delivery_id)
        args, kwargs = post.call_args
        self.assertEqual(args[0], f"https://qstash.upstash.io/v2/publish/{ENDPOINT}")
        self.assertEqual(kwargs["data"], MAIL_BATCH_BODY)
        self.assertEqual(kwargs["timeout"], (2, 5))
        self.assertEqual(kwargs["headers"]["Upstash-Retries"], "3")
        self.assertEqual(kwargs["headers"]["Upstash-Timeout"], "45s")
        self.assertEqual(kwargs["headers"]["Upstash-Deduplication-Id"], f"veyra-account-mail-{delivery_id}")
        self.assertEqual(kwargs["headers"]["Upstash-Forward-x-vercel-protection-bypass"], "synthetic-vercel-bypass-secret")

    @patch("core.qstash_mail.requests.post")
    def test_missing_preview_bypass_skips_publish_safely(self, post):
        with override_settings(VERCEL_AUTOMATION_BYPASS_SECRET=""), self.assertLogs("veyra.operations", level="ERROR") as logs:
            publish_account_mail_wakeup(str(uuid4()))
        post.assert_not_called()
        safe_line = SafeJSONFormatter().format(logs.records[0])
        self.assertIn("account_mail.qstash_bypass_missing", safe_line)
        self.assertNotIn("synthetic-vercel-bypass-secret", safe_line)

    @patch("core.qstash_mail.requests.post")
    def test_preview_bypass_secret_never_appears_in_failure_logs(self, post):
        post.side_effect = requests.Timeout("synthetic-vercel-bypass-secret")
        with self.assertLogs("veyra.operations", level="WARNING") as logs:
            publish_account_mail_wakeup(str(uuid4()))
        self.assertNotIn("synthetic-vercel-bypass-secret", SafeJSONFormatter().format(logs.records[0]))

    @patch("core.qstash_mail.requests.post")
    def test_production_never_publishes_preview_bypass_secret(self, post):
        with override_settings(QSTASH_MAIL_ENABLED=True, QSTASH_MAIL_PREVIEW_ENABLED=False):
            publish_account_mail_wakeup(str(uuid4()))
        post.assert_not_called()

    @patch("core.qstash_mail.requests.post")
    def test_http_error_logs_only_status_and_allowlisted_category(self, post):
        cases = ((401, "authentication_rejected"), (400, "bad_request"), (429, "rate_limited"), (502, "other"))
        for status, category in cases:
            with self.subTest(status=status):
                response = Mock()
                response.status_code = status
                response.json.return_value = {"error": "synthetic-qstash-token synthetic-vercel-bypass-secret https://preview.example/private?token=hidden"}
                response.raise_for_status.side_effect = requests.HTTPError("synthetic-sensitive-exception-message", response=response)
                post.return_value = response
                with self.assertLogs("veyra.operations", level="WARNING") as logs:
                    publish_account_mail_wakeup(str(uuid4()))
                safe_line = SafeJSONFormatter().format(logs.records[0])
                self.assertIn(f'"qstash_http_status": {status}', safe_line)
                self.assertIn(f'"qstash_error_category": "{category}"', safe_line)
                for sensitive in ("synthetic-qstash-token", "synthetic-sensitive-exception-message", "synthetic-vercel-bypass-secret", "https://preview.example", "token=hidden"):
                    self.assertNotIn(sensitive, safe_line)
                response.json.assert_called_once_with()
