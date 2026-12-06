"""Isolated labeled fixtures for category breadth, bounds and design weights."""
import itertools
import tempfile
import unittest
from pathlib import Path

import numpy as np

from src.breadth_analysis import analyze_breadth, classify_breadth, metric_summary
from src.common import OPS, read_csv, sha256_file, write_csv, write_json


class BreadthTests(unittest.TestCase):
    def test_category_breadth_is_not_any_guard_or_action_coverage(self):
        presence = np.array([["yes", "no", "no", "no"],
                             ["yes", "yes", "no", "no"],
                             ["yes", "yes", "no", "no"]])
        guards = np.array([["none", "not_applicable", "not_applicable", "not_applicable"],
                           ["present", "none", "not_applicable", "not_applicable"],
                           ["present", "present", "not_applicable", "not_applicable"]])
        got = classify_breadth(presence, guards)
        self.assertEqual(got["classes"].tolist(), ["none", "some", "all"])
        np.testing.assert_allclose(got["breadth"], [0., .5, 1.])
        # A one-category text can have all categories linked. This is never a
        # claim that all the individual actions within that category are linked.
        got = classify_breadth(presence[:1], np.array([["present", "none", "none", "none"]]))
        self.assertEqual(got["classes"][0], "all")

    def test_unknown_operation_and_unknown_guard_prevent_complete_case(self):
        p = np.array([["yes", "unclear", "no", "no"],
                      ["yes", "yes", "no", "no"],
                      ["no", "no", "no", "no"]])
        g = np.array([["present", "unclear", "not_applicable", "not_applicable"],
                      ["present", "unclear", "not_applicable", "not_applicable"],
                      ["not_applicable"] * 4])
        got = classify_breadth(p, g)
        self.assertFalse(got["complete"].any())
        self.assertTrue(np.isnan(got["breadth"]).all())
        np.testing.assert_allclose(got["lower"][:2], [.5, .5])
        np.testing.assert_allclose(got["upper"][:2], [1., 1.])
        self.assertTrue(np.isnan(got["lower"][2]))

    def test_label_bounds_equal_enumerated_extrema(self):
        # One known linked category, one known guard-unclear category and two
        # operation-unclear categories. Enumerate absent/unguarded/guarded.
        p = np.array([["yes", "yes", "unclear", "unclear"]])
        g = np.array([["present", "unclear", "unclear", "unclear"]])
        got = classify_breadth(p, g)
        possibilities = []
        for known_guard, uncertain in itertools.product([0, 1], itertools.product([0, 1, 2], repeat=2)):
            k = 2 + sum(value != 0 for value in uncertain)
            linked = 1 + known_guard + sum(value == 2 for value in uncertain)
            possibilities.append(linked / k)
        self.assertEqual(got["lower"][0], min(possibilities))
        self.assertEqual(got["upper"][0], max(possibilities))

    def test_full_design_draws_restrict_domain_after_resampling(self):
        values = np.array([0., 1., np.nan, np.nan])
        domain = np.array([True, True, False, False])
        weights = np.array([45., 5., 45., 5.])
        indices = np.tile([0, 1, 2, 3], (200, 1))
        indices[:10] = [2, 2, 3, 3]  # No selected-domain records in ten draws.
        row = metric_summary(values, domain, weights, indices, context="fixture", metric="mean")
        self.assertAlmostEqual(row["estimate"], .1)
        self.assertEqual(row["valid_bootstrap_replicates"], 190)
        self.assertAlmostEqual(row["ci_low"], .1)
        self.assertAlmostEqual(row["ci_high"], .1)

    def test_zero_support_is_not_a_zero_estimate(self):
        row = metric_summary(np.zeros(4), np.zeros(4, dtype=bool), np.ones(4),
                             np.tile(np.arange(4), (30, 1)), context="fixture", metric="share")
        self.assertEqual(row["estimate"], "")
        self.assertEqual(row["ci_low"], "")
        self.assertEqual(row["valid_bootstrap_replicates"], 0)

    def test_isolated_end_to_end_weighted_fixture_and_input_hashes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            ids = ["singleton-a", "singleton-b", "reused-a", "reused-b"]
            sample = [dict(record_id=rid, stratum="singleton" if i < 2 else "reused",
                           population_size=90 if i < 2 else 10, sample_size=2,
                           design_weight=45 if i < 2 else 5) for i, rid in enumerate(ids)]
            frame = [dict(record_id=rid, n_repos=1 if i < 2 else 2, n_owners=1, text_chars=100)
                     for i, rid in enumerate(ids)]
            anns = [dict(record_id=rid, agent_instruction="yes", operation_status="yes",
                         safeguard_presence="none" if i < 2 else "present") for i, rid in enumerate(ids)]
            profiles = [dict(record_id=rid, operation_code=code,
                             operation_presence="yes" if code == "O1" else "no",
                             safeguard_presence=("none" if i < 2 else "present")
                             if code == "O1" else "not_applicable")
                        for i, rid in enumerate(ids) for code in OPS]
            for name, rows in [("sample", sample), ("cleaned_contents", frame),
                               ("annotations_final", anns), ("operation_profiles", profiles)]:
                write_csv(root / f"data/{name}.csv", rows, list(rows[0]))
            hashes = {f"data/{name}.csv": sha256_file(root / f"data/{name}.csv")
                      for name in ["sample", "cleaned_contents", "annotations_final", "operation_profiles"]}
            write_json(root / "enhancements_plan.json", dict(approved_input_sha256=hashes,
                       bootstrap_replicates=100, bootstrap_seed=42, status="fixture_only",
                       version="fixture", breadth=dict(metric="category breadth fixture")))
            analyze_breadth(root)
            rows = read_csv(root / "data/enhanced_breadth_summary.csv")
            mean = next(r for r in rows if r["metric"] == "mean_breadth")
            self.assertAlmostEqual(float(mean["estimate"]), .1)
            all_class = next(r for r in rows if r["context"] == "complete_cases" and r["category"] == "all")
            self.assertAlmostEqual(float(all_class["estimate"]), .1)
            self.assertEqual(len(read_csv(root / "data/enhanced_breadth_unclear.csv")), 0)
            within = read_csv(root / "data/enhanced_breadth_by_operation_count.csv")
            self.assertTrue(all(r["estimate"] == "" for r in within if r["operation_count"] != "1"))
            for name, digest in hashes.items():
                self.assertEqual(sha256_file(root / name), digest)
            # Hash verification is an actual gate, not just output metadata.
            with (root / "data/annotations_final.csv").open("a") as handle:
                handle.write("changed\n")
            with self.assertRaisesRegex(ValueError, "Approved input changed"):
                analyze_breadth(root)


if __name__ == "__main__":
    unittest.main()
