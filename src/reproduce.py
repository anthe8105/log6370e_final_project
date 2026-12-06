"""Reproduce the numerical results and figures from the supplied cleaned inputs.

Run ``python -m src.reproduce`` or ``make reproduce``. No source download,
annotation service, GPU, API key or model inference is required.
"""
import argparse
import shutil
from .common import ROOT, read_json, sha256_file
from .audit_derived import audit
from . import analyze, breadth_analysis, adjusted_analysis, intensity_analysis
from .plot import generate as plot_figures


GENERATED_FIGURES = ['report_rq1_operations', 'report_rq2_intensity']


MISMATCH_DIR = 'reproduce_mismatch'


def expected_results(root=ROOT):
    return read_json(root/'results.sha256.json')['sha256']


def changed_results(root=ROOT):
    return [p for p,h in expected_results(root).items() if not (root/p).is_file() or sha256_file(root/p)!=h]


def verify_results(root=ROOT):
    expected=expected_results(root)
    changed=changed_results(root)
    if changed:raise ValueError('Results do not match the supplied reference: '+', '.join(changed))
    print(f'PASS: all {len(expected)} numerical result CSVs reproduce byte-for-byte.')
    return len(expected)


def snapshot_results(root=ROOT):
    """Keep the shipped result tables in memory before the analysis overwrites them."""
    return {p:(root/p).read_bytes() for p in expected_results(root) if (root/p).is_file()}


def restore_results(snapshot,changed,root=ROOT):
    """Move mismatching regenerated tables aside and put the shipped versions back."""
    keep=root/MISMATCH_DIR
    shutil.rmtree(keep,ignore_errors=True)
    for p in changed:
        target=root/p
        if target.is_file():
            (keep/p).parent.mkdir(parents=True,exist_ok=True)
            (keep/p).write_bytes(target.read_bytes())
        if p in snapshot:target.write_bytes(snapshot[p])
    return keep


def run(keep_previews=False,root=ROOT):
    audit()
    snapshot=snapshot_results(root)
    # Extensions read the frozen primary comparison; order is consequential.
    analyze.analyze()
    breadth_analysis.analyze_breadth()
    adjusted_analysis.analyze()
    intensity_analysis.run()
    plot_figures()
    changed=changed_results(root)
    if changed:
        keep=restore_results(snapshot,changed,root)
        raise SystemExit('FAIL: results do not match the supplied reference: '+', '.join(changed)+
                         f'. The shipped tables were restored; regenerated versions are in {keep.relative_to(root)}/ for comparison.')
    verify_results(root)
    if not keep_previews:
        for name in GENERATED_FIGURES:
            (ROOT/f'figures/{name}.png').unlink(missing_ok=True)
    print('Finished. Result tables: data/. Vector figures: figures/.')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--keep-previews',action='store_true',help='Also retain generated PNG inspection copies')
    run(parser.parse_args().keep_previews)
