import json
from datetime import timedelta
from unittest.mock import patch
from urllib.parse import urlsplit

from cryptography.fernet import Fernet
from django.core import signing
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import (
    DiningTable,
    Membership,
    Order,
    PaymentConnection,
    PaymentTransaction,
    Printer,
    Product,
    User,
)
from .permissions import order_tracking_cookie_name, order_tracking_cookie_signer
from .services import create_business, create_order, save_payment_connection


class AccountRecoveryPresentationTests(TestCase):
    def test_unknown_invitation_offers_a_safe_recovery_path(self):
        response = self.client.get(reverse("accept_invitation", args=["unknown-business", "invalid"]))
        self.assertContains(response, "Ask the business owner to send a new invitation.", status_code=404)
        self.assertContains(response, 'href="/login/"', status_code=404)
        self.assertIn("no-store", response["Cache-Control"])

    def test_home_links_to_the_product_and_its_next_workflow(self):
        response = self.client.get(reverse("home"))
        self.assertContains(response, 'href="#product"')
        self.assertContains(response, 'id="product"')
        self.assertContains(response, 'href="#operations"')
        self.assertContains(response, 'id="operations"')
        self.assertContains(response, 'href="/register/"')
        self.assertContains(response, 'href="#preparation">Prepare and hand off')
        self.assertContains(response, 'id="preparation" data-story-chapter')
        self.assertContains(response, 'href="#inventory-tour">Track stock')
        self.assertContains(response, 'id="inventory-tour" data-story-chapter')

    def test_home_offers_the_workspace_to_signed_in_users(self):
        self.client.force_login(User.objects.create_user("landing-owner@example.invalid"))
        response = self.client.get(reverse("home"))
        self.assertContains(response, "Open your workspace")
        self.assertContains(response, 'href="/app/"')
        self.assertNotContains(response, 'href="/register/"')


class SharedComponentPresentationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user("component-owner@example.invalid")
        cls.business = create_business(owner=cls.owner, name="Component Café", slug="component-cafe")

    def test_management_choices_have_names_and_submit_as_checkbox_values(self):
        self.client.force_login(self.owner)
        Printer.objects.create(business=self.business, name="Bar counter printer")
        Product.objects.create(business=self.business, name="Iced latte", price=24000)
        team = self.client.get(reverse("team", args=[self.business.slug]))
        self.assertContains(team, 'type="checkbox" name="permissions" value="catalog.view"')
        station = self.client.get(reverse("stations", args=[self.business.slug]))
        self.assertContains(station, 'type="checkbox" name="capabilities" value="orders.view"')
        self.assertContains(station, "Bar counter printer")
        self.assertContains(station, 'for="id_printer_name"')
        self.assertContains(station, 'id="id_name"', count=1)
        self.assertContains(station, 'id="id_location"', count=1)
        self.assertNotContains(station, "Printer object")
        recipes = self.client.get(reverse("recipes", args=[self.business.slug]))
        self.assertContains(recipes, "Iced latte")
        self.assertNotContains(recipes, "Product object")

    @override_settings(DEBUG=False, ALLOWED_HOSTS=["testserver"])
    def test_blocked_and_missing_pages_offer_safe_recovery(self):
        self.assertContains(self.client.get("/page-that-does-not-exist/"), "Page not found", status_code=404)
        staff = User.objects.create_user("component-collaborator@example.invalid")
        Membership.objects.create(business=self.business, user=staff, permissions=["catalog.view"])
        self.client.force_login(staff)
        response = self.client.post(reverse("categories", args=[self.business.slug]), {"name": "Denied"})
        self.assertContains(response, "Access restricted", status_code=403)
        self.assertContains(response, 'href="/app/"', status_code=403)
        browser = Client(enforce_csrf_checks=True)
        browser.force_login(self.owner)
        response = browser.post(reverse("categories", args=[self.business.slug]), {"name": "Missing token"})
        self.assertContains(response, "This form could not be submitted", status_code=403)

    @override_settings(PAYMENT_CREDENTIALS_ENCRYPTION_KEY=Fernet.generate_key().decode())
    def test_payment_form_uses_provider_fields_and_never_redisplays_a_secret(self):
        self.client.force_login(self.owner)
        url = reverse("payment_settings", args=[self.business.slug])
        form_page = self.client.get(url)
        self.assertContains(form_page, "Midtrans server key")
        self.assertContains(form_page, "BCA client secret")
        self.assertNotContains(form_page, 'name="credential_bundle"')
        secret = "synthetic-test-key-841"
        fields = {
            "action": "save", "provider": "midtrans", "environment": "sandbox",
            "merchant_id": "component-test", "server_key": secret,
        }
        invalid = self.client.post(url, fields)
        self.assertContains(invalid, "Midtrans Signature Secret Key")
        self.assertNotContains(invalid, secret)
        same_key = self.client.post(url, {**fields, "signature_secret_key": secret})
        self.assertContains(same_key, "Use a separate Signature Secret Key")
        self.assertFalse(PaymentConnection.objects.filter(business=self.business).exists())
        hidden_bundle = self.client.post(url, {
            **fields, "credential_bundle": json.dumps({"server_key": secret}),
        })
        self.assertEqual(hidden_bundle.status_code, 200)
        self.assertFalse(PaymentConnection.objects.filter(business=self.business).exists())

        signature_secret = "synthetic-signing-key-842"
        saved = self.client.post(url, {**fields, "signature_secret_key": signature_secret})
        self.assertRedirects(saved, url)
        self.assertNotContains(self.client.get(url), secret)
        self.assertNotContains(self.client.get(url), signature_secret)
        connection = PaymentConnection.objects.get(business=self.business, provider="midtrans")
        self.assertEqual(connection.merchant_id, "component-test")
        self.assertNotIn(secret, connection.credentials_ciphertext)
        self.assertNotIn(signature_secret, connection.credentials_ciphertext)


@override_settings(PAYMENT_CREDENTIALS_ENCRYPTION_KEY=Fernet.generate_key().decode())
class GuestPaymentQRPresentationTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("guest-payment-owner@example.invalid")
        self.business = create_business(
            owner=self.owner, name="Sandbox Cafe", slug="sandbox-cafe"
        )
        self.location = self.business.locations.get(name="Main location")
        self.table = DiningTable.objects.create(
            business=self.business, location=self.location, name="Table 1"
        )
        self.product = Product.objects.create(
            business=self.business, name="Iced coffee", price=25000
        )
        self.connection = save_payment_connection(
            business=self.business,
            actor=self.owner,
            provider=PaymentConnection.Provider.MIDTRANS,
            environment=PaymentConnection.Environment.SANDBOX,
            merchant_id="sandbox-merchant",
            credentials={
                "server_key": "synthetic-sandbox-key",
                "signature_secret_key": "synthetic-signature-key",
            },
        )
        self.tracking_token = "guest-tracking-token"
        self.order = create_order(
            business=self.business,
            actor=None,
            items=[(self.product.pk, 1)],
            order_type=Order.OrderType.DINE_IN,
            table=self.table,
            guest_tracking_token=self.tracking_token,
            payment_method=Order.PaymentMethod.QRIS,
            payment_provider=PaymentConnection.Provider.MIDTRANS,
        )
        self.order.payment_status = Order.PaymentStatus.PENDING
        self.order.save(update_fields=["payment_status"])
        self.payment = PaymentTransaction.objects.create(
            business=self.business,
            order=self.order,
            connection=self.connection,
            provider=PaymentConnection.Provider.MIDTRANS,
            environment=PaymentConnection.Environment.SANDBOX,
            amount=self.order.total,
            qr_payload="synthetic-sandbox-qris-payload",
            expires_at=timezone.now() + timedelta(minutes=10),
        )
        self.tracking_url = reverse("guest_order_tracking", args=[self.order.pk])

    def authorize_guest(self, client):
        client.cookies[order_tracking_cookie_name(self.order.pk)] = (
            order_tracking_cookie_signer(self.order.pk).sign(self.tracking_token)
        )

    def test_guest_qr_is_large_and_simulator_link_is_limited_and_temporary(self):
        self.assertEqual(Client().get(self.tracking_url, secure=True).status_code, 404)
        self.authorize_guest(self.client)
        page = self.client.get(self.tracking_url, secure=True)
        self.assertContains(page, 'width="320" height="320"')
        self.assertContains(page, "Confirm the recipient and amount before paying.")
        self.assertContains(page, "Temporary QR image URL for the Midtrans Sandbox Simulator")
        self.assertNotContains(page, "api.sandbox.midtrans.com")
        self.assertNotContains(page, "synthetic-sandbox-key")
        self.assertIn("no-store", page["Cache-Control"])

        image_url = page.context["sandbox_qr_url"]
        self.assertTrue(image_url.startswith("https://testserver/"))
        image_path = urlsplit(image_url).path
        image = Client().get(image_path, secure=True)
        self.assertEqual(image.status_code, 200)
        self.assertEqual(image["Content-Type"], "image/svg+xml")
        self.assertIn("no-store", image["Cache-Control"])
        self.assertEqual(image["Referrer-Policy"], "no-referrer")
        self.assertIn(b"<svg", image.content)

        token = image_path.rsplit("/", 1)[-1][:-4]
        tampered = reverse("sandbox_payment_qr_image", args=[token + "x"])
        self.assertEqual(Client().get(tampered, secure=True).status_code, 404)

        now = timezone.now().timestamp()
        with patch("django.core.signing.time.time", return_value=now + 301):
            self.assertEqual(Client().get(image_path, secure=True).status_code, 404)

    def test_sandbox_image_capability_rejects_production_or_expired_attempts(self):
        self.authorize_guest(self.client)
        self.payment.environment = PaymentConnection.Environment.PRODUCTION
        self.payment.save(update_fields=["environment"])
        production_page = self.client.get(self.tracking_url, secure=True)
        self.assertEqual(production_page.context["sandbox_qr_url"], "")

        self.payment.environment = PaymentConnection.Environment.SANDBOX
        self.payment.expires_at = timezone.now() - timedelta(seconds=1)
        self.payment.save(update_fields=["environment", "expires_at"])
        capability = signing.dumps(
            {"order_id": str(self.order.pk), "payment_id": str(self.payment.pk)},
            salt="veyra-sandbox-qr-image",
        )
        expired_image = reverse("sandbox_payment_qr_image", args=[capability])
        self.assertEqual(Client().get(expired_image, secure=True).status_code, 404)
