from unittest.mock import Mock, patch

import requests
from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from .models import PasswordRecoveryDelivery, User, VerificationDelivery


@override_settings(
    MAILERS={"default": {"BACKEND": "core.email_backend.ResendEmailBackend"}},
    RESEND_API_KEY="synthetic-mail-key",
)
class AccountMailTests(TestCase):
    def setUp(self):
        cache.clear()
        self.password = "A-long-synthetic-password-193!"
        self.email = "new-account@example.invalid"

    def register(self):
        return self.client.post("/register/", {
            "email": self.email,
            "first_name": "New",
            "password1": self.password,
            "password2": self.password,
        })

    def test_registration_creates_active_login_ready_user_without_verification_mail(self):
        response = self.register()
        user = User.objects.get(email=self.email)

        self.assertContains(response, "Your account is ready")
        self.assertTrue(user.is_active)
        self.assertTrue(user.has_usable_password())
        self.assertIsNone(user.email_verified_at)
        self.assertFalse(VerificationDelivery.objects.exists())
        self.assertFalse(PasswordRecoveryDelivery.objects.exists())

        login = self.client.post("/login/", {"email": self.email, "password": self.password})
        self.assertEqual(login.status_code, 302)
        self.assertEqual(self.client.session["_auth_user_id"], str(user.pk))

    def test_registration_does_not_send_mail_or_publish_qstash(self):
        with (
            patch("core.qstash_mail.requests.post") as publish,
            patch("core.email_backend.requests.post") as email_api,
        ):
            response = self.register()
        self.assertEqual(response.status_code, 200)
        publish.assert_not_called()
        email_api.assert_not_called()

    def test_verification_endpoints_are_removed(self):
        self.assertEqual(self.client.get("/verify/MQ/token/").status_code, 404)
        self.assertEqual(self.client.post("/verification/resend/", {"email": self.email}).status_code, 404)

    def test_password_recovery_works_without_verification_timestamp(self):
        user = User.objects.create_user(self.email, self.password, email_verified_at=None)
        with patch("core.password_recovery.publish_account_mail_wakeup") as publish:
            with self.captureOnCommitCallbacks(execute=True):
                response = self.client.post("/password-reset/", {"email": self.email})
        self.assertEqual(response.status_code, 302)
        delivery = PasswordRecoveryDelivery.objects.get()
        publish.assert_called_once_with(str(delivery.pk))

        with patch("core.password_recovery.send_account_email", return_value=1) as send:
            call_command("process_account_mail", once=True)
        send.assert_called_once()
        delivery.refresh_from_db()
        self.assertIsNotNone(delivery.finished_at)
        self.assertFalse(delivery.failed)
        self.assertTrue(user.is_active)

    @patch("core.email_backend.requests.post")
    def test_password_recovery_retries_with_stable_idempotency_key(self, transport):
        User.objects.create_user(self.email, self.password)
        self.client.post("/password-reset/", {"email": self.email})
        transport.side_effect = requests.Timeout
        call_command("process_account_mail", once=True)
        delivery = PasswordRecoveryDelivery.objects.get(finished_at__isnull=True)
        first_key = transport.call_args.kwargs["headers"]["Idempotency-Key"]

        PasswordRecoveryDelivery.objects.filter(pk=delivery.pk).update(next_attempt_at=timezone.now())
        transport.side_effect = None
        transport.return_value = Mock(status_code=200, json=Mock(return_value={"id": "synthetic-email"}))
        call_command("process_account_mail", once=True)
        self.assertEqual(transport.call_count, 2)
        self.assertEqual(first_key, transport.call_args.kwargs["headers"]["Idempotency-Key"])
        delivery.refresh_from_db()
        self.assertIsNotNone(delivery.finished_at)
        self.assertFalse(PasswordRecoveryDelivery.objects.exclude(recipient_ciphertext="").exists())
