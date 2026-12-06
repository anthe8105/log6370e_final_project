"""Immutable approved inputs and shared design bootstrap for exploratory upgrades."""
import numpy as np
from .common import ROOT, OPS, read_csv, read_json, sha256_file
from .analyze import bootstrap_indices


def load_data(root=None):
    root=ROOT if root is None else root
    sample=read_csv(root/'data/sample.csv')
    anns={r['record_id']:r for r in read_csv(root/'data/annotations_final.csv')}
    frame={r['record_id']:r for r in read_csv(root/'data/cleaned_contents.csv')}
    profiles={(r['record_id'],r['operation_code']):r for r in read_csv(root/'data/operation_profiles.csv')}
    ids=[r['record_id'] for r in sample]
    if set(anns)!=set(ids) or len(profiles)!=4*len(ids):raise ValueError('Approved domain mismatch')
    presence=np.array([[profiles[(rid,k)]['operation_presence'] for k in OPS] for rid in ids])
    guards=np.array([[profiles[(rid,k)]['safeguard_presence'] for k in OPS] for rid in ids])
    eligible=np.array([anns[r]['agent_instruction']=='yes' for r in ids])
    has_op=np.array([anns[r]['operation_status']=='yes' for r in ids])
    group=np.array([anns[r]['safeguard_presence'] for r in ids])
    return dict(root=root,sample=sample,annotations=anns,frame=frame,profiles=profiles,ids=ids,
      weights=np.array([float(r['design_weight']) for r in sample]),
      repos=np.array([int(frame[r]['n_repos']) for r in ids]),
      owners=np.array([int(frame[r]['n_owners']) for r in ids]),
      text_chars=np.array([int(frame[r]['text_chars']) for r in ids]),
      presence=presence,guards=guards,eligible=eligible,has_op=has_op,group=group,
      main_domain=eligible & has_op,
      determinate=eligible & has_op & np.isin(group,['present','none']))


def upgrade_plan(root=None):
    root=ROOT if root is None else root
    plan=read_json(root/'enhancements_plan.json')
    for name,digest in plan['approved_input_sha256'].items():
        if sha256_file(root/name)!=digest:raise ValueError(f'Approved input changed: {name}')
    return plan


def design_bootstrap(data,offset=0):
    plan=upgrade_plan(data['root'])
    return bootstrap_indices(data['sample'],plan['bootstrap_replicates'],plan['bootstrap_seed']+offset)
