# Security-Relevant Operations and Safeguards in Reused Agent Skills

Replication package for the MSR 2027 course study. It contains the cleaned dataset, finalized labels and evidence, analysis code and vector figures. Add the final report PDF exported from Overleaf to `report/` before submission. The official GitSkills **sample** is used; this study does not analyze the entire GitHub ecosystem.

## Reproduce the analysis

Python 3.11+ and `make` are required. The pinned dependencies were tested with Python 3.12.

```bash
cd msr-safeguards
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
make PYTHON="$PWD/.venv/bin/python" check reproduce
```

After installing dependencies, analysis runs offline. No GPU, model, API key, source download or repeated annotation is required. Without `make`, run `.venv/bin/python -m unittest discover -s tests -v` followed by `.venv/bin/python -m src.reproduce`. All commands must use the Python environment where the dependencies were installed.

The reproduction command checks input checksums, independently rebuilds repository/owner counts from occurrence rows, verifies deterministic sampling and evidence consistency, computes the primary results, runs exploratory extensions, and generates every plotted PDF. It then compares all numerical result CSVs with `results.sha256.json`. Python scripts are documented in their module/function docstrings. `make audit` checks inputs only; `make verify` checks both inputs and supplied result hashes. Optional PNG previews can be kept with `python -m src.reproduce --keep-previews`.

## Research questions and scope

1. What security-relevant operations are specified in AI agent skills, and what explicit safeguards accompany these operations?
2. How does cross-repository reuse differ between skills with and without explicit safeguards for their specified security-relevant operations?

The frame contains 12,785 exact-basename, hash-verified contents and 29,408 occurrences. The locked main sample has 200 singleton and 200 reused contents, with weights 49.84 and 14.085. A separate 20-content pilot is excluded from estimates. Labels describe prescribed operations and explicit textual safeguard links. Repository presence does not prove execution, adoption, safety, effectiveness or causation.

One human annotator assigned the final labels for the 400 main texts and 20 separate pilot texts. `reviewer_kind=human` identifies that annotator; see `docs/annotation_provenance.md` for the procedure and limitations. No independent inter-rater agreement was measured. Semantic labels are fixed research inputs.

## Repository contents

| Path | Purpose |
|---|---|
| `src/` | Acquisition, cleaning, sampling, input audit, statistics and plotting scripts |
| `tests/` | Isolated counting, evidence, design and statistical failure tests |
| `data/` | Cleaned CSV/JSON inputs, source audit, sample, final labels/evidence and reproducible result tables |
| `figures/` | Generated vector PDF plots and native `methodology_diagram.tex` TikZ source |
| `report/` | Final report PDF exported from Overleaf; add `main.pdf` before submission |
| `docs/` | Final codebook, study protocol, data dictionary, provenance and source attribution |
| `config.json` | Pinned acquisition and primary analysis settings |
| `enhancements_plan.json` | Fixed exploratory formulas, thresholds, seeds and original input hashes |
| `inputs.sha256.json` | Input integrity checks |
| `results.sha256.json` | Expected numerical result CSV checksums |

No notebooks were used. All inputs needed for the offline analysis are included in `data/`.

## Outputs and interpretation

Primary tables are `data/results_rq1.csv`, `results_rq2.csv`, `results_rq2_effects.csv` and their uncertainty/sensitivity companions. Exploratory tables have the `enhanced_` prefix and cover category breadth, adjusted descriptive reuse and conditional reuse intensity. `data/run_metadata.json` records executed stages and software versions.

Primary bootstrap seed: 20261204; 2,000 draws within the original reuse strata. Exploratory seeds and formulas are recorded in `enhancements_plan.json` and output metadata. These extensions were developed after inspecting primary patterns and are not preregistered. Unclear labels are retained rather than treated as absent. Category breadth is not action-level protection. The adjustment is descriptive, and the full-data result remains primary in maximum-deletion diagnostics.

All figures used in the report are in `figures/`: Figure 1 is drawn by TikZ from `methodology_diagram.tex`; Figures 2 and 3 use `report_rq1_operations.pdf` and `report_rq2_intensity.pdf`.

## Reproduce collection and cleaning (optional)

```bash
make source
```

This downloads the approximately 87 MB archive at the pinned revision, verifies its git-blob checksum, extracts SQLite, and rebuilds the cleaned frame and locked sample. Allow about 500 MB of additional disk space and network access. A verified existing download can be used instead:

```bash
make source SOURCE_ARCHIVE=/absolute/path/agent_skills_sample.zip
```

This stage does not create or change semantic labels. It refuses changed sample IDs or input hashes. Raw files are excluded from the submission archive. Source acquisition is separate from the offline analysis path; see `source.lock.json` and `docs/THIRD_PARTY.md`.

## Final report

Save the final PDF exported from Overleaf as `report/main.pdf`. The analysis pipeline only generates data tables and plots; it leaves this directory untouched. Include the accessible GitHub repository URL in the report's Methodology section.
