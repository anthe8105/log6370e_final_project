# Annotation procedure

One human annotator (R1) assigned the final labels for 400 main texts and a separate 20-text pilot using codebook 1.1.0. The annotator reported manually assessing the complete set. Labels concern the complete available source text, prescribed operations and explicitly linked safeguards. Positive decisions retain source-line evidence and linkage rationales.

`reviewer_id=R1` is the pseudonymous identifier of the human annotator. `reviewer_kind=human` identifies the annotator responsible for the final semantic labels. No independent second annotator's label set was collected, so inter-rater agreement is not estimated. No per-item annotation timestamps are available.

`data/annotations_final.csv` contains the main labels. `data/operation_profiles.csv` and `data/evidence.csv` contain operation-level labels and evidence links. `data/pilot_annotations.csv` contains the separate pilot labels and is excluded from main estimates. `data/label_provenance.json` records the annotation scope and checksums.

Negative judgments require full-text assessment. Unknowns remain distinct from absent labels. The analysis treats semantic judgments as fixed inputs. Structural validation checks sample coverage, label consistency and evidence bounds; it does not independently establish semantic correctness. A single annotator can make systematic errors, and annotation uncertainty is not included in the reported confidence intervals.
