"""Design-weighted RQ estimates from complete, finalized annotations only."""
from __future__ import annotations

from collections import Counter
import itertools
import platform
import numpy as np

from .common import ROOT, OPS, SGS, RESULT_DIGITS, config, manifest_update, read_csv, sha256_file, write_result_csv, write_json

# Largest number of unclear labels enumerated exhaustively (2**16 allocations).
MAX_ENUMERATED_UNCLEAR = 16


def weighted_ratio(values, domain, weights):
    denominator = weights[domain].sum()
    return float(np.sum(weights[domain] * values[domain]) / denominator) if denominator else float("nan")


def weighted_quantile(values, weights, q):
    if not len(values) or weights.sum() == 0:
        return float("nan")
    order = np.argsort(values, kind="stable")
    return float(values[order][np.searchsorted(np.cumsum(weights[order]), q * weights.sum(), side="left")])


def bootstrap_indices(sample, repeats, seed):
    """Stratified bootstrap, leaving a fully enumerated stratum unchanged."""
    rng = np.random.default_rng(seed)
    parts = []
    for h in sorted({r["stratum"] for r in sample}):
        ids = np.array([i for i, r in enumerate(sample) if r["stratum"] == h])
        N = int(sample[int(ids[0])]["population_size"])
        parts.append(np.tile(ids, (repeats, 1)) if N == len(ids) else rng.choice(ids, size=(repeats, len(ids)), replace=True))
    return np.concatenate(parts, axis=1)


def boot_ratios(values, domain, weights, indices):
    numerator = (weights * domain * values)[indices].sum(axis=1)
    denominator = (weights * domain)[indices].sum(axis=1)
    result = np.full(len(indices), np.nan)
    np.divide(numerator, denominator, out=result, where=denominator > 0)
    return result


def interval(values):
    valid = np.isfinite(values)
    if valid.sum() < max(20, .9 * len(values)):
        return "", "", int(valid.sum())
    lo, hi = np.quantile(values[valid], [.025, .975])
    return float(lo), float(hi), int(valid.sum())


def finite(value):
    return value if isinstance(value, str) or np.isfinite(value) else ""


def group_difference(outcome, domain, labels, weights):
    """Weighted outcome probability for present minus none."""
    return weighted_ratio(outcome, domain & (labels == "present"), weights) - weighted_ratio(outcome, domain & (labels == "none"), weights)


def outcome_aligned_labels(guard, domain, outcome, minimum):
    """Assign unclear labels so the present-minus-none difference is smallest or largest."""
    uncertain = domain & (guard == "unclear")
    changed = guard.astype(object).copy()
    changed[uncertain & outcome] = "none" if minimum else "present"
    changed[uncertain & ~outcome] = "present" if minimum else "none"
    return changed


def enumerate_unclear_allocations(guard, domain, outcome, weights):
    """Differences for every present/none allocation of the unclear labels in ``domain``."""
    uncertain = np.flatnonzero(domain & (guard == "unclear"))
    if len(uncertain) > MAX_ENUMERATED_UNCLEAR:
        raise ValueError(f"Too many unclear labels to enumerate: {len(uncertain)}")
    differences = []
    for allocation in itertools.product(("present", "none"), repeat=len(uncertain)):
        changed = guard.astype(object).copy()
        changed[uncertain] = allocation
        differences.append(group_difference(outcome, domain, changed, weights))
    return np.array(differences)


def validate_unclear_bounds(guard, domain, outcome, weights, tolerance=1e-9):
    """Check the outcome-aligned extrema against an exhaustive enumeration."""
    differences = enumerate_unclear_allocations(guard, domain, outcome, weights)
    aligned = {key: group_difference(outcome, domain, outcome_aligned_labels(guard, domain, outcome, key == "minimum"), weights) for key in ("minimum", "maximum")}
    observed = {"minimum": float(differences.min()), "maximum": float(differences.max())}
    if any(abs(observed[k] - aligned[k]) > tolerance for k in observed):
        raise ValueError(f"Outcome-aligned bounds {aligned} differ from enumerated extrema {observed}")
    digits = lambda value: float(f"{value:.{RESULT_DIGITS}g}")
    return dict(unclear_records=int((domain & (guard == "unclear")).sum()), assignments_enumerated=len(differences), extrema_verified=True, minimum_risk_difference=digits(observed["minimum"]), maximum_risk_difference=digits(observed["maximum"]))


def analyze():
    final_path = ROOT / "data/annotations_final.csv"
    if not final_path.exists():
        raise ValueError("Final annotation inputs are missing. Restore the versioned input files before running analysis.")
    sample = read_csv(ROOT / "data/sample.csv")
    final_rows = read_csv(final_path)
    final = {r["record_id"]: r for r in final_rows}
    frame = {r["record_id"]: r for r in read_csv(ROOT / "data/cleaned_contents.csv")}
    op_rows = read_csv(ROOT / "data/operation_profiles.csv")
    op = {(r["record_id"], r["operation_code"]): r for r in op_rows}
    if len(final_rows) != len(final) or len(op_rows) != len(op) or set(final) != {r["record_id"] for r in sample} or len(op) != len(sample) * 4:
        raise ValueError("Final annotations must cover exactly the locked main sample, with four operation rows each")
    if len({r["codebook_version"] for r in final.values()}) != 1:
        raise ValueError("Main results require one frozen codebook version")
    ids = [r["record_id"] for r in sample]
    weights = np.array([float(r["design_weight"]) for r in sample])
    repos = np.array([int(frame[r]["n_repos"]) for r in ids])
    owners = np.array([int(frame[r]["n_owners"]) for r in ids])
    eligible = np.array([final[r]["agent_instruction"] == "yes" for r in ids])
    has_op = np.array([final[r]["operation_status"] == "yes" for r in ids])
    guard = np.array([final[r]["safeguard_presence"] for r in ids])
    operation_status = np.array([final[r]["operation_status"] for r in ids])
    main_domain = eligible & has_op
    indices = bootstrap_indices(sample, config()["bootstrap_replicates"], config()["seed"] + 1)
    rq1 = []

    def add_metric(metric, operation, category, values, domain, unknown):
        values = np.array(values, dtype=float)
        domain = np.asarray(domain, dtype=bool)
        boot = boot_ratios(values, domain, weights, indices)
        low, high, valid = interval(boot)
        rq1.append(dict(metric=metric, operation=operation, category=category, unweighted_n=int(domain.sum()), unweighted_positive=int((values.astype(bool) & domain).sum()), weighted_denominator=float(weights[domain].sum()), estimate=finite(weighted_ratio(values, domain, weights)), ci_low=low, ci_high=high, unweighted_unknown=int(np.asarray(unknown, dtype=bool).sum()), valid_bootstrap_replicates=valid))

    for code in OPS:
        presence = np.array([op[(r, code)]["operation_presence"] for r in ids])
        guards = np.array([op[(r, code)]["safeguard_presence"] for r in ids])
        forces = np.array([op[(r, code)]["force_profile"] for r in ids])
        known_op = eligible & np.isin(presence, ["yes", "no"])
        add_metric("operation_prevalence", code, "specified", presence == "yes", known_op, eligible & (presence == "unclear"))
        positive_op = eligible & (presence == "yes")
        known_guard = positive_op & np.isin(guards, ["present", "none"])
        add_metric("linked_safeguard_prevalence", code, "any", guards == "present", known_guard, positive_op & (guards == "unclear"))
        known_force = positive_op & np.isin(forces, ["required_any", "advisory_only", "none"])
        for value in ["required_any", "advisory_only", "none"]:
            add_metric("force_profile", code, value, forces == value, known_force, positive_op & (forces == "unclear"))
        for family in SGS:
            state = np.array([op[(r, code)][family] for r in ids])
            domain = positive_op & np.isin(state, ["present", "absent"])
            add_metric("safeguard_family", code, family, state == "present", domain, positive_op & (state == "unclear"))
    add_metric("any_operation_prevalence", "ANY", "specified", has_op, eligible & np.isin(operation_status,["yes","no"]), eligible & (operation_status=="unclear"))
    add_metric("any_linked_safeguard_prevalence", "ANY", "any", guard=="present", main_domain & np.isin(guard,["present","none"]), main_domain & (guard=="unclear"))
    write_result_csv(ROOT / "data/results_rq1.csv", rq1, ["metric", "operation", "category", "unweighted_n", "unweighted_positive", "weighted_denominator", "estimate", "ci_low", "ci_high", "unweighted_unknown", "valid_bootstrap_replicates"])
    missing_bounds=[]
    def add_bounds(metric,code,positive,unknown,domain):
        denominator=float(weights[domain].sum())
        numerator=float(weights[domain & positive].sum())
        unknown_weight=float(weights[domain & unknown].sum())
        missing_bounds.append(dict(metric=metric,operation=code,unweighted_domain=int(domain.sum()),unweighted_unknown=int((domain & unknown).sum()),weighted_denominator=denominator,lower=finite(numerator/denominator) if denominator else "",upper=finite((numerator+unknown_weight)/denominator) if denominator else ""))
    add_bounds("any_linked_safeguard_prevalence","ANY",guard=="present",guard=="unclear",main_domain)
    for code in OPS:
        states=np.array([op[(r,code)]["operation_presence"] for r in ids])
        guards=np.array([op[(r,code)]["safeguard_presence"] for r in ids])
        add_bounds("operation_prevalence",code,states=="yes",states=="unclear",eligible)
        add_bounds("linked_safeguard_prevalence",code,guards=="present",guards=="unclear",eligible & (states=="yes"))
    write_result_csv(ROOT/"data/results_rq1_missing_bounds.csv",missing_bounds,list(missing_bounds[0]))
    # Family counts describe recorded evidence, not exhaustive numbers of controls.
    family_rows=[]
    for family in SGS:
        recorded=np.array([any(op[(r,code)][family]=="present" for code in OPS) for r in ids])
        base=main_domain & (guard=="present")
        family_rows.append(dict(family=family,unweighted_contents=int((recorded & base).sum()),unweighted_domain=int(base.sum()),weighted_recorded_share=finite(weighted_ratio(recorded,base,weights))))
    write_result_csv(ROOT/"data/recorded_safeguard_families.csv",family_rows,list(family_rows[0]))
    rq2, effects, curves = [], [], []
    o1_domain=main_domain & np.array([op[(r,"O1")]["operation_presence"]=="yes" for r in ids])
    o1_guard=np.array([op[(r,"O1")]["safeguard_presence"] for r in ids])
    contexts = [("main", main_domain, repos,guard), ("cross_owner", main_domain, owners,guard), ("O1_subset", o1_domain, repos,guard),("O1_linked",o1_domain,repos,o1_guard)]
    for context, base, counts, group_labels in contexts:
        boots, estimates = {}, {}
        for group in ["present", "none"]:
            domain = base & (group_labels == group)
            values = counts >= 2
            boot = boot_ratios(values, domain, weights, indices)
            low, high, valid = interval(boot)
            estimate = weighted_ratio(values, domain, weights)
            boots[group], estimates[group] = boot, estimate
            effective_n = float(weights[domain].sum()**2 / np.sum(weights[domain]**2)) if domain.any() else 0
            row = dict(context=context, group=group, unweighted_n=int(domain.sum()), effective_n=effective_n, weighted_denominator=float(weights[domain].sum()), reused_probability=finite(estimate), ci_low=low, ci_high=high, q25=finite(weighted_quantile(counts[domain], weights[domain], .25)), median=finite(weighted_quantile(counts[domain], weights[domain], .5)), q75=finite(weighted_quantile(counts[domain], weights[domain], .75)), valid_bootstrap_replicates=valid)
            rq2.append(row)
            if context == "main" and domain.any():
                for x in sorted(set(repos[domain])):
                    curves.append(dict(group=group, n_repos=int(x), weighted_ecdf=float(weights[domain & (repos <= x)].sum() / weights[domain].sum())))
        low, high, valid = interval(boots["present"] - boots["none"])
        effects.append(dict(context=context, contrast="present_minus_none", risk_difference=finite(estimates["present"] - estimates["none"]), ci_low=low, ci_high=high, valid_bootstrap_replicates=valid))
    write_result_csv(ROOT / "data/results_rq2.csv", rq2, list(rq2[0]))
    write_result_csv(ROOT / "data/results_rq2_effects.csv", effects, list(effects[0]))
    write_result_csv(ROOT / "data/results_rq2_ecdf.csv", curves, ["group", "n_repos", "weighted_ecdf"])
    force_rows=[]
    force_labels=np.array([final[r]["force_profile"] for r in ids])
    for group in ["required_any","advisory_only","none"]:
        domain=main_domain & (force_labels==group)
        low,high,valid=interval(boot_ratios(repos>=2,domain,weights,indices))
        force_rows.append(dict(group=group,unweighted_n=int(domain.sum()),weighted_denominator=float(weights[domain].sum()),reused_probability=finite(weighted_ratio(repos>=2,domain,weights)),ci_low=low,ci_high=high,valid_bootstrap_replicates=valid))
    write_result_csv(ROOT/"data/results_rq2_force_groups.csv",force_rows,list(force_rows[0]))
    # Unknown-label bounds are descriptive scenarios, not confidence intervals.
    bounds = []
    uncertain = main_domain & (guard == "unclear")
    for scenario, assign in [("unclear_to_none", "none"), ("unclear_to_present", "present")]:
        changed = guard.copy(); changed[uncertain] = assign
        ps = {g: weighted_ratio(repos >= 2, main_domain & (changed == g), weights) for g in ["present", "none"]}
        bounds.append(dict(scenario=scenario, unweighted_unclear=int(uncertain.sum()), p_present=finite(ps["present"]), p_none=finite(ps["none"]), risk_difference=finite(ps["present"] - ps["none"])))
    # Conditional extrema for the seven unknown binary safeguard states; no CI.
    for scenario,minimum in [("outcome_aligned_min_RD",True),("outcome_aligned_max_RD",False)]:
        changed=outcome_aligned_labels(guard,main_domain,repos>=2,minimum)
        ps={g:weighted_ratio(repos>=2,main_domain & (changed==g),weights) for g in ["present","none"]}
        bounds.append(dict(scenario=scenario,unweighted_unclear=int(uncertain.sum()),p_present=finite(ps["present"]),p_none=finite(ps["none"]),risk_difference=finite(ps["present"]-ps["none"])))
    write_result_csv(ROOT / "data/unclear_sensitivity.csv", bounds, list(bounds[0]))
    # Exhaustive check that the outcome-aligned scenarios are the extrema over all 2**k allocations.
    write_json(ROOT / "data/unclear_bounds_validation.json", validate_unclear_bounds(guard, main_domain, repos >= 2, weights))
    metadata = {"status": "computed_from_final_annotations", "main_records": len(sample), "eligible_records": int(eligible.sum()), "eligible_with_operations": int((eligible & has_op).sum()), "unclear_guard_with_operations": int(uncertain.sum()), "reviewer_provenance": dict(Counter(r["reviewer_kind"] for r in final.values())), "bootstrap_replicates": len(indices), "seed": config()["seed"] + 1, "interval_scope": "Approximate conditional-on-frame annotation-fixed stratified bootstrap; no global GitHub population or annotation-error coverage.", "numpy_version": np.__version__, "python_version": platform.python_version(), "input_sha256": {p.name: sha256_file(p) for p in [ROOT / "data/sample.csv", final_path, ROOT / "data/operation_profiles.csv"]}}
    write_json(ROOT / "data/analysis_metadata.json", metadata)
    manifest_update("analysis", metadata)
    print("Computed weighted RQ1/RQ2 estimates, intervals, distributions and sensitivity scenarios.")


if __name__ == "__main__":
    try:
        analyze()
    except ValueError as e:
        raise SystemExit(str(e))
