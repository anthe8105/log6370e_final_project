"""Audit shipped inputs, independent occurrence counts, locked sampling and evidence.

This validates stored labels; it does not infer or regenerate semantic judgments.
"""
from collections import defaultdict
import math
from pathlib import PurePosixPath
from .common import ROOT, OPS, read_csv, read_json, sha256_file
from .draw_sample import select_sample
from .annotation_schema import validate_record, flatten


def verify_hashes(root,manifest_name='inputs.sha256.json'):
    """Reject missing or altered versioned inputs before computing results."""
    expected=read_json(root/manifest_name)['sha256']
    for name,digest in expected.items():
        if not (root/name).is_file() or sha256_file(root/name)!=digest:
            raise ValueError(f'Input missing or checksum changed: {name}')
    return len(expected)


def validate_annotations(frame,sample,annotations,profiles,evidence,codebook_version):
    """Check exact sample coverage and reconstruct linked annotations for validation."""
    ids={r['record_id'] for r in sample}
    anns={r['record_id']:r for r in annotations}
    op={(r['record_id'],r['operation_code']):r for r in profiles}
    if len(anns)!=len(annotations) or set(anns)!=ids:
        raise ValueError('Final labels must cover exactly the locked main sample')
    if len(op)!=len(profiles) or set(op)!={(rid,k) for rid in ids for k in OPS}:
        raise ValueError('Operation profiles must contain four unique categories per main text')
    if {r['codebook_version'] for r in annotations}!={codebook_version}:
        raise ValueError('Annotation codebook version differs from the final configuration')
    links=defaultdict(list)
    for row in evidence:
        key=(row['record_id'],row['operation_code'])
        if key not in op or row['phase']!='main' or row['reviewer_id']!=anns[row['record_id']]['reviewer_id']:
            raise ValueError('Evidence outside the final main-sample operation domain')
        links[key].append(dict(family=row['safeguard_code'],force=row['safeguard_force'],
            operation=dict(start=int(row['operation_line_start']),end=int(row['operation_line_end'])),
            safeguard=dict(start=int(row['safeguard_line_start']),end=int(row['safeguard_line_end'])),
            rationale=row['linkage_rationale']))
    lengths={r['record_id']:int(r['text_lines']) for r in frame}
    for rid,a in anns.items():
        if a['reviewer_kind'] != 'human' or a['phase']!='main':
            raise ValueError('Invalid annotation provenance or phase')
        operations={}
        for code in OPS:
            row=op[(rid,code)]
            operations[code]=dict(presence=row['operation_presence'],guard_state=row['force_profile'],
                evidence=dict(start=int(row['operation_line_start']) if row['operation_line_start'] else None,
                              end=int(row['operation_line_end']) if row['operation_line_end'] else None),
                links=links[(rid,code)])
        record=dict(record_id=rid,phase='main',agent_instruction=a['agent_instruction'],notes=a['notes'],operations=operations)
        validate_record(record,lengths[rid])
        reconstructed,expected_profiles,_=flatten(record,a)
        if reconstructed!=a:
            raise ValueError(f'Inconsistent content summary: {rid}')
        for expected in expected_profiles:
            actual=op[(rid,expected['operation_code'])]
            if {k:'' if v is None else str(v) for k,v in expected.items()}!=actual:
                raise ValueError(f'Inconsistent operation/evidence summary: {rid}/{expected["operation_code"]}')
    return len(anns)


def audit(root=ROOT):
    hashed=verify_hashes(root)
    cfg=read_json(root/'config.json')
    frame=read_csv(root/'data/cleaned_contents.csv')
    occurrences=read_csv(root/'data/occurrences.csv')
    sample=read_csv(root/'data/sample.csv')
    mapping={r['record_id']:r for r in frame}
    if len(mapping)!=len(frame) or len({r['file_sha'] for r in frame})!=len(frame):
        raise ValueError('Content frame is not unique')
    groups=defaultdict(list);seen=set()
    for row in occurrences:
        key=(row['repo_full_name'],row['path'])
        if key in seen or row['repo_full_name']!=row['repo_full_name'].casefold() or PurePosixPath(row['path']).name!='SKILL.md':
            raise ValueError('Occurrence identity, normalization or filename invariant failed')
        seen.add(key)
        if row['record_id'] not in mapping or row['file_sha']!=mapping[row['record_id']]['file_sha']:
            raise ValueError('Occurrence has conflicting content identity')
        groups[row['record_id']].append(row)
    if set(groups)!=set(mapping):raise ValueError('Frame and occurrence domains differ')
    for rid,rows in groups.items():
        checks=dict(n_occurrences=len(rows),n_repos=len({r['repo_full_name'] for r in rows}),n_owners=len({r['owner'] for r in rows}))
        if any(int(mapping[rid][k])!=v for k,v in checks.items()):raise ValueError(f'Count mismatch: {rid}')
    expected,pilot=select_sample(frame,cfg)
    if [r['record_id'] for r in sample]!=[r['record_id'] for r in expected]:raise ValueError('Locked sample selection changed')
    for actual,wanted in zip(sample,expected):
        for k in ['design_weight','inclusion_probability']:
            if not math.isclose(float(actual[k]),wanted[k],rel_tol=1e-12):raise ValueError('Sampling weights changed')
        for k in ['stratum','population_size','sample_size','random_rank','file_sha']:
            if actual[k]!=str(wanted[k]):raise ValueError(f'Sampling field changed: {k}')
    stored_pilot=read_csv(root/'data/pilot.csv')
    expected_pilot=[{k:str(r[k]) for k in ['record_id','file_sha','text_chars']} for r in pilot]
    if stored_pilot!=expected_pilot:raise ValueError('Stored pilot differs from deterministic selection')
    pilot_labels=read_csv(root/'data/pilot_annotations.csv')
    if len(pilot_labels)!=len(stored_pilot) or {r['record_id'] for r in pilot_labels}!={r['record_id'] for r in stored_pilot} or any(r['phase']!='pilot' or r['codebook_version']!=cfg['codebook_version'] for r in pilot_labels):raise ValueError('Final pilot summaries do not match the separate pilot domain')
    if {r['record_id'] for r in sample}&{r['record_id'] for r in pilot}:raise ValueError('Pilot overlaps main sample')
    lock=read_json(root/'data/sample.lock.json')
    if lock['frame_sha256']!=sha256_file(root/'data/cleaned_contents.csv') or lock['main_ids']!=[r['record_id'] for r in sample] or lock['pilot_ids']!=[r['record_id'] for r in pilot]:raise ValueError('Sample lock mismatch')
    n=validate_annotations(frame,sample,read_csv(root/'data/annotations_final.csv'),read_csv(root/'data/operation_profiles.csv'),read_csv(root/'data/evidence.csv'),cfg['codebook_version'])
    print(f'PASS: {hashed} input hashes; {len(frame):,} content counts from {len(occurrences):,} occurrences; {n} main labels, four profiles each and source-line evidence.')


if __name__=='__main__':audit()
