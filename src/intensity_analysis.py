"""Exploratory two-stage exact-content reuse summaries from approved labels.

Run with ``python -m src.intensity_analysis``. These are descriptive domain
estimates, not a fitted hurdle/count model or evidence of skill execution.
"""
from __future__ import annotations

import math
import numpy as np

from .analyze import boot_ratios, finite, interval, weighted_quantile as shared_weighted_quantile, weighted_ratio
from .common import read_csv, read_json, sha256_file, write_result_csv, write_json
from .enhancement_common import design_bootstrap, load_data, upgrade_plan

GROUPS = ("present", "none")
QUANTILES = {"q1": .25, "median": .5, "q3": .75}
SCENARIOS = ("full_primary", "remove_present_largest", "remove_none_largest", "remove_both_largest")


def intensity_weighted_quantile(values, weights, q):
    """Avoid cumulative-weight roundoff at equal-weight inverse-CDF boundaries.

    Reused-only observations have one original stratum weight. Their quantile
    is exactly the ceil(q*n)-th order statistic, even in bootstrap draws.
    Unequal-weight inputs retain the established shared weighted estimator.
    """
    if not 0 <= q <= 1:
        raise ValueError("Quantile probability must lie in [0, 1]")
    if not len(values) or weights.sum() == 0:
        return float("nan")
    if np.all(weights == weights[0]):
        index = max(0, min(len(values) - 1, math.ceil(q * len(values)) - 1))
        return float(np.sort(values, kind="stable")[index])
    return shared_weighted_quantile(values, weights, q)


def conditional_statistics(values, weights, domain):
    """Weighted inverse-CDF quartiles and mean; maximum is descriptive only."""
    x, w = values[domain], weights[domain]
    return {
        **{name: intensity_weighted_quantile(x, w, q) for name, q in QUANTILES.items()},
        "mean": weighted_ratio(values, domain, weights),
        "maximum": float(x.max()) if len(x) else float("nan"),
    }


def conditional_bootstrap(values, weights, domain, indices):
    """Apply a domain after resampling the original design, never resample it alone."""
    result = {name: np.full(len(indices), np.nan) for name in (*QUANTILES, "mean")}
    result["mean"] = boot_ratios(values, domain, weights, indices)
    for b, draw in enumerate(indices):
        selected = draw[domain[draw]]
        for name, q in QUANTILES.items():
            result[name][b] = intensity_weighted_quantile(values[selected], weights[selected], q)
    return result


def largest_ids(data):
    """One fixed observed maximum per group; ties use lexicographically first ID."""
    selected = {}
    for group in GROUPS:
        mask = data["determinate"] & (data["group"] == group) & (data["repos"] >= 2)
        candidates = np.flatnonzero(mask)
        if not len(candidates):
            selected[group] = None
            continue
        maximum = data["repos"][candidates].max()
        selected[group] = min(
            (int(i) for i in candidates if data["repos"][i] == maximum),
            key=lambda i: data["ids"][i],
        )
    return selected


def preserve_baseline_intervals(tables, baseline_groups, baseline_effects):
    """Keep frozen primary intervals while preserving extension point estimates."""
    groups = {r["group"]: r for r in baseline_groups if r["context"] == "main"}
    effect = next(r for r in baseline_effects
                  if r["context"] == "main" and r["contrast"] == "present_minus_none")
    targets = [(r, groups[r["group"]], "reused_probability")
               for r in tables["thresholds"]
               if r["context"] == "stage1_determinate" and r["threshold"] == 2]
    targets += [(r, effect, "risk_difference") for r in tables["effects"]
                if r["context"] == "stage1_determinate" and r["threshold"] == 2]
    for target, source, estimate_field in targets:
        if not np.isclose(target["estimate"], float(source[estimate_field]), rtol=0, atol=1e-9):
            raise ValueError("Stage-1 reuse estimate differs from the frozen baseline")
        for field in ("ci_low", "ci_high"):
            target[field] = float(source[field]) if source[field] != "" else ""
        target["valid_bootstrap_replicates"] = int(source["valid_bootstrap_replicates"])


def compute(data, indices, thresholds=(2, 5, 10)):
    """Derive tables using paired replicates drawn from all original sample rows."""
    weights, repos = data["weights"], data["repos"]
    indices = np.asarray(indices)
    if indices.ndim != 2 or indices.shape[1] != len(data["ids"]):
        raise ValueError("Bootstrap draws must retain the original full-sample size")
    domain = data["determinate"]
    masks = {g: domain & (data["group"] == g) for g in GROUPS}
    reused = {g: masks[g] & (repos >= 2) for g in GROUPS}
    tables = {name: [] for name in ("thresholds", "conditional", "effects", "ccdf", "influence")}

    # Stage 1 is the original reuse probability at threshold 2. Fixed higher
    # thresholds describe its tail; stage 2 thresholds are conditional on reuse.
    for context, domains in (("stage1_determinate", masks), ("stage2_reused", reused)):
        for threshold in thresholds:
            draws = {}
            estimates = {}
            for group in GROUPS:
                mask = domains[group]
                value = repos >= threshold
                estimates[group] = weighted_ratio(value, mask, weights)
                draws[group] = boot_ratios(value, mask, weights, indices)
                low, high, valid = interval(draws[group])
                tables["thresholds"].append(dict(
                    context=context, threshold=int(threshold), group=group,
                    unweighted_n=int(mask.sum()), unweighted_at_or_above=int((mask & value).sum()),
                    weighted_denominator=float(weights[mask].sum()),
                    estimate=finite(estimates[group]), ci_low=low, ci_high=high,
                    valid_bootstrap_replicates=valid,
                ))
            low, high, valid = interval(draws["present"] - draws["none"])
            tables["effects"].append(dict(
                context=context, metric="probability_difference", threshold=int(threshold),
                contrast="present_minus_none", estimate=finite(estimates["present"] - estimates["none"]),
                ci_low=low, ci_high=high, valid_bootstrap_replicates=valid,
                units="probability (multiply by 100 for percentage points)",
            ))

    full_draws, full_stats = {}, {}
    for group in GROUPS:
        mask = reused[group]
        stats = full_stats[group] = conditional_statistics(repos, weights, mask)
        raw_stats = conditional_statistics(repos, np.ones(len(repos)), mask)
        draws = full_draws[group] = conditional_bootstrap(repos, weights, mask, indices)
        for metric, estimate in stats.items():
            low, high, valid = interval(draws[metric]) if metric in draws else ("", "", 0)
            tables["conditional"].append(dict(
                context="stage2_reused", group=group, metric=metric,
                unweighted_n=int(mask.sum()), weighted_denominator=float(weights[mask].sum()),
                estimate=finite(estimate), raw_estimate=finite(raw_stats[metric]),
                ci_low=low, ci_high=high, valid_bootstrap_replicates=valid,
                units="distinct repositories including first observed repository",
            ))
    for metric in ("mean", "median"):
        low, high, valid = interval(full_draws["present"][metric] - full_draws["none"][metric])
        tables["effects"].append(dict(
            context="stage2_reused", metric=f"{metric}_difference", threshold="",
            contrast="present_minus_none", estimate=finite(full_stats["present"][metric] - full_stats["none"][metric]),
            ci_low=low, ci_high=high, valid_bootstrap_replicates=valid,
            units="distinct repositories",
        ))

    maximum = int(repos[domain & (repos >= 2)].max()) if np.any(domain & (repos >= 2)) else 1
    for group in GROUPS:
        mask = reused[group]
        for threshold in range(2, maximum + 1):
            low, high, valid = interval(boot_ratios(repos >= threshold, mask, weights, indices))
            tables["ccdf"].append(dict(
                group=group, n_repos=threshold, unweighted_n=int(mask.sum()),
                unweighted_at_or_above=int((mask & (repos >= threshold)).sum()),
                weighted_ccdf=finite(weighted_ratio(repos >= threshold, mask, weights)),
                ci_low=low, ci_high=high, valid_bootstrap_replicates=valid,
            ))

    largest = largest_ids(data)
    for scenario in SCENARIOS:
        dropped_groups = [g for g in GROUPS if scenario in (f"remove_{g}_largest", "remove_both_largest")]
        removed = [largest[g] for g in dropped_groups if largest[g] is not None]
        keep = np.ones(len(repos), dtype=bool)
        keep[removed] = False
        row = dict(scenario=scenario, primary=int(scenario == "full_primary"),
                   removed_record_ids=";".join(data["ids"][i] for i in removed),
                   removed_repository_counts=";".join(str(repos[i]) for i in removed))
        means = {}
        for group in GROUPS:
            mask = reused[group] & keep
            stats = conditional_statistics(repos, weights, mask)
            row[f"{group}_n"] = int(mask.sum())
            row.update({f"{group}_{name}": finite(value) for name, value in stats.items()})
            means[group] = boot_ratios(repos, mask, weights, indices)
        low, high, valid = interval(means["present"] - means["none"])
        row.update(mean_difference=finite(row["present_mean"] - row["none_mean"])
                   if row["present_mean"] != "" and row["none_mean"] != "" else "",
                   mean_difference_ci_low=low, mean_difference_ci_high=high,
                   valid_bootstrap_replicates=valid)
        tables["influence"].append(row)
    return tables




def run(root=None):
    plan = upgrade_plan(root)
    data = load_data(root)
    indices = design_bootstrap(data)
    tables = compute(data, indices, plan["intensity"]["thresholds"])
    baseline_paths = ["data/results_rq2.csv", "data/results_rq2_effects.csv", "data/analysis_metadata.json"]
    preserve_baseline_intervals(tables, read_csv(data["root"] / baseline_paths[0]),
                               read_csv(data["root"] / baseline_paths[1]))
    baseline_metadata = read_json(data["root"] / baseline_paths[2])
    for name, rows in tables.items():
        write_result_csv(data["root"] / f"data/enhanced_intensity_{name}.csv", rows, list(rows[0]))
    largest = largest_ids(data)
    metadata = dict(
        status="post_hoc_exploratory_descriptive_extension", stages=[
            "Stage 1: probability of n_repos >= 2 among determinate eligible operation-bearing contents",
            "Stage 2: repository-count distribution conditional on n_repos >= 2 in that same domain"],
        original_sample_n=len(data["ids"]), determinate_n=int(data["determinate"].sum()),
        excluded_from_determinate_n=int((~data["determinate"]).sum()),
        original_strata={h: sum(r["stratum"] == h for r in data["sample"])
                         for h in sorted({r["stratum"] for r in data["sample"]})},
        group_n={g: int((data["determinate"] & (data["group"] == g)).sum()) for g in GROUPS},
        reused_group_n={g: int((data["determinate"] & (data["group"] == g) & (data["repos"] >= 2)).sum()) for g in GROUPS},
        thresholds=plan["intensity"]["thresholds"], bootstrap_replicates=len(indices),
        bootstrap_seed=plan["bootstrap_seed"], bootstrap_method="Resample all original 400 rows within the two original reuse strata; apply domain/group/conditional filters within each draw; use original design weights and paired differences.",
        bootstrap_seed_scope="Extension intervals only; stage1_determinate threshold 2 group and difference intervals retain the frozen baseline sources below.",
        primary_interval_source=dict(group_intervals=baseline_paths[0], difference_interval=baseline_paths[1],
            context="main", bootstrap_seed=baseline_metadata["seed"],
            bootstrap_replicates=baseline_metadata["bootstrap_replicates"],
            source_sha256={p: sha256_file(data["root"] / p) for p in baseline_paths},
            note="Only interval endpoints and valid-replicate counts are copied; independently recomputed point estimates must match the baseline."),
        interval_method="95% percentile, conditional on frame and fixed approved labels; no finite-population correction or annotation-error coverage. CCDF bands are pointwise, not simultaneous.",
        quantile_definition="Inverse CDF without interpolation. Equal weights use exact order statistic index max(0, ceil(q*n)-1), avoiding cumulative-weight roundoff; unequal weights retain the shared weighted estimator. This correction is local to the intensity extension; baseline/shared code remains unchanged.",
        conditional_weight_note="The observed reused-only subset lies entirely in the reused sampling stratum, so original weights are equal there; weighted conditional point estimates equal raw inverse-CDF quantiles and arithmetic means.",
        influence_method="Primary retains all observations. Diagnostics delete one fixed observed maximum per named group (lexicographically first ID if tied), including all its bootstrap copies; both original strata are still resampled. These are influence checks, not corrected estimates or a preferred model.",
        largest_records={g: dict(record_id=data["ids"][i], n_repos=int(data["repos"][i]),
            share_of_conditional_repository_sum=float(data["repos"][i] / data["repos"][data["determinate"] & (data["group"] == g) & (data["repos"] >= 2)].sum()))
            for g, i in largest.items() if i is not None},
        scope="Exact-content presence across distinct normalized repositories, including the first; descriptive association, not execution, safety, effectiveness, copying direction or causation. Two stages are separate descriptive estimands, not a fitted hurdle/count model.",
        registration_context=plan["registration_context"], approved_input_sha256=plan["approved_input_sha256"],
    )
    write_json(data["root"] / "data/enhanced_intensity_metadata.json", metadata)
    upgrade_plan(data["root"])
    print(f"Computed intensity extension: {metadata['determinate_n']} determinate contents, {len(indices)} full-design bootstrap replicates.")
    return tables, metadata


if __name__ == "__main__":
    run()
