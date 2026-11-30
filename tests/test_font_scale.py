"""Tests for accessible font scaling boundaries."""
import unittest
from font_scale import adjust_scale, scaled_size


class FontScaleTests(unittest.TestCase):
    def test_scale_increases_and_decreases(self):
        self.assertEqual(adjust_scale(1.0, 0.1), 1.1)
        self.assertEqual(adjust_scale(1.0, -0.1), 0.9)

    def test_scale_is_clamped(self):
        self.assertEqual(adjust_scale(1.6, 0.1), 1.6)
        self.assertEqual(adjust_scale(0.8, -0.1), 0.8)

    def test_scaled_font_size_is_integer_and_readable(self):
        self.assertEqual(scaled_size(12, 1.5), 18)
        self.assertEqual(scaled_size(9, 0.8), 8)


if __name__ == "__main__":
    unittest.main()
