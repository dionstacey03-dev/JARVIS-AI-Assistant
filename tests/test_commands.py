"""Unit tests for JARVIS desktop commands without opening apps or websites."""

import unittest
from io import BytesIO
from unittest.mock import patch

import commands


class CommandTests(unittest.TestCase):
    def test_time_command_returns_readable_time(self):
        with patch.object(commands.dt, "datetime") as clock:
            clock.now.return_value.astimezone.return_value.strftime.return_value = "It is 09:30 AM."
            self.assertEqual(commands.execute("what time is it"), "It is 09:30 AM.")

    def test_open_website_uses_browser(self):
        with patch.object(commands.webbrowser, "open") as open_browser:
            self.assertEqual(commands.execute("open github"), "Opening Github.")
        open_browser.assert_called_once_with("https://github.com")

    def test_google_search_encodes_query(self):
        with patch.object(commands.webbrowser, "open") as open_browser:
            result = commands.execute("search google for python async")
        self.assertEqual(result, "Searching Google for python async.")
        open_browser.assert_called_once_with(
            "https://www.google.com/search?q=python+async"
        )

    def test_empty_search_query_is_explained(self):
        self.assertIn("what you would like", commands.execute("search google for"))

    def test_help_command_lists_supported_capabilities(self):
        response = commands.execute("  WHAT CAN YOU DO  ")
        self.assertIn("search Google or YouTube", response)
        self.assertIn("analyze what is on your screen", response)

    def test_help_aliases_are_case_insensitive(self):
        self.assertEqual(commands.execute("commands"), commands.execute("help"))

    def test_custom_alias_dispatches_to_safe_builtin(self):
        with patch.object(commands, "resolve_alias", side_effect=lambda command: "open github" if command == "my shortcut" else None):
            with patch.object(commands.webbrowser, "open") as open_browser:
                self.assertEqual(commands.execute("my shortcut"), "Opening Github.")
        open_browser.assert_called_once_with("https://github.com")

    def test_disk_space_command_reports_current_drive(self):
        usage = type("Usage", (), {"total": 100 * 1024**3, "free": 25 * 1024**3})()
        with patch.object(commands.shutil, "disk_usage", return_value=usage) as disk_usage:
            result = commands.execute("disk space")
        self.assertIn("75 percent", result)
        self.assertIn("75.0 GB used of 100.0 GB", result)
        self.assertIn("25.0 GB free", result)
        disk_usage.assert_called_once_with(".")

    def test_disk_space_handles_query_failure(self):
        with patch.object(commands.shutil, "disk_usage", side_effect=OSError("unavailable")):
            self.assertIn("could not read disk space", commands.execute("disk space"))

    def test_top_processes_lists_highest_memory_first(self):
        from types import SimpleNamespace
        process_list = [
            SimpleNamespace(info={"pid": 10, "name": "SmallApp", "memory_info": SimpleNamespace(rss=20 * 1024 ** 2)}),
            SimpleNamespace(info={"pid": 20, "name": "LargeApp", "memory_info": SimpleNamespace(rss=100 * 1024 ** 2)}),
        ]
        with patch.object(commands.psutil, "process_iter", return_value=process_list):
            result = commands.execute("top processes")
        self.assertIn("LargeApp (PID 20): 100 MB", result)
        self.assertLess(result.index("LargeApp"), result.index("SmallApp"))

    def test_top_processes_handles_no_readable_processes(self):
        with patch.object(commands.psutil, "process_iter", return_value=[]):
            self.assertEqual(commands.execute("process status"), "I could not read process information on this computer.")

    def test_ollama_status_reports_models_and_configured_model(self):
        payload = b'{"models":[{"name":"llama3:latest"},{"name":"qwen2.5:7b"}]}'
        with patch.object(commands.urllib.request, "urlopen", return_value=BytesIO(payload)):
            with patch.dict("os.environ", {"JARVIS_MODEL": "llama3"}):
                result = commands.execute("ollama status")
        self.assertIn("Ollama is running", result)
        self.assertIn("llama3:latest", result)
        self.assertIn("Configured model 'llama3' is installed", result)

    def test_ollama_status_handles_service_unavailable(self):
        with patch.object(commands.urllib.request, "urlopen", side_effect=OSError("offline")):
            self.assertIn("Ollama is not responding", commands.execute("local ai status"))

    def test_unknown_command_is_not_claimed_as_executed(self):
        self.assertIsNone(commands.execute("do something impossible"))

    def test_uptime_command_formats_days_hours_and_minutes(self):
        with patch.object(commands.psutil, "boot_time", return_value=1000):
            with patch.object(
                commands.time,
                "time",
                return_value=1000 + 2 * 86400 + 3 * 3600 + 5 * 60,
            ):
                self.assertEqual(
                    commands.execute("system uptime"),
                    "Your computer has been running for 2 days, 3 hours, 5 minutes.",
                )

    def test_uptime_handles_short_sessions_and_singular_units(self):
        with patch.object(commands.psutil, "boot_time", return_value=0):
            with patch.object(commands.time, "time", return_value=3660):
                self.assertEqual(
                    commands.execute("uptime"),
                    "Your computer has been running for 1 hour, 1 minute.",
                )

    def test_screen_analysis_failure_is_handled(self):
        with patch.object(commands, "capture_screen", side_effect=OSError("no display")):
            self.assertEqual(
                commands.execute("what is on my screen"),
                "I was unable to analyze the screen.",
            )


if __name__ == "__main__":
    unittest.main()
