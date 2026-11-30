"""Tests for read-only Windows startup inventory."""

import unittest
from unittest.mock import MagicMock

from startup_inventory import get_startup_apps


class StartupInventoryTests(unittest.TestCase):
    def test_non_windows_is_supported_message(self):
        self.assertIn("Windows only", get_startup_apps(system="Linux"))

    def test_lists_names_without_command_values(self):
        reg = MagicMock()
        key = MagicMock()
        reg.HKEY_CURRENT_USER = 1
        reg.HKEY_LOCAL_MACHINE = 2
        reg.OpenKey.return_value.__enter__.return_value = key
        reg.QueryInfoKey.return_value = (0, 1, 0)
        reg.EnumValue.return_value = ("Updater", r"C:\\secret\\app.exe --token=abc", 1)
        result = get_startup_apps(registry=reg, system="Windows")
        self.assertIn("Updater", result)
        self.assertNotIn("secret", result)
        self.assertNotIn("token", result)

    def test_missing_run_keys_are_handled(self):
        reg = MagicMock()
        reg.HKEY_CURRENT_USER = 1
        reg.HKEY_LOCAL_MACHINE = 2
        reg.OpenKey.side_effect = OSError("missing")
        self.assertIn("could not find", get_startup_apps(registry=reg, system="Windows"))


if __name__ == "__main__":
    unittest.main()
