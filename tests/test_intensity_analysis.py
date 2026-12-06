"""Isolated tests for the intensity estimands and original-design resampling."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from src.analyze import bootstrap_indices
from src import plot
from src.common import write_csv, write_json
from src.intensity_analysis import compute, conditional_statistics, intensity_weighted_quantile, largest_ids, preserve_baseline_intervals


def fixture():
    # Rows c/d deliberately remain in the original bootstrap design even though
    # they do not belong to the determinate operation-bearing analysis domain.
    return dict(
        ids=list("abcdefgh"), repos=np.array([1, 1, 1, 1, 2, 3, 5, 11]),
        weights=np.array([45.] * 4 + [5.] * 4),
        group=np.array(["present", "none", "present", "unclear", "present", "none", "present", "none"]),
        determinate=np.array([True, True, False, False, True, True, True, True]),
        sample=[dict(stratum="singleton" if i < 4 else "reused", population_size=180 if i < 4 else 20)
                for i in range(8)],
    )


class IntensityTests(unittest.TestCase):
    def setUp(self):
        self.data = fixture()
        self.draws = bootstrap_indices(self.data["sample"], 120, 42)
        self.tables = compute(self.data, self.draws)

    def test_stage_one_uses_domain_design_weights_and_all_fixed_thresholds(self):
        rows = [r for r in self.tables["thresholds"] if r["context"] == "stage1_determinate"]
        self.assertEqual({r["threshold"] for r in rows}, {2, 5, 10})
        for group in ("present", "none"):
            row = next(r for r in rows if r["group"] == group and r["threshold"] == 2)
            self.assertEqual(row["unweighted_n"], 3)
            self.assertAlmostEqual(row["estimate"], 10 / 55)
            self.assertNotAlmostEqual(row["estimate"], 2 / 3)

    def test_stage_two_conditions_on_reuse_and_preserves_original_draw_size(self):
        for group, expected in (("present", 3.5), ("none", 7.)):
            row = next(r for r in self.tables["conditional"] if r["group"] == group and r["metric"] == "mean")
            self.assertEqual(row["unweighted_n"], 2)
            self.assertEqual(row["estimate"], expected)
        self.assertEqual(self.draws.shape, (120, 8))
        self.assertTrue(np.all(np.sum(self.draws < 4, axis=1) == 4))
        self.assertTrue(np.any(self.draws == 2))  # excluded record remains sampled
        with self.assertRaisesRegex(ValueError, "original full-sample size"):
            compute(self.data, self.draws[:, :4])

    def test_conditional_quantile_is_weighted_inverse_cdf(self):
        stats = conditional_statistics(np.array([2, 4, 20]), np.array([8., 1., 1.]), np.ones(3, bool))
        self.assertEqual(stats["median"], 2)
        self.assertEqual(stats["q3"], 2)
        self.assertEqual(stats["mean"], 4)
        self.assertEqual(stats["maximum"], 20)

    def test_equal_stratum_weight_quantile_has_exact_even_sample_boundary(self):
        values = np.array([2] * 33 + [3] * 33)
        weights = np.full(66, 14.085)
        # The four central values are 2,2,3,3. The inverse-CDF median is
        # the 33rd observation, unlike an interpolated sample median of 2.5.
        self.assertEqual(list(values[31:35]), [2, 2, 3, 3])
        self.assertEqual(intensity_weighted_quantile(values, weights, .5), 2)
        for q, expected in ((0, 2), (.25, 2), (.5, 2), (.75, 3), (1, 3)):
            self.assertEqual(intensity_weighted_quantile(values, weights, q), expected)
        self.assertTrue(np.isnan(intensity_weighted_quantile(np.array([]), np.array([]), .5)))
        with self.assertRaisesRegex(ValueError, "probability"):
            intensity_weighted_quantile(values, weights, 1.1)

    def test_paired_difference_interval_uses_same_bootstrap_draws(self):
        # Matching group distributions need not have identical draws, but the
        # mean contrast is independently reconstructed from each full draw.
        contrasts = []
        for draw in self.draws:
            means = {}
            for group in ("present", "none"):
                selected = draw[self.data["determinate"][draw] &
                                (self.data["group"][draw] == group) & (self.data["repos"][draw] >= 2)]
                means[group] = np.mean(self.data["repos"][selected]) if len(selected) else np.nan
            contrasts.append(means["present"] - means["none"])
        valid = np.asarray(contrasts)[np.isfinite(contrasts)]
        row = next(r for r in self.tables["effects"] if r["metric"] == "mean_difference")
        self.assertEqual(row["valid_bootstrap_replicates"], len(valid))
        if len(valid) >= 108:
            np.testing.assert_allclose([row["ci_low"], row["ci_high"]], np.quantile(valid, [.025, .975]))

    def test_tail_is_inclusive_monotone_and_zero_above_group_maximum(self):
        rows = [r for r in self.tables["ccdf"] if r["group"] == "present"]
        self.assertEqual(rows[0]["n_repos"], 2)
        self.assertEqual(rows[0]["weighted_ccdf"], 1)
        self.assertEqual(next(r for r in rows if r["n_repos"] == 5)["weighted_ccdf"], .5)
        self.assertEqual(next(r for r in rows if r["n_repos"] == 6)["weighted_ccdf"], 0)
        self.assertTrue(np.all(np.diff([r["weighted_ccdf"] for r in rows]) <= 0))

    def test_influence_diagnostics_never_replace_or_mutate_primary(self):
        before = self.data["repos"].copy()
        self.assertEqual(largest_ids(self.data), {"present": 6, "none": 7})
        rows = {r["scenario"]: r for r in self.tables["influence"]}
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows["full_primary"]["present_mean"], 3.5)
        self.assertEqual(rows["full_primary"]["none_mean"], 7)
        self.assertEqual(rows["remove_present_largest"]["removed_record_ids"], "g")
        self.assertEqual(rows["remove_present_largest"]["present_mean"], 2)
        self.assertEqual(rows["remove_present_largest"]["none_mean"], 7)
        self.assertEqual(rows["remove_both_largest"]["mean_difference"], -1)
        np.testing.assert_array_equal(before, self.data["repos"])

    def test_largest_tie_rule_removes_only_one_fixed_record(self):
        self.data["repos"][4] = 5
        self.assertEqual(largest_ids(self.data)["present"], 4)
        out = compute(self.data, self.draws)
        row = next(r for r in out["influence"] if r["scenario"] == "remove_present_largest")
        self.assertEqual(row["present_n"], 1)
        self.assertEqual(row["removed_record_ids"], "e")

    def test_frozen_primary_intervals_leave_other_extension_results_unchanged(self):
        import copy
        original = copy.deepcopy(self.tables)
        groups = [dict(context="main", group=g, reused_probability=10 / 55,
                       ci_low=.11, ci_high=.29, valid_bootstrap_replicates=2000)
                  for g in ("present", "none")]
        effects = [dict(context="main", contrast="present_minus_none", risk_difference=0,
                        ci_low=-.13, ci_high=.14, valid_bootstrap_replicates=2000)]
        preserve_baseline_intervals(self.tables, groups, effects)
        for name in self.tables:
            for before, after in zip(original[name], self.tables[name]):
                is_primary = name in ("thresholds", "effects") and before["context"] == "stage1_determinate" and before["threshold"] == 2
                if is_primary:
                    self.assertEqual(after["estimate"], before["estimate"])
                    self.assertEqual(after["ci_low"], .11 if name == "thresholds" else -.13)
                    self.assertEqual(after["valid_bootstrap_replicates"], 2000)
                else:
                    self.assertEqual(before, after)
        groups[0]["reused_probability"] = .9
        with self.assertRaisesRegex(ValueError, "differs from the frozen baseline"):
            preserve_baseline_intervals(self.tables, groups, effects)

    def test_figures_render_isolated_saved_summaries(self):
        # Deterministic replicated full design avoids sparse-fixture CI gaps.
        tables = compute(self.data, np.tile(np.arange(8), (40, 1)))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rows = tables["ccdf"]
            write_csv(root / "data/enhanced_intensity_ccdf.csv", rows, list(rows[0]))
            write_json(root / "data/enhanced_intensity_metadata.json", dict(reused_group_n=dict(present=3, none=4)))
            (root / "figures").mkdir()
            with patch.object(plot, "ROOT", root):
                plot.tail()
            for ext in ("pdf", "png"):
                self.assertGreater((root / f"figures/report_rq2_intensity.{ext}").stat().st_size, 100)


if __name__ == "__main__":
    unittest.main()
