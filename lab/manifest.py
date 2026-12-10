"""Phase 0: pin every captured dataset this lab reads.

Each file is recorded with its source repository, commit, path, git blob id,
size, and for files read locally its SHA-256 and row count. Studies call
`verified_path` and refuse any file whose hash no longer matches.

    python -m lab.manifest --build   # write data/manifest.json
    python -m lab.manifest --check   # re-hash every local file
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "data" / "manifest.json"
SOURCES = ROOT / "data" / "sources.json"  # repo name -> local checkout (not committed)

# (dataset, repo, ref, path prefix, read locally?)
DATASETS = [
    ("kalshi_ladders", "akilatrades/sports-market-maker", "HEAD", "data/kalshi_history_ladders/", True),
    ("kalshi_nba_2025_26", "akilatrades/kalshi-maker", "HEAD", "data/public/nba_2025_26/", True),
    ("rec_kalshi_crypto", "akilatrades/polymarket-us-crypto-bot", "origin/recordings", "kalshi_crypto/", False),
    ("rec_nba_books", "akilatrades/polymarket-us-crypto-bot", "origin/recordings", "nba/", False),
    ("rec_mentions_books", "akilatrades/polymarket-us-crypto-bot", "origin/recordings", "mentions/", False),
    ("rec_pmus_snapshots_v2", "akilatrades/polymarket-us-crypto-bot", "origin/recordings", "snapshots_v2/", False),
    ("rec_pmus_results_v2", "akilatrades/polymarket-us-crypto-bot", "origin/recordings", "results_v2/", False),
]


def sources() -> dict[str, str]:
    return json.loads(SOURCES.read_text())


def git(repo_dir: str, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", repo_dir, *args], check=True, capture_output=True, text=True
    ).stdout


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def rows(path: Path) -> int | None:
    if path.suffix == ".parquet":
        import pyarrow.parquet as pq

        return pq.ParquetFile(path).metadata.num_rows
    if path.suffix == ".csv":
        return len(pd.read_csv(path))
    return None


def build() -> dict:
    src = sources()
    out = {"datasets": {}}
    for name, repo, ref, prefix, local in DATASETS:
        d = src[repo]
        commit = git(d, "rev-parse", ref).strip()
        tree = git(d, "ls-tree", "-r", "-l", commit, prefix).splitlines()
        files = []
        for line in tree:
            meta, path = line.split("\t", 1)
            _, _, blob, size = meta.split()
            rec = {"path": path, "git_blob": blob, "bytes": int(size)}
            if local:
                p = Path(d) / path
                rec["sha256"] = sha256(p)
                rec["rows"] = rows(p)
            files.append(rec)
        assert files, f"{name}: no files under {prefix}"
        out["datasets"][name] = {"repo": repo, "commit": commit, "prefix": prefix, "files": files}
        print(f"{name}: {len(files)} files, {sum(f['bytes'] for f in files) / 1e6:.1f} MB")
    MANIFEST.parent.mkdir(exist_ok=True)
    MANIFEST.write_text(json.dumps(out, indent=1) + "\n")
    return out


def verified_path(dataset: str, path: str) -> Path:
    """Local path of a pinned file, after checking its SHA-256."""
    m = json.loads(MANIFEST.read_text())["datasets"][dataset]
    rec = next(f for f in m["files"] if f["path"] == path)
    p = Path(sources()[m["repo"]]) / path
    if "sha256" not in rec or sha256(p) != rec["sha256"]:
        raise RuntimeError(f"{path}: hash does not match the manifest")
    return p


def check() -> None:
    m = json.loads(MANIFEST.read_text())["datasets"]
    n = 0
    for name, ds in m.items():
        for rec in ds["files"]:
            if "sha256" in rec:
                verified_path(name, rec["path"])
                n += 1
    assert n > 0, "no local files checked"
    print(f"{n} local files match the manifest")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    if a.build:
        build()
    if a.check:
        check()
