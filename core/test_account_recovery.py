import json
from unittest.mock import patch
from uuid import uuid4

from django.conf import settings
from django.core.cache import cache, caches
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from redis.exceptions import ConnectionError as RedisConnectionError

from .account_rate_limit import ATTEMPT_WINDOW, account_attempt_count
from .models import User
from .observability import SafeJSONFormatter


class AccountRecoveryTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_removed_verification_routes_return_not_found(self):
        self.assertEqual(self.client.get("/verify/MQ/token/").status_code, 404)
        self.assertEqual(self.client.post("/verification/resend/", {"email": "recover@example.com"}).status_code, 404)

    def test_login_succeeds_when_counter_cleanup_fails(self):
        password = "Long-Test-Password-8842!safe"
        user = User.objects.create_user("cleanup@example.invalid", password)
        with patch("core.views.cache.delete", side_effect=RedisConnectionError("unavailable")):
            response = self.client.post("/login/", {"email": user.email, "password": password})
        self.assertRedirects(response, "/app/", fetch_redirect_response=False)
        self.assertEqual(self.client.session["_auth_user_id"], str(user.pk))

@override_settings(REGISTRATION_DB_DIAGNOSTICS=True)
class AccountCacheFailureTests(SimpleTestCase):
    @override_settings(CACHES={
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": "REDIS_URL=rediss://private:secret@redis.example.com",
        },
    })
    def test_login_malformed_cache_url_fails_closed_with_safe_diagnostics(self):
        with self.assertLogs("veyra.operations", level="WARNING") as logs:
            response = self.client.post("/login/", {"email": "recover@example.com", "password": "test"})
        self.assertEqual(response.status_code, 503)
        line = SafeJSONFormatter().format(logs.records[0])
        payload = json.loads(line)
        self.assertEqual(payload["account_cache_operation"], "redis_url_parse")
        self.assertEqual(payload["exception_type"], "ValueError")
        self.assertEqual(payload["request_id"], response["X-Request-ID"])
        self.assertNotIn("secret", line)
        self.assertNotIn("redis.example.com", line)
        self.assertNotIn("recover@example.com", line)

    def test_login_fails_closed_if_counter_disappears_again_on_retry(self):
        with (
            patch("core.views.cache.add", return_value=False),
            patch("core.views.cache.incr", side_effect=ValueError("private counter")),
            patch("core.views.authenticate") as authenticate,
            self.assertLogs("veyra.operations", level="WARNING") as logs,
        ):
            response = self.client.post("/login/", {"email": "recover@example.com", "password": "test"})
        self.assertEqual(response.status_code, 503)
        authenticate.assert_not_called()
        line = SafeJSONFormatter().format(logs.records[0])
        self.assertEqual(json.loads(line)["account_cache_operation"], "counter_retry_increment")
        self.assertNotIn("private counter", line)

    def test_password_recovery_preserves_neutral_response_if_cache_unavailable(self):
        with (
            patch("core.account_rate_limit.cache.add", side_effect=ValueError("invalid Redis URL")),
            self.assertLogs("veyra.operations", level="WARNING"),
        ):
            response = self.client.post("/password-reset/", {"email": "recover@example.com"})
        self.assertRedirects(response, "/password-reset/done/", fetch_redirect_response=False)


class RedisAccountCounterTests(SimpleTestCase):
    def test_redis_initializes_and_repairs_expiry_without_extending_active_window(self):
        config = {"default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": settings.REDIS_URL,
        }}
        key = f"test-account-counter:{uuid4().hex}"
        request = RequestFactory().post("/login/")
        with override_settings(CACHES=config):
            backend = caches["default"]
            redis_key = backend.make_and_validate_key(key)
            client = backend._cache.get_client(redis_key, write=True)
            try:
                self.assertEqual(account_attempt_count(request, key), 1)
                self.assertIn(client.ttl(redis_key), range(ATTEMPT_WINDOW - 2, ATTEMPT_WINDOW + 1))

                client.expire(redis_key, 30)
                self.assertEqual(account_attempt_count(request, key), 2)
                self.assertIn(client.ttl(redis_key), range(28, 31))

                client.persist(redis_key)
                self.assertEqual(account_attempt_count(request, key), 3)
                self.assertIn(client.ttl(redis_key), range(ATTEMPT_WINDOW - 2, ATTEMPT_WINDOW + 1))
            finally:
                cache.delete(key)


class PasswordResetPresentationTests(TestCase):
    def test_unusable_link_offers_recovery_without_password_fields(self):
        response = self.client.get("/password-reset/MQ/invalid/")
        self.assertContains(response, "This reset link is no longer available")
        self.assertContains(response, 'href="/password-reset/"')
        self.assertNotContains(response, 'name="password"')
        self.assertNotContains(response, 'name="new_password1"')

    def test_completion_directs_users_to_sign_in_with_the_new_password(self):
        response = self.client.get("/password-reset/complete/")
        self.assertContains(response, "Your password has been updated")
        self.assertContains(response, 'href="/login/"')
        self.assertNotContains(response, "we sent a password reset link")
