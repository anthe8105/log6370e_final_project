"""Download a commit-pinned archive, verify its git blob, safely extract SQLite.

No credentials are required. Reuses verified local bytes on subsequent runs.
"""
from __future__ import annotations

import argparse
import hashlib
import sqlite3
import urllib.request
import zipfile
from pathlib import Path

from .common import ROOT, config, manifest_update, sha256_file, write_json


def acquire(local_archive=None):
    cfg = config()["source"]
    raw = ROOT / "raw"
    raw.mkdir(exist_ok=True)
    archive = Path(local_archive).resolve() if local_archive else raw / cfg["filename"]
    url = f'https://raw.githubusercontent.com/{cfg["repository"]}/{cfg["revision"]}/{cfg["filename"]}'
    if not archive.exists():
        if local_archive:
            raise FileNotFoundError(archive)
        part = archive.with_suffix(".part")
        request = urllib.request.Request(url, headers={"User-Agent": "msr-safeguards-replication/1.0"})
        print(f'Downloading pinned source ({cfg["archive_size_bytes"]:,} bytes)...', flush=True)
        with urllib.request.urlopen(request, timeout=60) as response, part.open("wb") as output:
            while block := response.read(1024 * 1024):
                output.write(block)
        part.replace(archive)
    size = archive.stat().st_size
    if size != cfg["archive_size_bytes"]:
        raise ValueError(f"Archive size mismatch: expected {cfg['archive_size_bytes']}, got {size}")
    blob = hashlib.sha1(b"blob " + str(size).encode() + b"\0")
    with archive.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            blob.update(block)
    if blob.hexdigest() != cfg["archive_git_blob_sha1"]:
        raise ValueError("Archive git blob checksum does not match pinned source")
    db = raw / "agent_skills_sample.db"
    with zipfile.ZipFile(archive) as z:
        members = [m for m in z.infolist() if not m.is_dir() and m.filename.endswith((".db", ".sqlite", ".sqlite3")) and not m.filename.startswith("__MACOSX/")]
        if len(members) != 1:
            raise ValueError(f"Expected one SQLite member, found {[m.filename for m in members]}")
        member = members[0]
        if member.file_size > 2_000_000_000:
            raise ValueError("Unexpectedly large sample database")
        if not db.exists() or db.stat().st_size != member.file_size:
            temporary = db.with_suffix(".part")
            with z.open(member) as src, temporary.open("wb") as out:
                while block := src.read(1024 * 1024):
                    out.write(block)
            temporary.replace(db)
        # CRC validation catches changed same-size extracted files too.
        import zlib
        crc = 0
        with db.open("rb") as f:
            for block in iter(lambda: f.read(1024 * 1024), b""):
                crc = zlib.crc32(block, crc)
        if (crc & 0xffffffff) != member.CRC:
            raise ValueError("Extracted database CRC mismatch; remove local database and reacquire")
    con = sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)
    result = con.execute("PRAGMA quick_check").fetchone()[0]
    con.close()
    if result != "ok":
        raise ValueError(f"SQLite integrity check failed: {result}")
    provenance = {**cfg, "url": url, "archive_sha256": sha256_file(archive), "database_sha256": sha256_file(db), "sqlite_check": result}
    write_json(ROOT / "source.lock.json", provenance)
    manifest_update("source", provenance)
    print(f"Verified pinned archive and SQLite: {db.name}", flush=True)
    return db


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", help="Use an already downloaded archive; checksum is still enforced")
    acquire(parser.parse_args().archive)
