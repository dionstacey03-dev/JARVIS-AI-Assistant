"""Unit tests for setup diagnostics."""
import unittest
from unittest.mock import patch
import diagnostics


class DiagnosticsTests(unittest.TestCase):
    def test_report_mentions_hardware_limitations(self):
        report = diagnostics.format_report([
            diagnostics.Diagnostic("Python", "OK", "3.12"),
            diagnostics.Diagnostic("PyAudio", "FAIL", "module not found"),
        ])
        self.assertIn("[FAIL] PyAudio", report)
        self.assertIn("does not test microphone, speaker", report)
        self.assertIn("install missing dependencies", report)

    def test_missing_module_is_reported(self):
        with patch.object(diagnostics.importlib.util, "find_spec", return_value=None):
            with patch.object(diagnostics.shutil, "which", return_value=None):
                results = diagnostics.run_diagnostics()
        item = next(x for x in results if x.name == "PyAudio")
        self.assertEqual(item.status, "FAIL")

    def test_non_windows_is_warning(self):
        with patch.object(diagnostics.platform, "system", return_value="Linux"):
            with patch.object(diagnostics.importlib.util, "find_spec", return_value=True):
                with patch.object(diagnostics.shutil, "which", return_value="/usr/bin/ollama"):
                    results = diagnostics.run_diagnostics()
        item = next(x for x in results if x.name == "Operating system")
        self.assertEqual(item.status, "WARN")


if __name__ == "__main__":
    unittest.main()
