import asyncio
import json
import time
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from asgiref.sync import sync_to_async
from channels.layers import get_channel_layer
from channels.testing import WebsocketCommunicator
from django.conf import settings
from django.test import Client, TestCase, TransactionTestCase, override_settings
from joserfc import jwt
from joserfc.jwk import RSAKey
from requests import Response

from .models import GoogleIdentity, User
from .services import create_business


class PasswordAuthenticationWithoutFactorsTests(TestCase):
    def test_privileged_account_logs_in_without_challenge_or_enrollment_redirect(self):
        user = User.objects.create_user("owner@example.com", "Long-Password-For-Owner-8842!")
        user.is_staff = True
        user.save(update_fields=["is_staff"])
        create_business(owner=user, name="Protected business", slug="protected-business")

        response = self.client.post("/login/", {
            "email": user.email,
            "password": "Long-Password-For-Owner-8842!",
        })

        self.assertRedirects(response, "/app/", fetch_redirect_response=False)
        self.assertEqual(self.client.get("/app/").status_code, 200)

    def test_old_factor_routes_are_not_accessible(self):
        user = User.objects.create_user("legacy-session@example.com", "Long-Password-8842!")
        self.client.force_login(user)
        session = self.client.session
        session["mfa_version"] = "legacy-factor-version"
        session["mfa_next"] = "/admin/"
        session.save()

        for path in ("/account/mfa/setup/", "/account/mfa/", "/account/mfa/qr.svg"):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 404)
        self.assertEqual(self.client.get("/app/").status_code, 200)


@override_settings(
    GOOGLE_CLIENT_ID="test-client",
    GOOGLE_CLIENT_SECRET="test-secret",
    GOOGLE_REDIRECT_URI="http://testserver/auth/google/callback/",
)
class GoogleOIDCWorkflowTests(TestCase):
    def setUp(self):
        self.key = RSAKey.generate_key(2048, parameters={"kid": "test-key"})
        self.nonce = ""
        self.changes = {}
        self.token_request = None
        self.bad_signature = False
        self.http = patch("requests.sessions.Session.send", side_effect=self.provider)
        self.http.start()
        self.addCleanup(self.http.stop)

    def provider(self, request, **kwargs):
        response = Response()
        response.status_code = 200
        response.request = request
        if ".well-known" in request.url:
            payload = {
                "issuer": "https://accounts.google.com",
                "authorization_endpoint": "https://accounts.google.com/o/oauth2/v2/auth",
                "token_endpoint": "https://oauth2.googleapis.com/token",
                "jwks_uri": "https://www.googleapis.com/oauth2/v3/certs",
                "id_token_signing_alg_values_supported": ["RS256"],
            }
        elif request.url.endswith("/certs"):
            payload = {"keys": [self.key.as_dict(private=False)]}
        elif request.url.endswith("/token"):
            self.token_request = request
            claims = {
                "iss": "https://accounts.google.com",
                "sub": "google-subject-1",
                "aud": "test-client",
                "iat": int(time.time()),
                "exp": int(time.time()) + 300,
                "nonce": self.nonce,
                "email": "google@example.com",
                "email_verified": True,
                **self.changes,
            }
            signing_key = RSAKey.generate_key(2048) if self.bad_signature else self.key
            payload = {
                "access_token": "external-test-token",
                "token_type": "Bearer",
                "id_token": jwt.encode({"alg": "RS256", "kid": "test-key"}, claims, signing_key),
            }
        else:
            raise AssertionError("Unexpected external request")
        response._content = json.dumps(payload).encode()
        response.headers["Content-Type"] = "application/json"
        return response

    def start(self, **data):
        response = self.client.post("/auth/google/start/", data)
        self.assertEqual(response.status_code, 302)
        query = parse_qs(urlparse(response.url).query)
        self.nonce = query["nonce"][0]
        self.assertEqual(query["code_challenge_method"], ["S256"])
        return query["state"][0]

    def callback(self, state):
        return self.client.get("/auth/google/callback/", {"state": state, "code": "test-code"})

    def test_signed_oidc_login_pkce_and_state_replay(self):
        state = self.start()
        self.assertEqual(self.callback(state).status_code, 302)
        self.assertEqual(self.client.get("/app/").status_code, 200)
        body = self.token_request.body
        self.assertIn("code_verifier=", body.decode() if isinstance(body, bytes) else body)
        self.assertEqual(self.callback(state).status_code, 400)

    def test_matching_email_requires_explicit_authenticated_link(self):
        user = User.objects.create_user("google@example.com", "Password-Secure-8842!")
        self.assertEqual(self.callback(self.start()).status_code, 400)
        self.client.force_login(user)
        state = self.start(intent="link", password="Password-Secure-8842!")
        self.assertEqual(self.callback(state).status_code, 302)
        self.assertTrue(GoogleIdentity.objects.filter(user=user).exists())
        self.assertEqual(self.client.get("/account/security/").status_code, 404)

    def test_invalid_identity_claims_fail_closed(self):
        for changes in (
            {"nonce": "wrong"},
            {"aud": "wrong"},
            {"iss": "https://evil.invalid"},
            {"exp": int(time.time()) - 600},
            {"email_verified": False},
        ):
            with self.subTest(changes=changes):
                self.changes = changes
                self.assertEqual(self.callback(self.start()).status_code, 400)
                self.assertNotIn("_auth_user_id", self.client.session)

    def test_wrong_state_and_invalid_signature_are_rejected(self):
        self.start()
        self.assertEqual(self.callback("wrong-state").status_code, 400)
        self.bad_signature = True
        self.assertEqual(self.callback(self.start()).status_code, 400)


class AuthenticatedSessionRealtimeTests(TransactionTestCase):
    def test_owner_websocket_works_without_factor_and_closes_after_logout(self):
        user = User.objects.create_user("socket-owner@example.com", "Long-Password-For-Socket-8842!")
        business = create_business(owner=user, name="Session stream", slug="session-stream")
        browser = Client()
        browser.post("/login/", {
            "email": user.email,
            "password": "Long-Password-For-Socket-8842!",
        })

        async def scenario():
            def connection():
                session_key = browser.cookies[settings.SESSION_COOKIE_NAME].value
                cookie = f"{settings.SESSION_COOKIE_NAME}={session_key}".encode()
                return WebsocketCommunicator(
                    application,
                    f"/ws/business/{business.slug}/orders/",
                    headers=[(b"cookie", cookie), (b"origin", b"http://localhost")],
                )

            socket = connection()
            accepted, _ = await socket.connect()
            self.assertTrue(accepted)
            await sync_to_async(browser.post, thread_sensitive=True)("/logout/")
            await get_channel_layer().group_send(f"business_{business.pk.hex}", {
                "type": "order.update", "event_id": "session-revocation-check",
                "event": "order.updated", "order_id": "test-order", "status": "new",
            })
            self.assertEqual((await socket.receive_output(timeout=3))["code"], 4403)
            await socket.disconnect()

        from config.asgi import application

        asyncio.run(scenario())
