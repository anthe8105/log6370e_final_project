"""Shared paths, deterministic serialization, and integrity primitives."""
from __future__ import annotations

import csv
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OPS = ("O1", "O2", "O3", "O4")
SGS = ("S1", "S2", "S3", "S4", "S5", "S6", "Other")


def config():
    return read_json(ROOT / "config.json")


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def read_csv(path):
    with Path(path).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


# Result tables are rounded to this many significant digits before writing.
# Linear-algebra backends (Accelerate on macOS, OpenBLAS on Linux) differ in the
# last floating-point bits; rounding keeps result CSVs byte-identical across
# platforms so ``results.sha256.json`` can be verified anywhere.
RESULT_DIGITS = 10


def _round_float(value, digits):
    if isinstance(value, float) and math.isfinite(value):
        return float(f"{value:.{digits}g}")
    return value


def write_csv(path, rows, fields, digits=None):
    """Write rows; when ``digits`` is set, round finite floats to that many significant digits."""
    if digits is not None:
        rows = [{k: _round_float(v, digits) for k, v in row.items()} for row in rows]
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="raise", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def write_result_csv(path, rows, fields):
    """Write a numerical result table with platform-stable rounding."""
    write_csv(path, rows, fields, digits=RESULT_DIGITS)


def sha256_file(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def blob_sha1(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()


def stable_rank(seed, namespace, value):
    return hashlib.sha256(f"{seed}:{namespace}:{value}".encode()).hexdigest()


def record_id(file_sha):
    return "C" + stable_rank(config()["seed"], "pseudonym", file_sha)[:16]


def manifest_update(section, value):
    path = ROOT / "data/run_metadata.json"
    data = read_json(path) if path.exists() else {}
    data[section] = value
    write_json(path, data)
