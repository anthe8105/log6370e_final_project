"""Audit SQLite and export a content-level frame and exact occurrence mapping."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from pathlib import Path, PurePosixPath
import sqlite3

from .common import ROOT, blob_sha1, config, manifest_update, read_json, record_id, sha256_file, write_csv, write_json

FRAME_FIELDS = ["record_id", "file_sha", "n_repos", "n_owners", "n_occurrences", "text_chars", "text_lines", "frontmatter_valid", "representative_repo", "representative_path", "representative_license", "content_hash_verified"]
OCC_FIELDS = ["record_id", "file_sha", "repo_full_name", "owner", "path", "location_class", "repo_metadata_missing", "is_fork"]
EXCLUDE_FIELDS = ["stage", "file_sha", "repo_full_name", "path", "reason"]


def clean_records(artifacts, repos):
    """Pure transformation; kept separate so semantic data invariants can be tested."""
    exclusions, frame, occurrences = [], [], []
    groups, keys = defaultdict(list), defaultdict(list)
    audit = Counter()
    repo_map = {str(r["full_name"]).casefold(): r for r in repos}
    for a in artifacts:
        sha = str(a.get("file_sha") or "").lower()
        groups[sha].append(a)
        base = PurePosixPath(a.get("path") or "").name
        if a.get("filename") != base:
            audit["filename_path_disagreements"] += 1
        if base != "SKILL.md" or a.get("filename") != "SKILL.md":
            exclusions.append(dict(stage="occurrence", file_sha=sha, repo_full_name=a.get("repo_full_name", ""), path=a.get("path", ""), reason="non_exact_SKILL.md_filename"))
            continue
        repo = (a.get("repo_full_name") or "").strip().casefold()
        if len(repo.split("/")) != 2 or any(not s for s in repo.split("/")):
            exclusions.append(dict(stage="occurrence", file_sha=sha, repo_full_name=repo, path=a.get("path", ""), reason="invalid_repository_identity"))
            continue
        if len(sha) != 40 or any(ch not in "0123456789abcdef" for ch in sha):
            exclusions.append(dict(stage="occurrence", file_sha=sha, repo_full_name=repo, path=a.get("path", ""), reason="invalid_git_blob_hash"))
            continue
        keys[(repo, a["path"])].append(a)
    included = defaultdict(list)
    for (repo, path), rows in sorted(keys.items()):
        hashes = {str(r["file_sha"]).lower() for r in rows}
        if len(hashes) != 1:
            audit["conflicting_occurrence_keys"] += 1
            for sha in sorted(hashes):
                exclusions.append(dict(stage="occurrence", file_sha=sha, repo_full_name=repo, path=path, reason="conflicting_hashes_for_normalized_key"))
            continue
        audit["duplicate_occurrences_removed"] += len(rows) - 1
        chosen = sorted(rows, key=lambda a: str(a.get("repo_full_name")))[0]
        included[next(iter(hashes))].append((repo, path, chosen))
    audit["content_groups_after_occurrence_filter"] = len(included)
    for sha, rows in sorted(included.items()):
        sources = groups[sha]
        representatives = [a for a in sources if a.get("dedup_primary") == 1]
        if len(representatives) != 1:
            audit["groups_without_exactly_one_representative"] += 1
        texts = {a.get("content") for a in sources if isinstance(a.get("content"), str) and a["content"].strip()}
        reason = None
        if not texts:
            reason = "no_nonempty_text"
        elif len(texts) != 1:
            reason = "conflicting_content_texts"
        else:
            text = next(iter(texts))
            if blob_sha1(text.encode("utf-8")) != sha:
                reason = "recomputed_git_blob_hash_mismatch"
        if reason:
            exclusions.append(dict(stage="content", file_sha=sha, repo_full_name="", path="", reason=reason))
            continue
        rid = record_id(sha)
        rep = sorted(representatives or sources, key=lambda a: (not bool(a.get("content")), str(a.get("repo_full_name")), str(a.get("path"))))[0]
        owners = set()
        for repo, path, a in rows:
            meta = repo_map.get(repo, {})
            owner = repo.split("/")[0]
            if meta.get("owner") and str(meta["owner"]).casefold() != owner:
                audit["owner_metadata_mismatch_occurrences"] += 1
            owners.add(owner)
            occurrences.append(dict(record_id=rid, file_sha=sha, repo_full_name=repo, owner=owner, path=path, location_class=a.get("location_class") or "unknown", repo_metadata_missing=int(not meta), is_fork=meta.get("is_fork") if meta.get("is_fork") is not None else ""))
        rep_meta = repo_map.get(str(rep["repo_full_name"]).casefold(), {})
        frame.append(dict(record_id=rid, file_sha=sha, n_repos=len({r[0] for r in rows}), n_owners=len(owners), n_occurrences=len(rows), text_chars=len(text), text_lines=len(text.splitlines()), frontmatter_valid=rep.get("frontmatter_valid") if rep.get("frontmatter_valid") is not None else "", representative_repo=rep.get("repo_full_name", ""), representative_path=rep.get("path", ""), representative_license=rep_meta.get("license") or "unknown", content_hash_verified=1))
    if len({r["record_id"] for r in frame}) != len(frame):
        raise ValueError("Pseudonymous record ID collision")
    audit.update({"source_occurrences": len(artifacts), "source_content_groups": len({a.get("file_sha") for a in artifacts}), "source_repositories": len(repos), "frame_contents": len(frame), "frame_occurrences": len(occurrences), "frame_repositories": len({o["repo_full_name"] for o in occurrences}), "frame_owners": len({o["owner"] for o in occurrences}), "singleton_contents": sum(r["n_repos"] == 1 for r in frame), "reused_contents": sum(r["n_repos"] >= 2 for r in frame), "cross_owner_reused_contents": sum(r["n_owners"] >= 2 for r in frame), "verified_texts": len(frame), "nonrepresentatives_with_null_text": sum(a.get("dedup_primary") != 1 and a.get("content") is None for a in artifacts), "invalid_frontmatter_retained": sum(r["frontmatter_valid"] != 1 for r in frame)})
    return frame, occurrences, exclusions, dict(audit)


def build_frame(db=None):
    db = Path(db) if db else ROOT / "raw/agent_skills_sample.db"
    lock_path = ROOT / "source.lock.json"
    if not lock_path.exists():
        raise ValueError("Run source acquisition first so the database has a verified provenance lock")
    if sha256_file(db) != read_json(lock_path)["database_sha256"]:
        raise ValueError("Database differs from the pinned, verified source lock")
    con = sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    inventory = {}
    for row in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"):
        table = row[0]
        if not table.replace("_", "").isalnum():
            raise ValueError("Unexpected table name")
        inventory[table] = {"rows": con.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0], "columns": [r[1] for r in con.execute(f'PRAGMA table_info("{table}")')]}
    artifacts = [dict(r) for r in con.execute("SELECT * FROM artifacts ORDER BY repo_full_name, path")]
    repos = [dict(r) for r in con.execute("SELECT * FROM repos ORDER BY full_name")]
    con.close()
    frame, occurrences, exclusions, audit = clean_records(artifacts, repos)
    write_csv(ROOT / "data/cleaned_contents.csv", frame, FRAME_FIELDS)
    write_csv(ROOT / "data/occurrences.csv", occurrences, OCC_FIELDS)
    write_csv(ROOT / "data/exclusions.csv", exclusions, EXCLUDE_FIELDS)
    write_json(ROOT / "data/source_audit.json", {"counts": audit, "tables": inventory, "exclusion_reasons": dict(Counter(r["reason"] for r in exclusions)), "policy": "Exact SKILL.md basename; git blob verified; distinct casefolded repo identity; missing owner recovered from repository namespace; no YAML validity filter."})
    flow = [{"stage": k, "count": v} for k, v in audit.items() if isinstance(v, int)]
    write_csv(ROOT / "data/cleaning_flow.csv", flow, ["stage", "count"])
    manifest_update("frame", {"protocol_version": config()["protocol_version"], "counts": audit, "sha256": {name: sha256_file(ROOT / "data" / name) for name in ["cleaned_contents.csv", "occurrences.csv", "exclusions.csv"]}})
    print(f'Frame: {len(frame):,} verified contents; {len(occurrences):,} included occurrences; {audit["reused_contents"]:,} contents in >=2 repositories.')
    return frame


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db", type=Path)
    build_frame(p.parse_args().db)
