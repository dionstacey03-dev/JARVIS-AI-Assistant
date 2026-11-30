"""Unit tests for the read-only process CPU report."""
import unittest
from unittest.mock import patch

from process_cpu import get_top_cpu_processes


class ProcessCpuTests(unittest.TestCase):
    def test_reports_sorted_processes(self):
        with patch("process_cpu._sample_cpu_processes", return_value=[
            ("low.exe", 1.2), ("busy.exe", 45.0), ("mid.exe", 12.0),
        ]):
            result = get_top_cpu_processes()
        self.assertIn("busy.exe", result)
        self.assertLess(result.index("busy.exe"), result.index("mid.exe"))
        self.assertIn("read-only", result)

    def test_handles_no_accessible_processes(self):
        with patch("process_cpu._sample_cpu_processes", return_value=[]):
            self.assertIn("could not read process CPU", get_top_cpu_processes())


if __name__ == "__main__":
    unittest.main()
