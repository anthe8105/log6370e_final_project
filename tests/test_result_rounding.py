"""Result tables must be byte-stable across linear-algebra backends."""
import tempfile
import unittest
from pathlib import Path

import numpy as np

from src.common import RESULT_DIGITS, write_csv, write_result_csv


class ResultRoundingTests(unittest.TestCase):
    def test_last_bit_differences_serialize_identically(self):
        # Values differing only in the last few ULPs, as seen between
        # macOS (Accelerate) and Linux (OpenBLAS) builds of the same numpy.
        a = 0.18724643463211102
        b = np.nextafter(np.nextafter(a, 1), 1)
        self.assertNotEqual(a, b)
        with tempfile.TemporaryDirectory() as tmp:
            pa, pb = Path(tmp) / "a.csv", Path(tmp) / "b.csv"
            write_result_csv(pa, [dict(x=a, n=3, s="", y=float(b) * 0 + 2.0)], ["x", "n", "s", "y"])
            write_result_csv(pb, [dict(x=float(b), n=3, s="", y=2.0)], ["x", "n", "s", "y"])
            self.assertEqual(pa.read_bytes(), pb.read_bytes())
            self.assertEqual(pa.read_text().splitlines()[1], "0.1872464346,3,,2.0")

    def test_non_finite_ints_and_strings_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "r.csv"
            write_result_csv(p, [dict(a=float("nan"), b=7, c="text", d=True)], ["a", "b", "c", "d"])
            self.assertEqual(p.read_text().splitlines()[1], "nan,7,text,True")

    def test_inputs_are_not_rounded_by_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "i.csv"
            write_csv(p, [dict(x=0.123456789012345678)], ["x"])
            self.assertEqual(p.read_text().splitlines()[1], repr(0.123456789012345678))

    def test_rounding_precision_is_fixed(self):
        self.assertEqual(RESULT_DIGITS, 10)


if __name__ == "__main__":
    unittest.main()
