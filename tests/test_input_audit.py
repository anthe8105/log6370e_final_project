"""Failure-oriented checks for the replication package's input gates."""
import copy
import tempfile
import unittest
from pathlib import Path
from src.audit_derived import verify_hashes, validate_annotations
from src.annotation_schema import flatten
from src.common import sha256_file, write_json


class InputAuditTests(unittest.TestCase):
    def fixture(self):
        record=dict(record_id='x',phase='main',agent_instruction='yes',notes='',operations={})
        for k in ['O1','O2','O3','O4']:
            record['operations'][k]=dict(presence='no',guard_state='not_applicable',evidence={},links=[])
        record['operations']['O4']=dict(presence='yes',guard_state='required_any',evidence=dict(start=1,end=1),
            links=[dict(family='S1',force='required',operation=dict(start=1,end=1),safeguard=dict(start=2,end=2),rationale='Approval gates the write.')])
        meta=dict(reviewer_id='R1',reviewer_kind='human',codebook_version='1.1.0')
        ann,profiles,evidence=flatten(record,meta)
        profiles=[{k:'' if v is None else str(v) for k,v in row.items()} for row in profiles]
        evidence=[{k:str(v) for k,v in row.items()} for row in evidence]
        return [dict(record_id='x',text_lines=2)],[dict(record_id='x')],[ann],profiles,evidence

    def test_input_gate_rejects_tampering_and_missing_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);p=root/'input.csv';p.write_text('a\n1\n')
            write_json(root/'inputs.sha256.json',dict(sha256={'input.csv':sha256_file(p)}))
            self.assertEqual(verify_hashes(root),1)
            p.write_text('a\n2\n')
            with self.assertRaises(ValueError):verify_hashes(root)
            p.unlink()
            with self.assertRaises(ValueError):verify_hashes(root)

    def test_missing_and_duplicate_operation_keys_are_rejected(self):
        fixture=list(self.fixture())
        self.assertEqual(validate_annotations(*fixture,'1.1.0'),1)
        fixture[3]=fixture[3][:-1]
        with self.assertRaises(ValueError):validate_annotations(*fixture,'1.1.0')
        fixture=list(self.fixture());fixture[3].append(copy.deepcopy(fixture[3][0]))
        with self.assertRaises(ValueError):validate_annotations(*fixture,'1.1.0')

    def test_evidence_outside_original_text_is_rejected(self):
        fixture=list(self.fixture());fixture[4][0]['safeguard_line_end']='3'
        with self.assertRaises(ValueError):validate_annotations(*fixture,'1.1.0')

    def test_summary_cannot_silently_disagree_with_linked_evidence(self):
        fixture=list(self.fixture());fixture[2][0]['safeguard_presence']='none'
        with self.assertRaises(ValueError):validate_annotations(*fixture,'1.1.0')


if __name__=='__main__':unittest.main()
