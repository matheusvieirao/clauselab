#!/usr/bin/env python3
"""Download the official CUAD data.zip, verify it, and write provenance.

Usage (from repository root):
    .venv/Scripts/python.exe scripts/fetch_cuad.py
or simply: python scripts/fetch_cuad.py

The 18 MB archive and the 40 MB JSON are stored under data/raw/ and are not
committed. Only hashes and provenance metadata are committed.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import sys
import urllib.request
import zipfile
from pathlib import Path

SOURCE_REPOSITORY = "https://github.com/The-Atticus-Project/cuad"
SOURCE_COMMIT = "67faa0e6023b04fcaae6cc09497ab00e5d63a2a2"
ZIP_URL = f"https://raw.githubusercontent.com/The-Atticus-Project/cuad/{SOURCE_COMMIT}/data.zip"
ZIP_SHA256 = "f8161d18bea4e9c05e78fa6dda61c19c846fb8087ea969c172753bc2f45b999a"
ZIP_BYTES = 18309308
JSON_MEMBER = "CUADv1.json"
JSON_SHA256 = "ed0b77d85bdf4014d7495800e8e4a70565b48ee6f8a2e5dca9cf8655dbf10eae"
JSON_BYTES = 40128638


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def utc_now() -> str:
    return dt.datetime.now(dt.UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def download(url: str, dest: Path) -> None:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "ClauseLab/0.1 research dataset fetcher"},
    )
    with urllib.request.urlopen(request, timeout=180) as response, dest.open("wb") as handle:  # noqa: S310
        while True:
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            handle.write(chunk)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=None)
    parser.add_argument(
        "--force", action="store_true", help="re-download even if the archive is valid"
    )
    parser.add_argument(
        "--retrieved-at",
        default=None,
        help="override the UTC retrieval timestamp (ISO 8601); for reproducible metadata replay only",
    )
    args = parser.parse_args(argv)

    project_root = Path(__file__).resolve().parents[1]
    data_dir = (args.data_dir or project_root / "data").resolve()
    raw_dir = data_dir / "raw"
    manifest_dir = data_dir / "manifests"
    raw_dir.mkdir(parents=True, exist_ok=True)
    manifest_dir.mkdir(parents=True, exist_ok=True)
    zip_path = raw_dir / "data.zip"
    json_path = raw_dir / JSON_MEMBER
    provenance_path = manifest_dir / "cuad_provenance.json"

    if args.force or not zip_path.exists() or sha256_file(zip_path) != ZIP_SHA256:
        print(f"Downloading {ZIP_URL}")
        download(ZIP_URL, zip_path)
    archive_sha = sha256_file(zip_path)
    if archive_sha != ZIP_SHA256 or zip_path.stat().st_size != ZIP_BYTES:
        print(
            f"ERROR: archive checksum/size mismatch: {archive_sha} ({zip_path.stat().st_size} bytes)",
            file=sys.stderr,
        )
        return 2

    if not json_path.exists() or sha256_file(json_path) != JSON_SHA256:
        with zipfile.ZipFile(zip_path) as archive:
            names = archive.namelist()
            if JSON_MEMBER not in names:
                print(f"ERROR: {JSON_MEMBER} not found in archive: {names}", file=sys.stderr)
                return 2
            with archive.open(JSON_MEMBER) as src, json_path.open("wb") as dst:
                dst.write(src.read())
    json_sha = sha256_file(json_path)
    if json_sha != JSON_SHA256 or json_path.stat().st_size != JSON_BYTES:
        print(
            f"ERROR: JSON checksum/size mismatch: {json_sha} ({json_path.stat().st_size} bytes)",
            file=sys.stderr,
        )
        return 2

    retrieved_at = args.retrieved_at or utc_now()
    provenance = {
        "schema_version": 1,
        "dataset": "CUAD v1",
        "source_repository": SOURCE_REPOSITORY,
        "source_commit": SOURCE_COMMIT,
        "download_url": ZIP_URL,
        "retrieved_at_utc": retrieved_at,
        "archive": {"path": "data/raw/data.zip", "bytes": ZIP_BYTES, "sha256": ZIP_SHA256},
        "json": {"path": f"data/raw/{JSON_MEMBER}", "bytes": JSON_BYTES, "sha256": JSON_SHA256},
        "license": {
            "name": "CC BY 4.0",
            "url": "https://creativecommons.org/licenses/by/4.0/",
            "evidence_url": "https://www.atticusprojectai.org/legal/",
            "evidence_observed_on": "2026-12-19",
            "evidence_note": "The official Atticus Project legal page pairs CUAD with a CC BY 4.0 link; the dataset page displays a CC BY 4.0 badge.",
        },
        "attribution": "The Atticus Project, Inc. — CUAD v1, licensed CC BY 4.0",
        "reuse_note": "ClauseLab code is MIT. CUAD data and annotations remain under CC BY 4.0 and are not relicensed.",
    }
    provenance_path.write_text(
        json.dumps(provenance, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "ok": True,
                "data_dir": str(data_dir),
                "retrieved_at_utc": retrieved_at,
                "archive_sha256": archive_sha,
                "json_sha256": json_sha,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
