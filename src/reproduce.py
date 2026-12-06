"""Reproduce the numerical results and figures from the supplied cleaned inputs.

Run ``python -m src.reproduce`` or ``make reproduce``. No source download,
annotation service, GPU, API key or model inference is required.
"""
import argparse
from .common import ROOT, read_json, sha256_file
from .audit_derived import audit
from . import analyze, breadth_analysis, adjusted_analysis, intensity_analysis
from .plot import generate as plot_figures


GENERATED_FIGURES = ['report_rq1_operations', 'report_rq2_intensity']


def verify_results(root=ROOT):
    expected=read_json(root/'results.sha256.json')['sha256']
    changed=[p for p,h in expected.items() if not (root/p).is_file() or sha256_file(root/p)!=h]
    if changed:raise ValueError('Results do not match the supplied reference: '+', '.join(changed))
    print(f'PASS: all {len(expected)} numerical result CSVs reproduce byte-for-byte.')
    return len(expected)


def run(keep_previews=False):
    audit()
    # Extensions read the frozen primary comparison; order is consequential.
    analyze.analyze()
    breadth_analysis.analyze_breadth()
    adjusted_analysis.analyze()
    intensity_analysis.run()
    plot_figures()
    verify_results()
    if not keep_previews:
        for name in GENERATED_FIGURES:
            (ROOT/f'figures/{name}.png').unlink(missing_ok=True)
    print('Finished. Result tables: data/. Vector figures: figures/.')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--keep-previews',action='store_true',help='Also retain generated PNG inspection copies')
    run(parser.parse_args().keep_previews)
