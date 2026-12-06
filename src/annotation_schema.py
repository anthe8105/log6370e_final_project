"""Validate evidence links and consistent operation/safeguard summaries."""
from .common import OPS, SGS

ANN_FIELDS = ["record_id", "phase", "reviewer_id", "reviewer_kind", "codebook_version", "agent_instruction", "operation_status", "safeguard_presence", "force_profile", "notes"]


OP_FIELDS = ["record_id", "phase", "reviewer_id", "operation_code", "operation_presence", "operation_line_start", "operation_line_end", "safeguard_presence", "force_profile"] + list(SGS)


EVID_FIELDS = ["record_id", "phase", "reviewer_id", "operation_code", "safeguard_code", "safeguard_force", "operation_line_start", "operation_line_end", "safeguard_line_start", "safeguard_line_end", "linkage_rationale"]


def span_ok(span, lines):
    if not isinstance(span, dict):
        raise ValueError("Evidence must be a start/end line object")
    start, end = span.get("start"), span.get("end")
    if type(start) is not int or type(end) is not int or not (1 <= start <= end <= lines):
        raise ValueError(f"Invalid evidence lines {start}–{end}; document has {lines} lines")


def summarize(record):
    if record["agent_instruction"] != "yes":
        return "not_applicable", "not_applicable", "not_applicable"
    ops = record["operations"]
    yes = [o for o in ops.values() if o["presence"] == "yes"]
    uncertain_operation = any(o["presence"] == "unclear" for o in ops.values())
    status = "yes" if yes else ("unclear" if uncertain_operation else "no")
    links = [link for o in yes for link in o["links"]]
    if any(link["force"] == "required" for link in links):
        return status, "present", "required_any"
    unresolved = uncertain_operation or any(o["guard_state"] == "unclear" for o in yes)
    if links:
        return status, "present", "unclear" if unresolved else "advisory_only"
    if unresolved:
        return status, "unclear", "unclear"
    return status, "none" if yes else "not_applicable", "none" if yes else "not_applicable"


def validate_record(record, lines):
    if record.get("agent_instruction") not in ["yes", "no", "unclear"]:
        raise ValueError("agent_instruction must be yes/no/unclear")
    if record["agent_instruction"] != "yes" and not str(record.get("notes") or "").strip():
        raise ValueError("Explain semantic exclusion or inability to assess in notes")
    if not isinstance(record.get("operations"), dict) or set(record["operations"]) != set(OPS):
        raise ValueError("Each record needs exactly O1, O2, O3, O4")
    for code, op in record["operations"].items():
        presence, state = op.get("presence"), op.get("guard_state")
        links = op.get("links")
        if not isinstance(links, list):
            raise ValueError(f"{code}: links must be a list")
        if record["agent_instruction"] != "yes":
            if presence != "not_applicable" or state != "not_applicable" or links:
                raise ValueError("Noneligible/unclear instructions must have not_applicable operations")
            continue
        if presence not in ["yes", "no", "unclear"]:
            raise ValueError(f"{code}: operation presence is not completed")
        if presence == "yes":
            span_ok(op.get("evidence"), lines)
            if state not in ["required_any", "advisory_only", "none", "unclear"]:
                raise ValueError(f"{code}: missing safeguard profile")
        else:
            expected = "unclear" if presence == "unclear" else "not_applicable"
            if state != expected or links:
                raise ValueError(f"{code}: nonpositive operation cannot have counted safeguards")
        for link in links:
            if link.get("family") not in SGS or link.get("force") not in ["required", "advisory"]:
                raise ValueError(f"{code}: invalid safeguard family or force")
            if not str(link.get("rationale") or "").strip():
                raise ValueError(f"{code}: link needs a rationale")
            span_ok(link.get("operation"), lines)
            span_ok(link.get("safeguard"), lines)
        if state == "required_any" and not any(x["force"] == "required" for x in links):
            raise ValueError(f"{code}: required_any needs required evidence")
        if state == "advisory_only" and (not links or any(x["force"] != "advisory" for x in links)):
            raise ValueError(f"{code}: advisory_only needs exclusively advisory evidence")
        if state == "none" and links:
            raise ValueError(f"{code}: none cannot contain positive evidence")
        if state == "unclear" and any(x["force"] == "required" for x in links):
            raise ValueError(f"{code}: a clear required safeguard establishes required_any")


def flatten(record, meta):
    status, presence, force = summarize(record)
    base = {"record_id": record["record_id"], "phase": record["phase"], "reviewer_id": meta["reviewer_id"]}
    ann = {**base, "reviewer_kind": meta["reviewer_kind"], "codebook_version": meta["codebook_version"], "agent_instruction": record["agent_instruction"], "operation_status": status, "safeguard_presence": presence, "force_profile": force, "notes": record.get("notes", "")}
    profiles, evidence = [], []
    for code, op in record["operations"].items():
        links = op["links"]
        guard = "present" if links else ("none" if op["guard_state"] == "none" else ("unclear" if op["guard_state"] == "unclear" else "not_applicable"))
        span = op.get("evidence") or {}
        profiles.append({**base, "operation_code": code, "operation_presence": op["presence"], "operation_line_start": span.get("start", ""), "operation_line_end": span.get("end", ""), "safeguard_presence": guard, "force_profile": op["guard_state"], **{s: "present" if any(link["family"] == s for link in links) else ("unclear" if op["guard_state"] == "unclear" else ("not_applicable" if op["presence"] != "yes" else "absent")) for s in SGS}})
        for link in links:
            evidence.append({**base, "operation_code": code, "safeguard_code": link["family"], "safeguard_force": link["force"], "operation_line_start": link["operation"]["start"], "operation_line_end": link["operation"]["end"], "safeguard_line_start": link["safeguard"]["start"], "safeguard_line_end": link["safeguard"]["end"], "linkage_rationale": link["rationale"]})
    return ann, profiles, evidence
