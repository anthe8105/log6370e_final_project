# Study protocol

## Population and source

Use the pinned official GitSkills sample in `source.lock.json`. Retain exact case-sensitive `SKILL.md` basenames; normalize repository identity and deduplicate occurrence keys; exclude conflicts and nonempty-text hash mismatches. Recompute git blob hashes. Non-representative null-text rows still contribute reuse counts, and malformed front matter alone is not excluded. Owner identity comes from the repository namespace.

One content hash is one semantic observation. Count distinct repositories `r_c` and owners `u_c`, including the first occurrence. Exact-content reuse is `r_c >= 2`, not path count. Companion files, copying direction, runtime enforcement and near-duplicate similarity are outside scope.

## Sample and labels

Draw 200 singleton and 200 reused contents without replacement using seed 20261203 and deterministic hash ranks. Lock the main IDs first, then select 20 separate length-diverse pilot texts. Stratum populations are 9,968 and 2,817; design weights are 49.84 and 14.085. The sample is never expanded or replaced after viewing results.

The final codebook defines O1 execution, O2 service/network interaction, O3 credentials and O4 persistent changes. Positive safeguards need action linkage, source lines, family and required/advisory force. See `codebook.md`, `data_dictionary.md` and `annotation_provenance.md`. No-operation, absent-safeguard and unclear states are distinct. One human annotator assigned the final labels for the main and pilot texts. The package contains a single annotation set; independent paired ratings are unavailable.

## Primary analysis

Estimate prevalence with weighted domain ratios, `sum(w * indicator(domain) * label) / sum(w * indicator(domain))`. Denominators exclude genuinely unresolved category states without reclassifying them as negative. RQ1 describes operations and conditional linked safeguards. RQ2 restricts to eligible, operation-bearing, determinate safeguard labels, comparing any explicit safeguard against none.

The primary RQ2 effect is the difference in weighted probabilities of `r_c >= 2`, present minus none. Use 2,000 bootstrap draws of all 400 sample rows within the two original strata, applying domain filters after each draw and pairing group contrasts. Seed is 20261204. Report percentile 95% CIs, group counts, median/IQR and distributions. Do not resample occurrence rows or treat design weights as independent replicated observations.

Cross-owner reuse, O1-only and O1-linked contrasts, force groups and unclear-label bounds supplement the primary comparison. Label-allocation bounds describe fixed observed-data scenarios; they are not confidence intervals. CIs are conditional on this source frame and fixed labels, omit annotation error, and use no finite-population correction.

## Exploratory extensions

`enhancements_plan.json` retains the fact that baseline patterns were inspected before these extensions. They are post hoc, not preregistered. Category breadth is the fraction of specified operation categories with at least one linked safeguard; it is not action coverage or safety. Complete-case and unknown-label-bound domains are reported separately.

The adjusted logistic model uses any-safeguard presence, standardized log(1+characters) and O1–O4. Fit with normalized design weights, refit in each original-stratum bootstrap draw, and standardize over the same weighted complete-case covariates. Formula and failure rules are fixed; no silent regularization or causal interpretation is used.

Reuse intensity separates any reuse from the distribution conditional on reuse, reports every fixed threshold 2/5/10 and preserves the full-data result. Fixed-maximum deletion checks demonstrate influence rather than justify selective exclusion. Sparse groups and broad intervals are reported as limitations, not equivalence.
