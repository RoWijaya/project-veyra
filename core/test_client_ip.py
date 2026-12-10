import unittest
from ipaddress import ip_network

from core.client_ip import client_ip


class ClientIPTests(unittest.TestCase):
    trusted = [ip_network("10.0.0.0/8"), ip_network("127.0.0.1/32")]

    def test_untrusted_peer_cannot_spoof_forwarded_header(self):
        self.assertEqual(
            client_ip("198.51.100.10", "203.0.113.5", self.trusted),
            "198.51.100.10",
        )

    def test_trusted_proxy_chain_returns_first_untrusted_hop(self):
        self.assertEqual(
            client_ip("10.1.2.3", "203.0.113.8, 10.9.8.7", self.trusted),
            "203.0.113.8",
        )

    def test_malformed_forwarded_chain_falls_back_to_peer(self):
        self.assertEqual(
            client_ip("10.1.2.3", "203.0.113.8, not-an-ip", self.trusted),
            "10.1.2.3",
        )

    def test_chain_with_only_trusted_addresses_falls_back_to_peer(self):
        self.assertEqual(client_ip("10.1.2.3", "10.9.8.7", self.trusted), "10.1.2.3")

    def test_missing_or_invalid_peer_fails_closed(self):
        self.assertEqual(client_ip(None, "203.0.113.8", self.trusted), "unknown")
        self.assertEqual(client_ip("not-an-ip", "203.0.113.8", self.trusted), "unknown")


if __name__ == "__main__":
    unittest.main()
