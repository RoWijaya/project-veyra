import base64
import hashlib
import json
from datetime import timedelta
from io import BytesIO, StringIO
from unittest.mock import patch

from cryptography.fernet import Fernet
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import PaymentConnection, PaymentTransaction, Product, User
from .observability import SafeJSONFormatter
from .services import create_business, create_order, save_payment_connection
from .test_audit_remediation import ShopFixture


@override_settings(PAYMENT_CREDENTIALS_ENCRYPTION_KEY=Fernet.generate_key().decode())
class TenantSignatureTests(ShopFixture, TestCase):
    def setUp(self):
        super().setUp()
        self.order_record = self.order()
        self.server_key = "SB-Mid-server-test-API"
        self.signature_secret = "test-signing-only"
        self.connection = save_payment_connection(
            business=self.business, actor=self.owner, provider="midtrans", environment="sandbox",
            merchant_id="merchant-fixture", credentials={
                "server_key": self.server_key, "signature_secret_key": self.signature_secret,
            },
        )
        self.attempt = PaymentTransaction.objects.create(
            business=self.business, order=self.order_record, connection=self.connection,
            provider="midtrans", environment="sandbox", expires_at=timezone.now() + timedelta(minutes=10),
            merchant_reference="ORD-SPLIT-FIXTURE", amount=self.order_record.total,
            provider_transaction_id="synthetic-transaction",
        )
        self.payload = {
            "order_id": "ORD-SPLIT-FIXTURE", "status_code": "200", "gross_amount": "25000.00",
            "transaction_id": "synthetic-transaction", "transaction_status": "settlement", "payment_type": "qris",
        }

    def signed(self, key, **changes):
        payload = {**self.payload, **changes}
        message = payload["order_id"] + payload["status_code"] + payload["gross_amount"] + key
        return {**payload, "signature_key": hashlib.sha512(message.encode()).hexdigest()}

    def callback(self, payload):
        return self.client.post("/api/payments/webhooks/midtrans/", payload, content_type="application/json")

    @patch("urllib.request.urlopen")
    def test_tenant_accepts_only_the_configured_signing_key_and_replay_keeps_payment(self, transport):
        for payload in (
            self.payload, {**self.payload, "signature_key": "invalid"}, self.signed(self.server_key),
            self.signed("different-tenant-signature"),
        ):
            self.assertEqual(self.callback(payload).status_code, 401)
        transport.assert_not_called()
        transport.return_value = BytesIO(json.dumps(self.payload).encode())
        for _ in range(2):
            self.assertEqual(self.callback(self.signed(self.signature_secret)).status_code, 200)
        transport.assert_called_once()
        self.attempt.refresh_from_db()
        self.assertEqual(self.attempt.status, PaymentTransaction.Status.PAID)
        transport.return_value = BytesIO(json.dumps({**self.payload, "transaction_status": "expire"}).encode())
        self.assertEqual(self.callback(self.signed(self.signature_secret, transaction_status="expire")).status_code, 200)
        self.attempt.refresh_from_db()
        self.assertEqual(self.attempt.status, PaymentTransaction.Status.PAID)

    @patch("urllib.request.urlopen")
    def test_tenant_rotation_preserves_existing_attempts_then_honors_revocation(self, transport):
        self.assertEqual(self.callback(self.signed("retired-key")).status_code, 401)
        new_key = "SB-Mid-server-replacement"
        save_payment_connection(
            business=self.business, actor=self.owner, provider="midtrans", environment="sandbox",
            merchant_id="merchant-fixture", credentials={
                "server_key": new_key, "signature_secret_key": "replacement-signing",
            },
        )
        transport.return_value = BytesIO(json.dumps(self.payload).encode())
        self.assertEqual(self.callback(self.signed(self.signature_secret)).status_code, 200)
        authorized = transport.call_args.args[0].get_header("Authorization")
        self.assertEqual(base64.b64decode(authorized.removeprefix("Basic ")).decode(), new_key + ":")
        self.attempt.refresh_from_db()
        self.assertEqual(self.attempt.status, PaymentTransaction.Status.PAID)
        call_command("retire_payment_signatures", connection=self.connection.pk, stdout=StringIO())
        self.assertEqual(self.callback(self.signed(self.signature_secret)).status_code, 401)
        self.attempt.refresh_from_db()
        self.assertEqual(self.attempt.status, PaymentTransaction.Status.PAID)

    @patch("urllib.request.urlopen")
    def test_only_the_explicitly_listed_tenant_can_use_legacy_signing(self, transport):
        save_payment_connection(
            business=self.business, actor=self.owner, provider="midtrans", environment="sandbox",
            merchant_id="merchant-fixture", credentials={"server_key": self.server_key},
        )
        self.assertEqual(self.callback(self.signed(self.server_key)).status_code, 401)
        with override_settings(MIDTRANS_LEGACY_SIGNING_CONNECTIONS={"987654321"}):
            self.assertEqual(self.callback(self.signed(self.server_key)).status_code, 401)
        transport.assert_not_called()
        transport.return_value = BytesIO(json.dumps(self.payload).encode())
        with override_settings(MIDTRANS_LEGACY_SIGNING_CONNECTIONS={str(self.connection.pk)}):
            self.assertEqual(self.callback(self.signed(self.server_key)).status_code, 200)

    @patch("urllib.request.urlopen")
    def test_unbound_confirmation_requires_the_expected_merchant(self, transport):
        self.attempt.provider_transaction_id = ""
        self.attempt.save(update_fields=["provider_transaction_id"])
        for merchant in ({}, {"merchant_id": "different-merchant"}):
            transport.return_value = BytesIO(json.dumps({**self.payload, **merchant}).encode())
            self.assertEqual(self.callback(self.signed(self.signature_secret)).status_code, 503)
            self.attempt.refresh_from_db()
            self.assertEqual(self.attempt.status, PaymentTransaction.Status.PENDING)
            self.assertEqual(self.attempt.provider_transaction_id, "")
        transport.return_value = BytesIO(json.dumps({**self.payload, "merchant_id": "merchant-fixture"}).encode())
        self.assertEqual(self.callback(self.signed(self.signature_secret)).status_code, 200)
        self.attempt.refresh_from_db()
        self.assertEqual(self.attempt.status, PaymentTransaction.Status.PAID)

    def test_unknown_transaction_cannot_be_applied(self):
        self.assertEqual(self.callback(self.signed(self.signature_secret, order_id="unknown")).status_code, 400)
        self.attempt.refresh_from_db()
        self.assertEqual(self.attempt.status, PaymentTransaction.Status.PENDING)

    @patch("urllib.request.urlopen")
    def test_signed_notification_with_wrong_amount_is_rejected(self, transport):
        response = self.callback(self.signed(self.signature_secret, gross_amount="1.00"))
        self.assertEqual(response.status_code, 400)
        transport.assert_not_called()
        self.attempt.refresh_from_db()
        self.assertEqual(self.attempt.status, PaymentTransaction.Status.PENDING)

    @patch("urllib.request.urlopen")
    def test_authoritative_status_with_wrong_amount_is_not_applied(self, transport):
        status = {**self.payload, "gross_amount": "1.00"}
        transport.return_value = BytesIO(json.dumps(status).encode())
        response = self.callback(self.signed(self.signature_secret))
        self.assertEqual(response.status_code, 503)
        self.attempt.refresh_from_db()
        self.assertEqual(self.attempt.status, PaymentTransaction.Status.PENDING)

    @patch("urllib.request.urlopen")
    def test_tenant_signature_cannot_settle_another_tenants_attempt(self, transport):
        other_owner = User.objects.create_user("other-payment-owner@example.invalid")
        other_business = create_business(
            owner=other_owner, name="Other payment shop", slug="other-payment-shop",
        )
        other_product = Product.objects.create(business=other_business, name="Coffee", price=25000)
        other_order = create_order(
            business=other_business, actor=other_owner, items=[(other_product.pk, 1)],
            location_id=other_business.locations.get().pk,
        )
        other_connection = save_payment_connection(
            business=other_business, actor=other_owner, provider="midtrans", environment="sandbox",
            merchant_id="other-merchant", credentials={
                "server_key": "SB-Mid-server-other-API",
                "signature_secret_key": "other-tenant-signing",
            },
        )
        other_attempt = PaymentTransaction.objects.create(
            business=other_business, order=other_order, connection=other_connection,
            provider="midtrans", environment="sandbox",
            expires_at=timezone.now() + timedelta(minutes=10),
            merchant_reference="ORD-OTHER-TENANT-FIXTURE", amount=other_order.total,
            provider_transaction_id="other-tenant-transaction",
        )

        payload = self.signed(
            self.signature_secret, order_id=other_attempt.merchant_reference,
            transaction_id=other_attempt.provider_transaction_id,
        )
        self.assertEqual(self.callback(payload).status_code, 401)
        transport.assert_not_called()
        self.attempt.refresh_from_db()
        other_attempt.refresh_from_db()
        self.assertEqual(self.attempt.status, PaymentTransaction.Status.PENDING)
        self.assertEqual(other_attempt.status, PaymentTransaction.Status.PENDING)

    @patch(
        "core.device_views.process_payment_webhook",
        side_effect=RuntimeError("synthetic-secret-error"),
    )
    def test_unexpected_webhook_error_is_logged_without_error_details(self, process):
        with self.assertLogs("veyra.operations", level="ERROR") as captured:
            response = self.callback(self.signed(self.signature_secret))
        self.assertEqual(response.status_code, 500)
        record = next(
            entry for entry in captured.records
            if getattr(entry, "event", None) == "payment.webhook_processing_failed"
        )
        self.assertEqual(record.request_id, response["X-Request-ID"])
        rendered = SafeJSONFormatter().format(record)
        self.assertIn('"exception_type": "RuntimeError"', rendered)
        self.assertNotIn("synthetic-secret-error", rendered)


@override_settings(
    VEYRA_BILLING_MIDTRANS_SERVER_KEY="synthetic-platform-api",
    VEYRA_BILLING_MIDTRANS_SIGNATURE_SECRET_KEY="synthetic-platform-signing",
)
class BillingSignatureTests(TestCase):
    def test_signature_is_checked_before_platform_reference_lookup(self):
        reference = "VB-00000000000040008000000000000000"
        payload = {"order_id": reference, "status_code": "200", "gross_amount": "100.00"}
        url = reverse("billing_notification")
        for key, status in ((None, 403), ("synthetic-platform-api", 403), ("synthetic-platform-signing", 404)):
            signed = dict(payload)
            if key:
                signed["signature_key"] = hashlib.sha512((reference + "200" + "100.00" + key).encode()).hexdigest()
            self.assertEqual(self.client.post(url, signed, content_type="application/json").status_code, status)


    @override_settings(
        VEYRA_BILLING_MIDTRANS_SIGNATURE_SECRET_KEY="",
        VEYRA_BILLING_MIDTRANS_ALLOW_LEGACY_SIGNATURE=False,
    )
    def test_platform_legacy_signing_requires_explicit_compatibility(self):
        reference = "VB-00000000000040008000000000000000"
        payload = {"order_id": reference, "status_code": "200", "gross_amount": "100.00"}
        payload["signature_key"] = hashlib.sha512(
            (reference + "200" + "100.00" + "synthetic-platform-api").encode()
        ).hexdigest()
        url = reverse("billing_notification")
        self.assertEqual(self.client.post(url, payload, content_type="application/json").status_code, 403)
        with override_settings(VEYRA_BILLING_MIDTRANS_ALLOW_LEGACY_SIGNATURE=True):
            self.assertEqual(self.client.post(url, payload, content_type="application/json").status_code, 404)

    @override_settings(VEYRA_BILLING_MIDTRANS_SIGNATURE_SECRET_KEY="synthetic-platform-api")
    def test_platform_does_not_accept_a_copied_api_key_as_the_signature_secret(self):
        reference = "VB-00000000000040008000000000000000"
        payload = {"order_id": reference, "status_code": "200", "gross_amount": "100.00"}
        payload["signature_key"] = hashlib.sha512(
            (reference + "200" + "100.00" + "synthetic-platform-api").encode()
        ).hexdigest()
        self.assertEqual(
            self.client.post(reverse("billing_notification"), payload, content_type="application/json").status_code, 403,
        )
