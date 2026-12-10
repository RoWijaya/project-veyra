import os
import runpy
import ssl
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


class DatabaseTLSTests(unittest.TestCase):
    def load_settings_env(self, env):
        with patch.dict(os.environ, env, clear=True), patch.dict(sys.modules, {"dotenv": None}):
            return runpy.run_module("config.settings")

    def load_settings(self, **overrides):
        env = {
            "DATABASE_URL": (
                "postgresql://user@pooler.example.com:5432/postgres"
                "?sslmode=verify-full&sslrootcert=/etc/secrets/supabase-ca.crt"
            ),
            "DJANGO_DEBUG": "1",
            **overrides,
        }
        if env.get("VERCEL") == "1":
            env.setdefault("REDIS_URL", "rediss://cache.example.test:6379/0")
        return self.load_settings_env(env)

    def test_debug_defaults_off_and_only_explicit_true_enables_it(self):
        env = {
            "DJANGO_SECRET_KEY": "synthetic-" + "x" * 50,
            "DATABASE_URL": "postgresql://user@localhost/postgres",
            "REDIS_URL": "redis://127.0.0.1:6379/0",
        }
        self.assertFalse(self.load_settings_env(env)["DEBUG"])
        self.assertTrue(self.load_settings_env({**env, "DJANGO_DEBUG": " true "})["DEBUG"])
        self.assertFalse(self.load_settings_env({**env, "DJANGO_DEBUG": "false"})["DEBUG"])
        self.assertFalse(self.load_settings_env({**env, "DJANGO_DEBUG": "not-a-bool"})["DEBUG"])

    def test_debug_off_without_strong_key_fails_safely(self):
        with self.assertRaisesRegex(RuntimeError, "strong DJANGO_SECRET_KEY"):
            self.load_settings_env(
                {
                    "DATABASE_URL": "postgresql://user@localhost/postgres",
                    "REDIS_URL": "redis://127.0.0.1:6379/0",
                }
            )

    def test_vercel_writes_ca_file_and_verifies_hostname(self):
        certificate = ssl.create_default_context().get_ca_certs(binary_form=True)[0]
        pem = ssl.DER_cert_to_PEM_cert(certificate)
        settings = self.load_settings(VERCEL="1", SUPABASE_CA_CERT=pem)
        self.addCleanup(settings["_supabase_ca_dir"].cleanup)
        database = settings["DATABASES"]["default"]
        options = database["OPTIONS"]
        path = Path(options["sslrootcert"])
        self.assertTrue(path.is_absolute())
        self.assertEqual(path.read_text(encoding="ascii"), pem)
        self.assertEqual(options["sslmode"], "verify-full")
        self.assertEqual(database["PORT"], 5432)

    def test_vercel_ca_overrides_unavailable_url_certificate_path(self):
        certificate = ssl.create_default_context().get_ca_certs(binary_form=True)[0]
        pem = ssl.DER_cert_to_PEM_cert(certificate)
        settings = self.load_settings(
            VERCEL="1",
            SUPABASE_CA_CERT=pem,
            DATABASE_URL=(
                "postgresql://user@pooler.example.com:5432/postgres"
                "?sslmode=verify-full&sslrootcert=C%3A%5Clocal%5Csupabase-ca.crt"
            ),
        )
        self.addCleanup(settings["_supabase_ca_dir"].cleanup)
        database = settings["DATABASES"]["default"]
        options = database["OPTIONS"]
        path = Path(options["sslrootcert"])
        self.assertTrue(path.is_absolute())
        self.assertTrue(path.is_file())
        self.assertEqual(path.read_text(encoding="ascii"), pem)
        self.assertNotEqual(options["sslrootcert"], r"C:\local\supabase-ca.crt")
        self.assertEqual(options["sslmode"], "verify-full")

    def test_vercel_requires_a_valid_ca(self):
        for pem in ("", "invalid certificate"):
            with self.subTest(pem=pem), self.assertRaisesRegex(RuntimeError, "SUPABASE_CA_CERT"):
                self.load_settings(VERCEL="1", SUPABASE_CA_CERT=pem)

    def test_non_vercel_keeps_configured_ca_path(self):
        certificate = ssl.create_default_context().get_ca_certs(binary_form=True)[0]
        pem = ssl.DER_cert_to_PEM_cert(certificate)
        with tempfile.TemporaryDirectory() as directory:
            for name in ("supabase-ca.crt", "root.crt"):
                path = Path(directory) / name
                path.write_text(pem, encoding="ascii")
                with self.subTest(path=name):
                    settings = self.load_settings(
                        SUPABASE_CA_CERT="unused",
                        DATABASE_URL=f"postgresql://user@db/postgres?sslmode=verify-full&sslrootcert={path}",
                    )
                    options = settings["DATABASES"]["default"]["OPTIONS"]
                    self.assertEqual(options["sslrootcert"], str(path))
                    self.assertEqual(options["sslmode"], "verify-full")

    def test_non_vercel_rejects_missing_or_invalid_ca_file(self):
        with tempfile.TemporaryDirectory() as directory:
            missing = Path(directory) / "missing.crt"
            invalid = Path(directory) / "invalid.crt"
            invalid.write_text("not a certificate", encoding="ascii")
            for path in (missing, invalid):
                with self.subTest(path=path.name), self.assertRaisesRegex(RuntimeError, "sslrootcert"):
                    self.load_settings(
                        DATABASE_URL=(
                            "postgresql://user@db/postgres?sslmode=verify-full&sslrootcert="
                            f"{path}"
                        )
                    )
