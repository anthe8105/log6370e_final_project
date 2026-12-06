"""Tests of consequential counting, design and annotation boundaries."""
import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np

from src import analyze, build_frame, annotation_schema as annotations, plot
from src.common import blob_sha1, read_csv, write_csv, write_json
from src.draw_sample import select_sample


def artifact(repo, path, text, representative=True, sha=None):
    return dict(repo_full_name=repo, path=path, filename=Path(path).name, file_sha=sha or blob_sha1(text.encode()), content=text if representative else None, dedup_primary=int(representative), frontmatter_valid=1, location_class="skills-dir")


def label(rid="r1", guard="none"):
    operations = {k: {"presence": "no", "guard_state": "not_applicable", "evidence": {"start": None, "end": None}, "links": []} for k in ["O1", "O2", "O3", "O4"]}
    operations["O1"] = {"presence": "yes", "guard_state": guard, "evidence": {"start": 1, "end": 1}, "links": []}
    if guard != "none":
        operations["O1"]["links"] = [{"family": "S1", "force": "required", "operation": {"start": 1, "end": 1}, "safeguard": {"start": 2, "end": 2}, "rationale": "Approval explicitly precedes the instructed command."}]
    return {"record_id": rid, "phase": "main", "agent_instruction": "yes", "notes": "", "operations": operations}


class CountingTests(unittest.TestCase):
    def test_distinct_repos_null_copies_and_casefold(self):
        text = "Run a command.\nGet approval first."
        rows = [artifact("Owner/Repo", "a/SKILL.md", text), artifact("owner/repo", "b/SKILL.md", text, False), artifact("Owner/Other", "a/SKILL.md", text, False)]
        frame, occ, _, audit = build_frame.clean_records(rows, [])
        self.assertEqual((frame[0]["n_repos"], frame[0]["n_owners"], frame[0]["n_occurrences"]), (2, 1, 3))
        self.assertEqual(len(occ), 3)
        self.assertEqual(audit["nonrepresentatives_with_null_text"], 2)

    def test_conflicting_keys_are_excluded_not_arbitrarily_selected(self):
        rows = [artifact("a/b", "x/SKILL.md", "one"), artifact("A/B", "x/SKILL.md", "two")]
        frame, occ, exclusion, _ = build_frame.clean_records(rows, [])
        self.assertEqual((frame, occ), ([], []))
        self.assertTrue(all(x["reason"] == "conflicting_hashes_for_normalized_key" for x in exclusion))

    def test_representative_outside_filename_filter_supplies_text(self):
        rows = [artifact("a/b", "x/skill.md", "instructions"), artifact("c/d", "x/SKILL.md", "instructions", False)]
        frame, occ, _, _ = build_frame.clean_records(rows, [])
        self.assertEqual(len(frame), 1)
        self.assertEqual(frame[0]["n_repos"], 1)

    def test_hash_mismatch_does_not_become_empty_text(self):
        rows = [artifact("a/b", "x/SKILL.md", "tampered", sha=blob_sha1(b"original"))]
        frame, _, exclusion, _ = build_frame.clean_records(rows, [])
        self.assertEqual(frame, [])
        self.assertEqual(exclusion[-1]["reason"], "recomputed_git_blob_hash_mismatch")


class DesignTests(unittest.TestCase):
    def test_sample_pilot_disjoint_and_deterministic(self):
        frame = [{"record_id": f"r{i}", "file_sha": f"{i:040x}", "n_repos": 1 if i < 250 else 2, "text_chars": i+1} for i in range(500)]
        cfg = dict(seed=42, main_per_stratum=200, pilot_size=20)
        main, pilot = select_sample(frame, cfg)
        self.assertFalse({r["record_id"] for r in main} & {r["record_id"] for r in pilot})
        self.assertEqual(len(main), 400)
        self.assertEqual(len(pilot), 20)
        self.assertEqual(select_sample(list(reversed(frame)), cfg)[0], main)

    def test_weighting_corrects_outcome_balanced_sample(self):
        values = np.array([0, 0, 1, 1]); weights = np.array([45, 45, 5, 5.])
        self.assertAlmostEqual(analyze.weighted_ratio(values, np.ones(4, dtype=bool), weights), .1)
        self.assertNotEqual(analyze.weighted_ratio(values, np.ones(4, dtype=bool), weights), values.mean())

    def test_census_stratum_is_not_resampled(self):
        sample = [{"stratum": "only", "population_size": 3} for _ in range(3)]
        indices = analyze.bootstrap_indices(sample, 20, 42)
        self.assertTrue(np.array_equal(indices, np.tile(np.arange(3), (20,1))))


class AnnotationTests(unittest.TestCase):
    def test_no_operation_is_not_guard_absence(self):
        r = label(); r["operations"]["O1"] = copy.deepcopy(r["operations"]["O2"])
        self.assertEqual(annotations.summarize(r), ("no", "not_applicable", "not_applicable"))

    def test_uncertain_operation_cannot_establish_guard_absence(self):
        r=label(); r["operations"]["O2"].update(presence="unclear", guard_state="unclear")
        self.assertEqual(annotations.summarize(r), ("yes", "unclear", "unclear"))

    def test_positive_guard_requires_operation_and_real_line_spans(self):
        r = label(guard="required_any"); annotations.validate_record(r, 2)
        r["operations"]["O1"]["links"][0]["safeguard"]["end"] = 3
        with self.assertRaises(ValueError): annotations.validate_record(r, 2)

    def test_unlinked_required_label_is_rejected(self):
        r = label(); r["operations"]["O1"]["guard_state"] = "required_any"
        with self.assertRaises(ValueError): annotations.validate_record(r, 2)

    def test_full_analysis_on_isolated_labeled_fixture(self):
        # Explicit synthetic fixture, never written into production data/results.
        with tempfile.TemporaryDirectory() as tmp, patch.object(analyze, "ROOT", Path(tmp)), patch.object(analyze, "manifest_update", lambda *a: None):
            root=Path(tmp); ids=["a","b","c","d"]
            sample=[dict(record_id=rid,stratum="singleton" if i<2 else "reused",population_size=90 if i<2 else 10,sample_size=2,design_weight=45 if i<2 else 5) for i,rid in enumerate(ids)]
            frame=[dict(record_id=rid,n_repos=1 if i<2 else 2,n_owners=1) for i,rid in enumerate(ids)]
            final,profiles=[],[]
            for i,rid in enumerate(ids):
                r=label(rid,"required_any" if i%2==0 else "none")
                a,p,_=annotations.flatten(r,dict(reviewer_id="A",reviewer_kind="human",codebook_version="1.0.0"))
                final.append(a);profiles.extend(p)
            write_csv(root/'data/sample.csv',sample,list(sample[0]));write_csv(root/'data/cleaned_contents.csv',frame,list(frame[0]));write_csv(root/'data/annotations_final.csv',final,annotations.ANN_FIELDS);write_csv(root/'data/operation_profiles.csv',profiles,annotations.OP_FIELDS)
            with patch.object(analyze,"config",lambda:dict(seed=42,bootstrap_replicates=100)):
                analyze.analyze()
            out=read_csv(root/'data/results_rq2.csv')
            self.assertTrue(all(abs(float(r['reused_probability'])-.1)<1e-10 for r in out if r['context']=='main'))
            effects=read_csv(root/'data/results_rq2_effects.csv')
            self.assertAlmostEqual(float(effects[0]['risk_difference']),0)
            with patch.object(plot, 'ROOT', root):
                plot.rq1()
            self.assertTrue((root/'figures/report_rq1_operations.pdf').exists())


if __name__ == "__main__":
    unittest.main()
