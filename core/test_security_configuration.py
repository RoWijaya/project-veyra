import unittest

from config.security_settings import (
    env_bool_value,
    validate_database_security,
    validate_redis_url,
)


class SecureConfigurationTests(unittest.TestCase):
    def test_boolean_parsing_strips_whitespace_and_fails_closed(self):
        self.assertFalse(env_bool_value(None, default=False))
        self.assertTrue(env_bool_value(" true "))
        self.assertFalse(env_bool_value("false", default=True))
        self.assertFalse(env_bool_value("malformed", default=True))
        self.assertTrue(env_bool_value("  YES "))
        self.assertFalse(env_bool_value("perhaps", default=True))

    def test_remote_database_requires_full_tls_verification(self):
        with self.assertRaises(RuntimeError):
            validate_database_security("db.example.test", {})
        with self.assertRaises(RuntimeError):
            validate_database_security("db.example.test", {"sslmode": "require"})
        validate_database_security("db.example.test", {"sslmode": "verify-full"})

    def test_local_database_can_use_local_development_transport(self):
        validate_database_security("127.0.0.1", {})
        validate_database_security("localhost", {"sslmode": "disable"})

    def test_remote_redis_requires_tls(self):
        secret_url = "redis://synthetic-user:synthetic-secret@cache.example.test:6379/0"
        with self.assertRaises(RuntimeError) as error:
            validate_redis_url(secret_url)
        self.assertNotIn("synthetic-secret", str(error.exception))
        parsed = validate_redis_url("rediss://user:password@cache.example.test:6379/0")
        self.assertEqual(parsed.hostname, "cache.example.test")

    def test_plain_redis_is_allowed_only_for_local_hosts(self):
        parsed = validate_redis_url("redis://127.0.0.1:6379/0")
        self.assertEqual(parsed.scheme, "redis")
        validate_redis_url("redis://redis:6379/0")
        with self.assertRaises(RuntimeError):
            validate_redis_url("redis://redis:6379/0", vercel=True)
        with self.assertRaises(RuntimeError):
            validate_redis_url("redis://cache.example.test:not-a-port/0")


if __name__ == "__main__":
    unittest.main()
