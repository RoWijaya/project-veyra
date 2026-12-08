import os
import runpy
import ssl
import sys
import unittest
from pathlib import Path
from unittest.mock import patch


class DatabaseTLSTests(unittest.TestCase):
    def load_settings(self, **overrides):
        env = {
            "DATABASE_URL": (
                "postgresql://user@pooler.example.com:5432/postgres"
                "?sslmode=verify-full&sslrootcert=/etc/secrets/supabase-ca.crt"
            ),
            "DJANGO_DEBUG": "1",
            **overrides,
        }
        with patch.dict(os.environ, env, clear=True), patch.dict(sys.modules, {"dotenv": None}):
            return runpy.run_module("config.settings")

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

    def test_vercel_requires_a_valid_ca(self):
        for pem in ("", "invalid certificate"):
            with self.subTest(pem=pem), self.assertRaisesRegex(RuntimeError, "SUPABASE_CA_CERT"):
                self.load_settings(VERCEL="1", SUPABASE_CA_CERT=pem)

    def test_non_vercel_keeps_configured_ca_path(self):
        for path in ("/etc/secrets/supabase-ca.crt", "/app/certs/supabase-ca.crt"):
            with self.subTest(path=path):
                settings = self.load_settings(
                    SUPABASE_CA_CERT="unused",
                    DATABASE_URL=f"postgresql://user@db/postgres?sslmode=verify-full&sslrootcert={path}",
                )
                options = settings["DATABASES"]["default"]["OPTIONS"]
                self.assertEqual(options["sslrootcert"], path)
                self.assertEqual(options["sslmode"], "verify-full")
