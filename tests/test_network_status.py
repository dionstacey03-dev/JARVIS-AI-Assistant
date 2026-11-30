"""Tests for read-only local network status reporting."""

import socket
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import network_status


class NetworkStatusTests(unittest.TestCase):
    def test_reports_active_interface_and_filters_loopback(self):
        addresses = {
            "Wi-Fi": [
                SimpleNamespace(family=socket.AF_INET, address="192.168.1.25"),
                SimpleNamespace(family=socket.AF_INET, address="127.0.0.1"),
            ],
            "Down": [SimpleNamespace(family=socket.AF_INET, address="10.0.0.4")],
        }
        stats = {
            "Wi-Fi": SimpleNamespace(isup=True),
            "Down": SimpleNamespace(isup=False),
        }
        with patch.object(network_status.psutil, "net_if_addrs", return_value=addresses), \
             patch.object(network_status.psutil, "net_if_stats", return_value=stats):
            result = network_status.get_network_status()
        self.assertIn("Wi-Fi: 192.168.1.25", result)
        self.assertNotIn("127.0.0.1", result)
        self.assertNotIn("Down:", result)
        self.assertIn("does not test internet access", result)

    def test_reports_no_usable_addresses(self):
        with patch.object(network_status.psutil, "net_if_addrs", return_value={}), \
             patch.object(network_status.psutil, "net_if_stats", return_value={}):
            self.assertIn("No active network adapter", network_status.get_network_status())

    def test_handles_adapter_query_error(self):
        with patch.object(network_status.psutil, "net_if_addrs", side_effect=OSError("blocked")):
            self.assertIn("could not read local network information", network_status.get_network_status())


if __name__ == "__main__":
    unittest.main()
