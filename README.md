# Security-Relevant Operations and Safeguards in Reused Agent Skills

[![Reproduce](https://github.com/anthe8105/log6370e_final_project/actions/workflows/reproduce.yml/badge.svg)](https://github.com/anthe8105/log6370e_final_project/actions/workflows/reproduce.yml)

Replication package for the MSR 2027 course study. It includes cleaned data, final annotations and evidence, analysis scripts, figures, and the [final report](report/LOG6307E_Final_Project.pdf).

The study uses the official GitSkills **sample**. Its estimates describe that source frame, rather than the entire GitHub ecosystem.

## Reproduce the analysis

Python 3.11 or later is required; continuous integration runs the full pipeline with Python 3.11, 3.12 and 3.13 on Linux and macOS (`.github/workflows/reproduce.yml`). The commands below are for macOS and Linux. Git is needed to clone the repository.

```bash
git clone https://github.com/anthe8105/log6370e_final_project.git
cd log6370e_final_project
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m src.reproduce
```

If you already have a local checkout or extracted ZIP, open its root directory—the directory containing `Makefile`, `requirements.txt`, and `src/`—and start at the environment-creation step. The local directory name may differ from the clone example.

Use the same environment for installation and execution. After dependencies are installed, the analysis runs offline from the supplied cleaned inputs. No GPU, model, API key, source download, or repeated annotation is required.

A successful run passes 49 tests, verifies 17 protected input checksums, and reproduces all 23 numerical result CSVs against `results.sha256.json`. It also regenerates the two PDF plots used in the report and re-enumerates all 2^7 = 128 allocations of the seven unclear safeguard labels (`data/unclear_bounds_validation.json`) to confirm the reported RQ2 bounds are the extrema.

If a regenerated result table does not match its checksum, `src.reproduce` stops with an error, restores the shipped tables in `data/`, and saves the regenerated versions under `reproduce_mismatch/` for comparison.

Result tables are rounded to 10 significant digits before writing (`RESULT_DIGITS` in `src/common.py`). Different linear-algebra backends (Accelerate on macOS, OpenBLAS on Linux) disagree in the last floating-point bits; rounding keeps the CSVs byte-identical across platforms. All reported figures use far fewer digits. The regenerated PDF plots are visually identical but may differ byte-wise across platforms because font and renderer versions differ, so they are not checksummed. The pipeline independently recounts repository/owner presence from occurrence rows and validates the locked sample and evidence structure.

If `make` is installed, the equivalent test-and-analysis command is:

```bash
make PYTHON="$PWD/.venv/bin/python" check reproduce
```

To check the existing inputs and results without rerunning the analysis:

```bash
make PYTHON="$PWD/.venv/bin/python" verify
```

To retain PNG previews alongside the PDF plots:

```bash
.venv/bin/python -m src.reproduce --keep-previews
```

## Research questions and scope

1. What security-relevant operations are specified in AI agent skills, and what explicit safeguards accompany these operations?
2. How does cross-repository reuse differ between skills with and without explicit safeguards for their specified security-relevant operations?

The frame contains 12,785 exact-basename, hash-verified contents and 29,408 occurrences. The fixed main sample contains 200 singleton and 200 reused contents, with design weights 49.84 and 14.085. A separate 20-content pilot is excluded from estimates.

One human annotator assigned the final labels for the 400 main texts and 20 pilot texts. The annotation procedure and its limitations are documented in [annotation_provenance.md](docs/annotation_provenance.md). Independent inter-rater agreement was not measured. Semantic labels are fixed inputs to the analysis; rerunning the scripts does not assign new labels.

Labels describe prescribed operations and explicitly linked textual safeguards. Repository presence does not establish execution, adoption, safety, effectiveness, or causation.

## Repository contents

| Path | Purpose |
|---|---|
| `src/` | Acquisition, cleaning, sampling, input audits, statistical analysis, and plotting |
| `tests/` | Tests for counting, evidence consistency, sampling, statistical estimators, and plotting |
| `data/` | Cleaned CSV/JSON inputs, annotations, evidence, sample information, audit metadata, and result tables |
| `figures/` | Two generated report plots and the methodology diagram's TikZ source |
| `report/` | Final report PDF exported from Overleaf |
| `docs/` | Codebook, study protocol, data dictionary, annotation procedure, and source attribution |
| `requirements.txt` | Pinned Python dependencies |
| `config.json` | Source acquisition and primary analysis settings |
| `enhancements_plan.json` | Exploratory analysis formulas, thresholds, seeds, and input hashes |
| `source.lock.json` | Pinned source revision and archive checksums |
| `inputs.sha256.json` | Protected input checksums |
| `results.sha256.json` | Expected numerical result checksums |

No notebooks were used. The cleaned dataset is [data/cleaned_contents.csv](data/cleaned_contents.csv); repository/path occurrences are supplied separately in `data/occurrences.csv`. See the [data dictionary](docs/data_dictionary.md) for the remaining tables and field definitions.

## Results and figures

Primary tables are `data/results_rq1.csv`, `data/results_rq2.csv`, `data/results_rq2_effects.csv`, and their uncertainty/sensitivity companions. Tables with the `enhanced_` prefix cover category breadth, adjusted descriptive reuse, and conditional reuse intensity. Execution metadata and software versions are recorded in `data/run_metadata.json`.

The primary bootstrap uses seed 20261204 and 2,000 draws within the original reuse strata. Exploratory formulas and seeds are recorded in `enhancements_plan.json`. These extensions were developed after inspecting primary patterns and are not preregistered. Unclear labels remain separate from negative labels. Category breadth does not measure action-level protection, and adjusted comparisons are descriptive.

| Report figure | File |
|---|---|
| Figure 1: methodology diagram | `figures/methodology_diagram.tex` |
| Figure 2: operations and safeguards | `figures/report_rq1_operations.pdf` |
| Figure 3: conditional reuse intensity | `figures/report_rq2_intensity.pdf` |

The analysis regenerates Figures 2 and 3 from the saved result tables. Figure 1 is typeset from TikZ in the manuscript. The [report PDF](report/LOG6307E_Final_Project.pdf) is compiled separately in Overleaf; the analysis does not rebuild it or modify `report/`.

## Reproduce collection and cleaning (optional)

This step requires network access and `make`. From the repository root, using the environment created above:

```bash
make PYTHON="$PWD/.venv/bin/python" source
```

The command downloads the approximately 87 MB archive at the pinned revision, verifies its checksum, extracts SQLite, and rebuilds the cleaned frame and locked sample. Allow approximately 500 MB of additional disk space.

To reuse an existing source archive:

```bash
make PYTHON="$PWD/.venv/bin/python" source SOURCE_ARCHIVE=/absolute/path/agent_skills_sample.zip
```

Collection and cleaning do not create semantic labels. The source stage checks the rebuilt sample and inputs against their recorded references. Raw files are excluded from the repository. Source details and licensing information are in [source.lock.json](source.lock.json) and [THIRD_PARTY.md](docs/THIRD_PARTY.md).
