# Data dictionary and input/output contract

All CSVs are UTF-8 with header rows. Empty cells represent missing/not-applicable numerical values where documented, never a silent zero. Final label states use explicit strings.

## Core inputs

| File | Unit and key | Important fields |
|---|---|---|
| `cleaned_contents.csv` | One exact content, `record_id`/`file_sha` | `n_repos`, `n_owners`, `n_occurrences`, text character/line counts, front-matter status, representative attribution, hash status |
| `occurrences.csv` | One normalized repository/path instance | content identity, repository, owner, path, location and metadata flags |
| `sample.csv` | One locked main content | stratum, population/sample size, inclusion probability, design weight, deterministic rank |
| `pilot.csv` | One separate pilot content | ID, source hash, text length; excluded from main estimates |
| `pilot_annotations.csv` | One finalized pilot summary | Original 20 approved label rows; preserved separately and excluded from statistical estimates |
| `annotations_final.csv` | One main content | human annotator, codebook version, eligibility, operation status, safeguard presence, force and notes |
| `operation_profiles.csv` | One content × O1/O2/O3/O4 | presence, operation evidence span, safeguard presence/force and recorded family states |
| `evidence.csv` | One counted operation–safeguard link | family, force, operation and safeguard source-line spans, rationale |
| `exclusions.csv` | One mechanical exclusion | stage, hash/repository/path and reason |
| `source_audit.json`, `cleaning_flow.csv` | Source/counting audit | raw and retained counts, missingness treatment and filename exclusions |

`sample.lock.json` fixes the frame hash and exact main/pilot IDs. `label_provenance.json` describes the single-human annotation procedure and its scope. `reviewer_kind` identifies the annotator responsible for the final labels. `inputs.sha256.json` protects the analysis inputs; it must not be regenerated merely to bypass a failed audit.

## Label states

- Eligibility and operation presence: `yes`, `no`, `unclear`; operation `not_applicable` for unassessed/ineligible instructions.
- Binary safeguard presence: `present`, `none`, `unclear`, `not_applicable`.
- Force: `required_any`, `advisory_only`, `none`, `unclear`, `not_applicable`.
- Family states: `present`, `absent`, `unclear`, `not_applicable`; multiple families can be recorded.
- Evidence line numbers are one-based inclusive spans in the complete original text, checked against `text_lines`.

## Generated results

Primary result files start with `results_rq1`/`results_rq2`, plus `recorded_safeguard_families.csv` and `unclear_sensitivity.csv`. Exploratory files start with `enhanced_breadth_`, `enhanced_adjusted_` or `enhanced_intensity_`. They contain unweighted domain counts, weighted denominators, estimates, CI endpoints and valid-bootstrap counts where applicable. Probability effects are stored on the 0–1 scale; multiply by 100 for percentage points. Conditional intensity uses distinct-repository counts including the first repository. `unclear_bounds_validation.json` records the exhaustive check of `unclear_sensitivity.csv`: the number of enumerated present/none allocations of the unclear safeguard labels and the resulting minimum and maximum risk differences.

The complete output set and byte-level reference are in `results.sha256.json`. Figures are derived from saved tables. The final report is compiled separately in Overleaf using these saved estimates. Statistical reproduction does not generate or modify the report PDF or the semantic labels.
