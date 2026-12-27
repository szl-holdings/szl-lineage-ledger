"""Offline, source-only checkpoint bundle evidence. No automatic loading or trust."""
from __future__ import annotations

import hashlib
import json
import math
import re

MAX_DOCUMENT_BYTES = 8 * 1024 * 1024
MAX_SHARDS = 10_000
MAX_PARAMETERS = 100_000
DEFAULT_MAX_BYTES = 1024**3  # 1 GiB of declared shard bytes
CHUNK_BYTES = 1024 * 1024
_HEX40 = re.compile(r"[0-9a-f]{40}")
_HEX64 = re.compile(r"[0-9a-f]{64}")
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,254}")
_REPO = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,95}/[A-Za-z0-9_][A-Za-z0-9_.-]{0,95}")
# A typed external manifest is stronger than a provider index's weight_map.
SCHEMA = "szl.checkpoint-bundle/v1"


class _Invalid(ValueError):
    pass


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise _Invalid("DUPLICATE_JSON_KEY")
        result[key] = value
    return result


def _constant(_value):
    raise _Invalid("NONFINITE_JSON")


def _float(value):
    result = float(value)
    if not math.isfinite(result):
        raise _Invalid("NONFINITE_JSON")
    return result


def _document(raw):
    if type(raw) is not bytes or not 0 < len(raw) <= MAX_DOCUMENT_BYTES:
        raise _Invalid("INVALID_DOCUMENT_SIZE")
    try:
        result = json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs, parse_constant=_constant, parse_float=_float)
    except _Invalid:
        raise
    except (ValueError, UnicodeError, RecursionError):
        raise _Invalid("INVALID_JSON") from None
    if type(result) is not dict:
        raise _Invalid("INVALID_JSON_OBJECT")
    return result


def _digest(value, pattern):
    return type(value) is str and pattern.fullmatch(value) is not None and any(c != "0" for c in value)


def _basename(value):
    # No separators, absolute/relative directory components, aliases or Unicode normalization.
    return (type(value) is str and _NAME.fullmatch(value) is not None
            and not value.endswith(".") and ".." not in value
            and value.split(".", 1)[0].upper() not in {"CON", "PRN", "AUX", "NUL",
                *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))})


def _record(record):
    if (type(record) is not dict or set(record) != {"path", "size", "sha256"}
            or not _basename(record["path"]) or type(record["size"]) is not int
            or record["size"] <= 0 or not _digest(record["sha256"], _HEX64)):
        raise _Invalid("INVALID_FILE_RECORD")
    return record


def _result(status, reason, *, metadata=False, measured=0, count=0):
    return {"status": status, "reason_codes": [] if reason is None else [reason],
            "manifest_binding": "MATCHED" if metadata else "NOT_VERIFIED",
            "shard_bytes": "MATCHED" if status == "BYTES_MATCH_UNQUALIFIED" else "NOT_VERIFIED",
            "measured_shards": measured, "expected_shards": count,
            "signer_authorization": "NOT_VERIFIED", "production_authority": False}


def validate_checkpoint_bundle(manifest_bytes, index_bytes, *, expected_manifest_sha256,
                               expected_repo_id, expected_revision, streams=None,
                               max_total_bytes=DEFAULT_MAX_BYTES):
    """Match independent manifest pin, exact raw index and optionally already-open streams.

    Caller must supply an independently approved digest/identity, trusted local
    read-only stream objects positioned at start, and a resource/time policy.
    This checks bytes actually returned, not filesystem identity or authenticity.
    Never opens files, runs loaders, downloads weights, or authorizes serving.
    """
    try:
        if not _digest(expected_manifest_sha256, _HEX64):
            raise _Invalid("MANIFEST_PIN_UNAVAILABLE")
        if (type(expected_repo_id) is not str or _REPO.fullmatch(expected_repo_id) is None
                or ".." in expected_repo_id or "--" in expected_repo_id
                or not _digest(expected_revision, _HEX40)):
            raise _Invalid("IMMUTABLE_IDENTITY_REQUIRED")
        if type(max_total_bytes) is not int or not 0 < max_total_bytes <= DEFAULT_MAX_BYTES:
            raise _Invalid("INVALID_BYTE_BUDGET")
        manifest = _document(manifest_bytes)
        if hashlib.sha256(manifest_bytes).hexdigest() != expected_manifest_sha256:
            raise _Invalid("MANIFEST_DIGEST_MISMATCH")
        if (set(manifest) != {"schema", "repo_id", "revision", "index", "shards"}
                or manifest["schema"] != SCHEMA):
            raise _Invalid("INVALID_MANIFEST_SCHEMA")
        if (manifest["repo_id"] != expected_repo_id or manifest["revision"] != expected_revision):
            raise _Invalid("MANIFEST_IDENTITY_MISMATCH")
        index_decl = _record(manifest["index"])
        if (type(manifest["shards"]) is not list
                or not 0 < len(manifest["shards"]) <= MAX_SHARDS):
            raise _Invalid("INVALID_SHARD_COUNT")
        records = {}
        folded = {index_decl["path"].casefold()}
        for item in manifest["shards"]:
            rec = _record(item)
            path = rec["path"]
            if path.casefold() in folded:
                raise _Invalid("DUPLICATE_OR_AMBIGUOUS_PATH")
            folded.add(path.casefold())
            records[path] = rec
        if sum(item["size"] for item in records.values()) > max_total_bytes:
            raise _Invalid("BYTE_BUDGET_EXCEEDED")
        index = _document(index_bytes)
        if (len(index_bytes) != index_decl["size"]
                or hashlib.sha256(index_bytes).hexdigest() != index_decl["sha256"]):
            raise _Invalid("INDEX_BYTES_MISMATCH")
        if not {"weight_map"} <= index.keys() <= {"weight_map", "metadata"}:
            raise _Invalid("INVALID_INDEX_SCHEMA")
        if "metadata" in index and type(index["metadata"]) is not dict:
            raise _Invalid("INVALID_INDEX_METADATA")
        weights = index["weight_map"]
        if (type(weights) is not dict or not 0 < len(weights) <= MAX_PARAMETERS
                or any(type(k) is not str or not k or not _basename(v) for k, v in weights.items())):
            raise _Invalid("INVALID_WEIGHT_MAP")
        if set(weights.values()) != set(records):
            raise _Invalid("SHARD_SET_MISMATCH")
    except _Invalid as error:
        return _result("HOLD", str(error))

    count = len(records)
    if streams is None:
        return _result("MANIFEST_MATCH_UNMEASURED", None, metadata=True, count=count)
    if type(streams) is not dict or set(streams) != set(records):
        return _result("HOLD", "STREAM_SET_MISMATCH", metadata=True, count=count)
    measured = 0
    for path in sorted(records):
        expected = records[path]
        stream = streams[path]
        digest = hashlib.sha256()
        n = 0
        while n < expected["size"]:
            request = min(CHUNK_BYTES, expected["size"] - n)
            try:
                chunk = stream.read(request)
            except Exception:
                return _result("HOLD", "STREAM_UNREADABLE", metadata=True, measured=measured, count=count)
            if type(chunk) is not bytes or len(chunk) > request:
                return _result("HOLD", "INVALID_STREAM_READ", metadata=True, measured=measured, count=count)
            if not chunk:
                return _result("HOLD", "SHARD_SIZE_MISMATCH", metadata=True, measured=measured, count=count)
            n += len(chunk)
            digest.update(chunk)
        try:
            extra = stream.read(1)
        except Exception:
            return _result("HOLD", "STREAM_UNREADABLE", metadata=True, measured=measured, count=count)
        if type(extra) is not bytes or len(extra) > 1:
            return _result("HOLD", "INVALID_STREAM_READ", metadata=True, measured=measured, count=count)
        if extra:
            return _result("HOLD", "SHARD_SIZE_MISMATCH", metadata=True, measured=measured, count=count)
        if digest.hexdigest() != expected["sha256"]:
            return _result("HOLD", "SHARD_DIGEST_MISMATCH", metadata=True, measured=measured, count=count)
        measured += 1
    return _result("BYTES_MATCH_UNQUALIFIED", None, metadata=True, measured=measured, count=count)
