"""Exploratory breadth of recorded safeguard links across operation categories.

This metric counts categories with at least one linked safeguard. It does not
measure the fraction of actions protected, runtime enforcement, or safety.
"""
from __future__ import annotations

from collections import Counter
from pathlib import Path

import numpy as np

from .common import OPS, read_csv, write_result_csv, write_json
from .enhancement_common import design_bootstrap, load_data, upgrade_plan


CLASSES = ("none", "some", "all")
SUMMARY_FIELDS = ["context", "operation_count", "metric", "category",
                  "unweighted_domain", "unweighted_numerator",
                  "weighted_denominator", "estimate", "ci_low", "ci_high",
                  "valid_bootstrap_replicates"]
RECORD_FIELDS = ["record_id", "stratum", "design_weight", "known_operation_count",
                 "linked_guard_category_count", "unclear_guard_category_count",
                 "unclear_operation_count", "complete_case", "breadth_class",
                 "breadth", "label_lower", "label_upper"]


def classify_breadth(presence, guards):
    """Derive per-text counts without replacing any unknown with a negative.

    Bounds assume all uncertain operation categories are present: with no
    safeguard for the lower bound, and with a safeguard for the upper bound.
    The analysis domain is restricted separately to texts with known k >= 1.
    """
    presence, guards = np.asarray(presence), np.asarray(guards)
    if presence.ndim != 2 or presence.shape != guards.shape or presence.shape[1] != len(OPS):
        raise ValueError("Expected matching N-by-four operation and safeguard arrays")
    known_yes = presence == "yes"
    k = known_yes.sum(axis=1)
    g = (known_yes & (guards == "present")).sum(axis=1)
    h = (known_yes & (guards == "unclear")).sum(axis=1)
    u = (presence == "unclear").sum(axis=1)
    complete = ((k > 0) & np.isin(presence, ["yes", "no"]).all(axis=1)
                & (~known_yes | np.isin(guards, ["present", "none"])).all(axis=1))
    breadth = np.full(len(k), np.nan)
    np.divide(g, k, out=breadth, where=complete)
    lower, upper = np.full(len(k), np.nan), np.full(len(k), np.nan)
    np.divide(g, k + u, out=lower, where=k > 0)
    np.divide(g + h + u, k + u, out=upper, where=k > 0)
    classes = np.full(len(k), "unclear", dtype="<U7")
    classes[complete & (g == 0)] = "none"
    classes[complete & (g > 0) & (g < k)] = "some"
    classes[complete & (g == k)] = "all"
    return dict(k=k, g=g, h=h, u=u, complete=complete, breadth=breadth,
                classes=classes, lower=lower, upper=upper)


def metric_summary(values, domain, weights, indices, *, context, metric,
                   category="", operation_count="", binary=False):
    """Weighted domain ratio and percentile interval from full-design draws."""
    domain = np.asarray(domain, dtype=bool)
    values, weights = np.asarray(values, dtype=float), np.asarray(weights, dtype=float)
    if not np.isfinite(values[domain]).all():
        raise ValueError("A selected metric value is not determined")
    values = np.where(domain, values, 0.)
    denominator = float(weights[domain].sum())
    estimate = float(np.dot(weights, values) / denominator) if denominator else ""
    boot_denominator = (weights * domain)[indices].sum(axis=1)
    boot_numerator = (weights * values)[indices].sum(axis=1)
    boots = np.full(len(indices), np.nan)
    np.divide(boot_numerator, boot_denominator, out=boots, where=boot_denominator > 0)
    valid = np.isfinite(boots)
    low, high = "", ""
    if valid.sum() >= max(20, .9 * len(indices)):
        low, high = (float(x) for x in np.quantile(boots[valid], [.025, .975]))
    return dict(context=context, operation_count=operation_count, metric=metric,
                category=category, unweighted_domain=int(domain.sum()),
                unweighted_numerator=int((values[domain] != 0).sum()) if binary else "",
                weighted_denominator=denominator, estimate=estimate,
                ci_low=low, ci_high=high, valid_bootstrap_replicates=int(valid.sum()))


def calculate_tables(data, indices):
    """Pure calculations; useful with isolated labeled fixtures."""
    derived = classify_breadth(data["presence"], data["guards"])
    domain = np.asarray(data["main_domain"], dtype=bool)
    if np.any(domain & (derived["k"] == 0)):
        raise ValueError("Breadth primary domain requires at least one known operation")
    complete = domain & derived["complete"]
    records = []
    for i in np.flatnonzero(domain):
        records.append(dict(record_id=data["ids"][i], stratum=data["sample"][i]["stratum"],
            design_weight=float(data["weights"][i]), known_operation_count=int(derived["k"][i]),
            linked_guard_category_count=int(derived["g"][i]), unclear_guard_category_count=int(derived["h"][i]),
            unclear_operation_count=int(derived["u"][i]), complete_case=int(complete[i]),
            breadth_class=str(derived["classes"][i]),
            breadth=float(derived["breadth"][i]) if complete[i] else "",
            label_lower=float(derived["lower"][i]), label_upper=float(derived["upper"][i])))

    def summarize(mask, context, operation_count="", include_unclear=False):
        rows = [metric_summary(derived["classes"] == group, mask, data["weights"], indices,
                 context=context, operation_count=operation_count, metric="class_share",
                 category=group, binary=True)
                for group in (*CLASSES, "unclear") if include_unclear or group != "unclear"]
        if not include_unclear:
            rows.append(metric_summary(derived["breadth"], mask, data["weights"], indices,
                 context=context, operation_count=operation_count, metric="mean_breadth"))
        return rows

    summary = summarize(complete, "complete_cases") + summarize(domain, "known_operation_texts", include_unclear=True)
    by_count = [row for k in range(1, len(OPS) + 1)
                for row in summarize(complete & (derived["k"] == k), "complete_cases_within_operation_count", k)]
    denominator = float(data["weights"][domain].sum())
    bounds = [dict(metric="weighted_mean_breadth_label_bounds", unweighted_domain=int(domain.sum()),
        unweighted_complete=int(complete.sum()), unweighted_unclear=int((domain & ~complete).sum()),
        weighted_denominator=denominator,
        lower=float(np.dot(data["weights"][domain], derived["lower"][domain]) / denominator) if denominator else "",
        upper=float(np.dot(data["weights"][domain], derived["upper"][domain]) / denominator) if denominator else "",
        interpretation="Missing-label bounds only; not confidence intervals")]
    return dict(records=records, summary=summary, by_count=by_count, bounds=bounds,
                class_counts=dict(Counter(derived["classes"][domain])),
                domain_n=int(domain.sum()), complete_n=int(complete.sum()))




def analyze_breadth(root=None):
    plan = upgrade_plan(root)
    data = load_data(root)
    indices = design_bootstrap(data)
    tables = calculate_tables(data, indices)
    out = data["root"] / "data"
    write_result_csv(out / "enhanced_breadth_records.csv", tables["records"], RECORD_FIELDS)
    write_result_csv(out / "enhanced_breadth_unclear.csv", [r for r in tables["records"] if not r["complete_case"]], RECORD_FIELDS)
    write_result_csv(out / "enhanced_breadth_summary.csv", tables["summary"], SUMMARY_FIELDS)
    write_result_csv(out / "enhanced_breadth_by_operation_count.csv", tables["by_count"], SUMMARY_FIELDS)
    write_result_csv(out / "enhanced_breadth_mean_label_bounds.csv", tables["bounds"], list(tables["bounds"][0]))
    metadata = dict(status=plan["status"], plan_version=plan["version"],
        approved_input_sha256=plan["approved_input_sha256"],
        metric=plan["breadth"]["metric"],
        primary_domain_n=tables["domain_n"], complete_case_n=tables["complete_n"],
        class_counts=tables["class_counts"], bootstrap_replicates=len(indices),
        bootstrap_seed=plan["bootstrap_seed"], resampling_domain_n=len(data["ids"]),
        complete_case_rule="All four operation presences known; each present operation has determinate binary safeguard status",
        complete_case_classes="none: g=0; some: 0<g<k; all: g=k. All means all specified categories, not all actions.",
        label_bound_formula="Per text: lower=g/(k+u), upper=(g+h+u)/(k+u); k=known operations, g=guard-positive, h=guard-unclear, u=operation-unclear",
        label_bound_scope="Weighted mean bounds across eligible texts with at least one known operation; no interval or global missing-eligibility claim",
        interval_scope="Approximate 95% percentile stratified bootstrap conditional on frame and fixed labels; resample original 400 then restrict domain; no finite-population correction or annotation-error coverage",
        interval_rule="Report finite-replicate count; suppress interval below max(20,90% of requested draws)",
        limitations=["Post-hoc exploratory extension; baseline results were already inspected.",
            "At least one recorded link per category does not establish completeness of safeguard coding or action-level protection.",
            "Complete cases can differ systematically from texts with unclear labels.",
            "Within-count cells may have sparse support; inspect n and valid bootstrap replicates."])
    write_json(out / "enhanced_breadth_metadata.json", metadata)
    upgrade_plan(data["root"])
    print(f'Computed exploratory breadth: {tables["domain_n"]} known-operation texts; '
          f'{tables["complete_n"]} complete; classes {tables["class_counts"]}.')
    return tables


if __name__ == "__main__":
    analyze_breadth()
