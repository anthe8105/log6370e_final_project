"""Tests for unclear-label enumeration, data-driven plot ticks and safe reproduction."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np

from src import analyze, plot, reproduce
from src.common import sha256_file, write_json


class UnclearEnumerationTests(unittest.TestCase):
    def setUp(self):
        self.guard = np.array(["present", "none", "unclear", "unclear", "unclear", "present", "none", "unclear"])
        self.domain = np.array([True, True, True, True, True, True, True, False])
        self.outcome = np.array([True, False, True, False, True, False, True, True])
        self.weights = np.array([1., 2., 3., 1., 2., 1., 4., 5.])

    def test_enumerates_every_allocation_inside_the_domain(self):
        differences = analyze.enumerate_unclear_allocations(self.guard, self.domain, self.outcome, self.weights)
        self.assertEqual(len(differences), 2 ** 3)

    def test_outcome_aligned_scenarios_are_the_enumerated_extrema(self):
        result = analyze.validate_unclear_bounds(self.guard, self.domain, self.outcome, self.weights)
        differences = analyze.enumerate_unclear_allocations(self.guard, self.domain, self.outcome, self.weights)
        self.assertEqual((result["unclear_records"], result["assignments_enumerated"]), (3, 8))
        self.assertAlmostEqual(result["minimum_risk_difference"], differences.min())
        self.assertAlmostEqual(result["maximum_risk_difference"], differences.max())
        self.assertTrue(result["extrema_verified"])

    def test_mismatched_extrema_are_rejected(self):
        with patch.object(analyze, "outcome_aligned_labels", lambda guard, domain, outcome, minimum: np.where(guard == "unclear", "none", guard)):
            with self.assertRaisesRegex(ValueError, "differ from enumerated extrema"):
                analyze.validate_unclear_bounds(self.guard, self.domain, self.outcome, self.weights)


class TailTickTests(unittest.TestCase):
    def test_reported_maxima_become_ticks(self):
        self.assertEqual(plot.tail_ticks([131, 40]), [2, 5, 10, 40, 131])

    def test_reference_ticks_beyond_or_crowding_the_data_are_dropped(self):
        self.assertEqual(plot.tail_ticks([9, 6]), [2, 6, 9])
        self.assertEqual(plot.tail_ticks([4, 3]), [2, 3, 4])


class ReproduceRestoreTests(unittest.TestCase):
    def test_shipped_tables_survive_a_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            table = root / "data/result.csv"
            table.parent.mkdir()
            table.write_text("a\n1\n")
            write_json(root / "results.sha256.json", dict(sha256={"data/result.csv": sha256_file(table)}))
            snapshot = reproduce.snapshot_results(root)
            table.write_text("a\n2\n")
            changed = reproduce.changed_results(root)
            self.assertEqual(changed, ["data/result.csv"])
            keep = reproduce.restore_results(snapshot, changed, root)
            self.assertEqual(table.read_text(), "a\n1\n")
            self.assertEqual((keep / "data/result.csv").read_text(), "a\n2\n")
            self.assertEqual(reproduce.changed_results(root), [])


if __name__ == "__main__":
    unittest.main()
