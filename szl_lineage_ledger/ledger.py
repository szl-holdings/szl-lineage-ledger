"""Verifiable Lineage Ledger: tamper-evident model lineage records.

Hash sources are labeled and honest: LFS files use the sha256 OIDs the Hub
computes for stored objects; other files are downloaded and hashed directly
up to a size cap. Nothing is claimed verified that was not measured.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from dataclasses import dataclass

from huggingface_hub import HfApi, hf_hub_download

SMALL_FILE_LIMIT = 1_000_000
MAX_DOWNLOAD = 500_000_000  # do not silently fetch gigabyte-scale blobs


@dataclass
class FileHash:
    path: str
    sha256: str
    size: int
    source: str  # "hub-lfs-oid" | "downloaded"


def canonical_lines(files: list[FileHash]) -> list[str]:
    return sorted(f"{f.path}\t{f.sha256}\t{f.size}" for f in files)


def root_hash(files: list[FileHash]) -> str:
    canon = "\n".join(canonical_lines(files))
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()


def build_lineage(model_id: str, token: str | None = None,
                  small_limit: int = SMALL_FILE_LIMIT,
                  max_download: int = MAX_DOWNLOAD) -> dict:
    """Build a lineage record for one HF model. Every hash is measured.

    Raises ValueError if a file cannot be hashed honestly (a non-LFS file
    above the download cap) rather than fabricating a value.
    """
    api = HfApi(token=token)
    files: list[FileHash] = []
    for entry in api.list_repo_tree(model_id, repo_type="model", recursive=True):
        path = getattr(entry, "path", None)
        if path is None or getattr(entry, "size", None) is None:
            continue
        size = entry.size
        lfs = getattr(entry, "lfs", None)
        if lfs is not None and getattr(lfs, "oid", None):
            files.append(FileHash(path=path, sha256=lfs.oid, size=size, source="hub-lfs-oid"))
            continue
        if size > max_download:
            raise ValueError(
                f"{path}: {size} bytes, not LFS, above download cap {max_download} - cannot hash honestly")
        local = hf_hub_download(repo_id=model_id, filename=path,
                                repo_type="model", token=token)
        files.append(FileHash(path=path, sha256=sha256_file(local), size=size, source="downloaded"))
    return {
        "model_id": model_id,
        "file_count": len(files),
        "total_bytes": sum(f.size for f in files),
        "hash_sources": {
            "hub-lfs-oid": sum(1 for f in files if f.source == "hub-lfs-oid"),
            "downloaded": sum(1 for f in files if f.source == "downloaded"),
        },
        "root": root_hash(files),
        "files": [{"path": f.path, "sha256": f.sha256, "size": f.size, "source": f.source} for f in files],
    }


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="szl-vll", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    pl = sub.add_parser("lineage", help="print the full lineage record as JSON")
    pl.add_argument("model_id")
    pl.add_argument("--max-download", type=int, default=MAX_DOWNLOAD)
    pr = sub.add_parser("root", help="print only the root hash")
    pr.add_argument("model_id")
    pr.add_argument("--max-download", type=int, default=MAX_DOWNLOAD)
    pv = sub.add_parser("verify", help="verify a model against a recorded root")
    pv.add_argument("model_id")
    pv.add_argument("--root", required=True)
    pv.add_argument("--max-download", type=int, default=MAX_DOWNLOAD)
    args = p.parse_args(argv)
    token = os.environ.get("HF_TOKEN") or None
    rec = build_lineage(args.model_id, token=token, max_download=args.max_download)
    if args.cmd == "lineage":
        print(json.dumps(rec, indent=1))
        return 0
    if args.cmd == "root":
        print(rec["root"])
        return 0
    ok = rec["root"] == args.root
    print(json.dumps({"model_id": rec["model_id"], "expected": args.root,
                      "measured": rec["root"], "match": ok}))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
