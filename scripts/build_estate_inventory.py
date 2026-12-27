#!/usr/bin/env python3
"""Build a typed HF model inventory from an SZL registry snapshot.

Offline and deterministic. The registry snapshot must match an independently
supplied authorized digest pin and have authoritative HF model coverage. Provider tags, LFS OIDs and filenames remain
provider metadata; they are not training, evaluation, serving or local-byte
verification evidence. Artifact-byte states require an evidence-bound file list
explicitly marked complete. No network access and no weight downloads are performed.

UNKNOWN is an explicit fail-closed evidence state when an observation is absent.
It must not be read as NOT_DEPLOYED, NOT_RUN, MISSING or a completed training
claim. See README.md for the evidence contract.
"""
from __future__ import annotations

import argparse
from collections import Counter
import copy
import hashlib
import json
from pathlib import Path
import re
from typing import Any

SCHEMA = "szl.typed-model-inventory/v1"
HEX40 = re.compile(r"^[0-9a-f]{40}$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
ARTIFACT_SUFFIXES = (
    ".safetensors", ".gguf", ".bin", ".pt", ".pth", ".onnx", ".ckpt",
    ".npy", ".npz", ".h5", ".tflite", ".mlmodel", ".msgpack",
)
TRAINING_STATES = {
    "NOT_APPLICABLE", "PLANNED", "RUNNING", "INTERRUPTED", "FAILED",
    "COMPLETED", "UNKNOWN",
}
EVALUATION_STATES = {"NOT_RUN", "FAILED", "PASSED_SCOPE", "UNKNOWN"}
SERVING_STATES = {
    "NOT_DEPLOYED", "UNHEALTHY", "HEALTHY_UNQUALIFIED", "QUALIFIED", "UNKNOWN",
}
BYTE_STATES = {"MISSING", "LISTED", "VERIFIED", "INVALID", "UNKNOWN"}
KIND_TAGS = {
    "szl-kind:card-only": "card-only",
    "szl-kind:software": "software",
    "szl-kind:evidence-backup": "evidence-backup",
    "szl-kind:receipt-backup": "evidence-backup",
    "szl-kind:config-only": "config-only",
    "szl-kind:adapter-config-only": "config-only",
    "szl-kind:adapter": "adapter",
    "szl-kind:full-weights": "full-checkpoint",
    "szl-kind:full-checkpoint": "full-checkpoint",
    "szl-kind:quantized": "quantized-derivative",
    "szl-kind:quantized-derivative": "quantized-derivative",
}


def canonical(value: Any) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
        allow_nan=False,
    ).encode("utf-8")


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def snapshot_digest(snapshot: dict[str, Any]) -> str:
    body = copy.deepcopy(snapshot)
    meta = body.get("meta")
    if not isinstance(meta, dict):
        raise ValueError("registry snapshot meta must be an object")
    meta.pop("snapshot_sha256", None)
    return sha256_bytes(canonical(body))


def verify_snapshot(
    snapshot: dict[str, Any],
    expected_snapshot_sha256: str,
) -> dict[str, Any]:
    if not isinstance(snapshot, dict) or not isinstance(snapshot.get("meta"), dict):
        raise ValueError("unsupported registry snapshot schema")
    if snapshot["meta"].get("schema_version") != 1:
        raise ValueError("unsupported registry snapshot schema")
    claimed = snapshot["meta"].get("snapshot_sha256")
    if not isinstance(claimed, str) or not HEX64.fullmatch(claimed):
        raise ValueError("registry snapshot digest is missing or malformed")
    if not isinstance(expected_snapshot_sha256, str) or not HEX64.fullmatch(expected_snapshot_sha256):
        raise ValueError("authorized snapshot digest pin is missing or malformed")
    if snapshot_digest(snapshot) != claimed:
        raise ValueError("registry snapshot digest mismatch")
    if claimed != expected_snapshot_sha256:
        raise ValueError("registry snapshot does not match the authorized digest pin")
    coverage = [
        row for row in snapshot.get("coverage", [])
        if isinstance(row, dict) and row.get("source") == "hf"
        and row.get("asset_type") == "hf_model"
    ]
    if len(coverage) != 1:
        raise ValueError("expected exactly one HF model coverage row")
    cov = coverage[0]
    models = model_assets(snapshot)
    if any(row.get("lifecycle") != "PRESENT" for row in models):
        raise ValueError("authoritative HF model inventory contains non-PRESENT lifecycle rows")
    for field in ("missing", "expected", "ingested"):
        value = cov.get(field)
        if not isinstance(value, int) or isinstance(value, bool):
            raise ValueError("HF model coverage counts must be integers: " + field)
    if not (
        cov.get("listing_authoritative") is True
        and cov.get("missing") == 0
        and cov.get("expected") == len(models)
        and cov.get("ingested") == len(models)
    ):
        raise ValueError("HF model coverage is not authoritative and complete")
    observed_rows = snapshot["meta"].get("observed")
    if not isinstance(observed_rows, dict):
        raise ValueError("registry observations must be an object")
    observed = observed_rows.get("hf")
    if not isinstance(observed, str) or not observed:
        raise ValueError("registry HF observation timestamp is missing")
    return cov


def model_assets(snapshot: dict[str, Any]) -> list[dict[str, Any]]:
    assets = snapshot.get("assets")
    if not isinstance(assets, list) or any(not isinstance(row, dict) for row in assets):
        raise ValueError("registry snapshot assets must be a list of objects")
    rows = [
        row for row in assets
        if row.get("asset_type") == "hf_model" and row.get("lifecycle") != "ABSENT"
    ]
    seen: set[str] = set()
    for row in rows:
        asset_id = row.get("asset_id")
        if not isinstance(asset_id, str) or asset_id.lower() in seen:
            raise ValueError("missing or duplicate typed model identity")
        seen.add(asset_id.lower())
        namespace, name = row.get("namespace"), row.get("name")
        if namespace != "SZLHOLDINGS" or not isinstance(name, str) or not name:
            raise ValueError("out-of-scope model identity: " + repr(asset_id))
        if asset_id != f"hf_model:SZLHOLDINGS/{name}":
            raise ValueError("typed identity does not match namespace/name")
        revision = row.get("revision")
        if not isinstance(revision, dict) or revision.get("kind") != "hf_revision":
            raise ValueError("model revision is not pinned: " + asset_id)
        if not isinstance(revision.get("revision"), str) or not HEX40.fullmatch(revision["revision"]):
            raise ValueError("model revision is malformed: " + asset_id)
        if row.get("visibility") not in {"public", "private", "internal", "UNKNOWN"}:
            raise ValueError("model visibility is unknown or invalid: " + asset_id)
        if not isinstance(row.get("lifecycle"), str) or not row["lifecycle"]:
            raise ValueError("model lifecycle is missing: " + asset_id)
    return sorted(rows, key=lambda row: row["asset_id"].lower())


def declared_kind(row: dict[str, Any]) -> tuple[str, str, list[str]]:
    facts = row.get("facts")
    if facts is None:
        facts = {}
    if not isinstance(facts, dict):
        raise ValueError("model facts must be an object: " + row["asset_id"])
    tags = facts.get("tags")
    if tags is None:
        tags = []
    if not isinstance(tags, list):
        raise ValueError("model tags must be a list: " + row["asset_id"])
    found = sorted({
        KIND_TAGS[tag.lower()] for tag in tags
        if isinstance(tag, str) and tag.lower() in KIND_TAGS
    })
    flags: list[str] = []
    if len(found) > 1:
        flags.append("CONFLICTING_PROVIDER_ARTIFACT_KIND_TAGS")
        return "UNKNOWN", "PROVIDER_TAG_CONFLICT", flags
    if not found:
        flags.append("PROVIDER_ARTIFACT_KIND_NOT_DECLARED")
        return "UNKNOWN", "NO_PROVIDER_KIND_TAG", flags
    subtype = next(
        (tag.lower() for tag in tags if isinstance(tag, str)
         and tag.lower() == "szl-kind:adapter-config-only"),
        None,
    )
    basis = "PROVIDER_TAG_DECLARED"
    if subtype:
        basis += ":ADAPTER_CONFIG_ONLY"
    return found[0], basis, flags


def evidence_index(doc: Any, schema: str) -> dict[tuple[str, str], dict[str, Any]]:
    if not isinstance(doc, dict) or doc.get("schema") != schema:
        raise ValueError("unsupported evidence schema; expected " + schema)
    if not isinstance(doc.get("observed_at"), str) or not doc["observed_at"]:
        raise ValueError("evidence observed_at is required")
    assets = doc.get("assets")
    if not isinstance(assets, list):
        raise ValueError("evidence assets must be a list")
    out: dict[tuple[str, str], dict[str, Any]] = {}
    for row in assets:
        if not isinstance(row, dict):
            raise ValueError("evidence row must be an object")
        key = (row.get("asset_id"), row.get("revision"))
        if not all(isinstance(part, str) and part for part in key):
            raise ValueError("evidence asset_id and revision are required")
        if key in out:
            raise ValueError("duplicate evidence for typed identity and revision")
        out[key] = row
    return out


def provider_files(row: dict[str, Any]) -> list[dict[str, str | None]]:
    raw = row.get("files")
    if not isinstance(raw, list):
        raise ValueError("file observation files must be a list")
    files: list[dict[str, str | None]] = []
    seen: set[str] = set()
    for item in raw:
        if not isinstance(item, dict):
            raise ValueError("file observation entry must be an object")
        path = item.get("path") or item.get("rfilename")
        if not isinstance(path, str) or not path or path in seen:
            raise ValueError("missing or duplicate provider file path")
        seen.add(path)
        lfs = item.get("lfs") if isinstance(item.get("lfs"), dict) else {}
        oid = item.get("provider_lfs_oid") or item.get("oid") or lfs.get("oid")
        files.append({
            "path": path,
            "provider_lfs_oid": oid.lower() if isinstance(oid, str) else None,
        })
    return sorted(files, key=lambda item: str(item["path"]).lower())


# File names are only layout hints. Group standard adapter weights by their
# containing directory, not by individual shard, and keep full-checkpoint
# names separate. A single adapter tag cannot resolve these layouts.
ADAPTER_WEIGHT_NAME = re.compile(
    r"adapter_model(?:-\d+-of-\d+)?\.(?:safetensors|bin)", re.IGNORECASE,
)
CHECKPOINT_WEIGHT_NAME = re.compile(
    r"(?:model(?:-\d+-of-\d+)?\.safetensors|"
    r"pytorch_model(?:-\d+-of-\d+)?\.bin)", re.IGNORECASE,
)


def mixed_artifact_layout(row: dict[str, Any] | None) -> bool:
    """Detect candidate ambiguity, never prove artifact identity or bytes.

    Positive hints can also occur in a partial file list; incomplete or
    absent observations cannot establish that a layout is *not* mixed.
    """
    if row is None or "files" not in row:
        return False
    adapter_roots: set[str] = set()
    checkpoint_seen = False
    for item in provider_files(row):
        path = str(item["path"])
        # Ignore noncanonical path spellings rather than counting aliases.
        if "\\" in path or any(part in {"", ".", ".."} for part in path.split("/")):
            continue
        root, _, filename = path.rpartition("/")
        if ADAPTER_WEIGHT_NAME.fullmatch(filename):
            adapter_roots.add(root)
        elif CHECKPOINT_WEIGHT_NAME.fullmatch(filename):
            checkpoint_seen = True
    return len(adapter_roots) > 1 or bool(adapter_roots and checkpoint_seen)


def hash_local_file(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while True:
            block = handle.read(1024 * 1024)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def byte_observation(
    row: dict[str, Any] | None,
) -> tuple[str, str, dict[str, Any], list[str]]:
    if row is None:
        return (
            "UNKNOWN",
            "NO_FILE_OBSERVATION",
            {"scope": "NOT_OBSERVED"},
            ["ARTIFACT_BYTES_NOT_OBSERVED"],
        )
    if row.get("file_list_complete") is not True:
        return (
            "UNKNOWN",
            "FILE_LIST_COMPLETENESS_NOT_ATTESTED",
            {
                "file_list_complete": False,
                "scope": "FILE_LIST_COMPLETENESS_NOT_ATTESTED",
            },
            ["FILE_LIST_NOT_AUTHORITATIVE"],
        )
    evidence_path = row.get("evidence_path")
    if not isinstance(evidence_path, str) or not evidence_path:
        raise ValueError("complete file observation requires evidence_path")
    files = provider_files(row)
    recognized = [item for item in files if str(item["path"]).lower().endswith(ARTIFACT_SUFFIXES)]
    recognized_paths = {str(item["path"]) for item in recognized}
    unrecognized = [item for item in files if str(item["path"]) not in recognized_paths]
    exclusion_attested = row.get("unrecognized_files_exclusion_attested") is True
    exclusion_evidence_path = row.get("exclusion_evidence_path")
    if exclusion_attested and (
        not isinstance(exclusion_evidence_path, str) or not exclusion_evidence_path
    ):
        raise ValueError("unrecognized-file exclusion requires exclusion_evidence_path")
    if not exclusion_attested and exclusion_evidence_path is not None:
        raise ValueError("exclusion_evidence_path requires an exclusion attestation")
    scope_attested = not unrecognized or exclusion_attested
    scope_prefix = "RECOGNIZED_MODEL_WEIGHT_OR_ARRAY_FILES"
    if not unrecognized:
        scope = scope_prefix + "_NO_EXCLUSIONS_REQUIRED"
    elif exclusion_attested:
        scope = scope_prefix + "_WITH_ATTESTED_EXCLUSIONS"
    else:
        scope = scope_prefix + "_EXCLUSIONS_NOT_ATTESTED"
    detail: dict[str, Any] = {
        "scope": scope,
        "file_list_complete": True,
        "evidence_path": evidence_path,
        "provider_file_count": len(files),
        "recognized_artifact_file_count": len(recognized),
        "unrecognized_file_count": len(unrecognized),
        "unrecognized_files_exclusion_attested": exclusion_attested,
        "verification_scope_attested": scope_attested,
        "provider_lfs_oid_file_count": sum(
            bool(item["provider_lfs_oid"] and HEX64.fullmatch(item["provider_lfs_oid"]))
            for item in recognized
        ),
        "local_expected_sha256_file_count": 0,
        "local_verified_file_count": 0,
        "local_invalid_file_count": 0,
    }
    flags: list[str] = []
    if not scope_attested:
        flags.append("UNRECOGNIZED_FILES_EXCLUSION_NOT_ATTESTED")
    if not recognized:
        if not scope_attested:
            return (
                "UNKNOWN",
                "UNRECOGNIZED_FILES_COULD_CONTAIN_MODEL_ARTIFACTS",
                detail,
                flags,
            )
        return "MISSING", "AUTHORITATIVE_FILE_LIST_WITHOUT_RECOGNIZED_MODEL_ARTIFACT", detail, flags
    by_path = {str(item["path"]): item for item in recognized}
    local_rows = row.get("local_files")
    if local_rows is None:
        local_rows = []
    if not isinstance(local_rows, list):
        raise ValueError("local_files must be a list")
    invalid = False
    unbound = False
    seen_local: set[str] = set()
    for local in local_rows:
        if not isinstance(local, dict):
            raise ValueError("local file evidence must be an object")
        path = local.get("path")
        local_path = local.get("local_path")
        if (
            not isinstance(path, str)
            or path not in by_path
            or not isinstance(local_path, str)
            or not local_path
        ):
            raise ValueError("local byte evidence must match a provider artifact path")
        if path in seen_local:
            raise ValueError("duplicate local byte evidence path")
        seen_local.add(path)
        expected = local.get("expected_sha256")
        if expected is None:
            unbound = True
            flags.append("LOCAL_EXPECTED_SHA256_MISSING:" + path)
            continue
        if not isinstance(expected, str) or not HEX64.fullmatch(expected.lower()):
            raise ValueError("expected_sha256 must be a SHA-256 hex digest")
        expected = expected.lower()
        detail["local_expected_sha256_file_count"] += 1
        expected_evidence_path = local.get("expected_evidence_path")
        if not isinstance(expected_evidence_path, str) or not expected_evidence_path:
            unbound = True
            flags.append("LOCAL_EXPECTED_HASH_EVIDENCE_MISSING:" + path)
            continue
        actual = hash_local_file(local_path).lower()
        if actual != expected:
            invalid = True
            detail["local_invalid_file_count"] += 1
            continue
        detail["local_verified_file_count"] += 1
    if invalid:
        flags.append("LOCAL_BYTE_HASH_MISMATCH")
        return "INVALID", "LOCAL_SHA256_MISMATCH_INDEPENDENT_EXPECTED", detail, flags
    verified = detail["local_verified_file_count"]
    if verified == len(recognized) and verified > 0 and not unbound and scope_attested:
        return (
            "VERIFIED",
            "LOCAL_SHA256_MATCHES_INDEPENDENT_EXPECTED_FOR_ALL_RECOGNIZED_ARTIFACTS",
            detail,
            flags,
        )
    if local_rows and 0 < verified < len(recognized):
        flags.append("ONLY_A_SUBSET_OF_ARTIFACT_BYTES_VERIFIED")
    elif local_rows and verified == 0:
        flags.append("LOCAL_ARTIFACT_BYTES_NOT_VERIFIED")
    if not scope_attested:
        basis = "VERIFICATION_SCOPE_NOT_ATTESTED"
    elif verified:
        basis = "INCOMPLETE_LOCAL_BYTE_VERIFICATION"
    elif local_rows:
        basis = "LOCAL_BYTE_VERIFICATION_NOT_ESTABLISHED"
    else:
        basis = "PROVIDER_FILE_METADATA_ONLY"
    return "LISTED", basis, detail, flags


def qualification(
    row: dict[str, Any] | None,
    field: str,
    allowed: set[str],
) -> dict[str, Any]:
    if row is None or field not in row:
        return {"status": "UNKNOWN", "basis": "NO_QUALIFICATION_EVIDENCE"}
    evidence = row[field]
    if not isinstance(evidence, dict):
        raise ValueError(field + " evidence must be an object")
    status = evidence.get("status")
    if status not in allowed:
        raise ValueError("invalid " + field + " state")
    result = {"status": status, "basis": "SUPPLIED_QUALIFICATION_EVIDENCE"}
    if status != "UNKNOWN":
        for key in ("evidence_path", "observed_at"):
            if not isinstance(evidence.get(key), str) or not evidence[key]:
                raise ValueError(field + " requires " + key)
            result[key] = evidence[key]
    elif isinstance(evidence.get("reason"), str):
        result["reason"] = evidence["reason"]
    return result


def build_inventory(
    snapshot: dict[str, Any],
    file_doc: dict[str, Any] | None = None,
    qualification_doc: dict[str, Any] | None = None,
    *,
    expected_snapshot_sha256: str,
) -> dict[str, Any]:
    coverage = verify_snapshot(snapshot, expected_snapshot_sha256)
    assets = model_assets(snapshot)
    files = (
        evidence_index(file_doc, "szl.hf.file-observations/v1")
        if file_doc is not None else {}
    )
    quals = (
        evidence_index(qualification_doc, "szl.model-qualification/v1")
        if qualification_doc is not None else {}
    )
    valid_keys = {(row["asset_id"], row["revision"]["revision"]) for row in assets}
    for label, index in (("file", files), ("qualification", quals)):
        unknown = sorted(set(index) - valid_keys)
        if unknown:
            raise ValueError(label + " evidence has unknown or revision-mismatched identities")
    rows: list[dict[str, Any]] = []
    for asset in assets:
        key = (asset["asset_id"], asset["revision"]["revision"])
        kind, kind_basis, flags = declared_kind(asset)
        kind_evidence: dict[str, str] = {}
        qual = quals.get(key)
        if qual and "artifact_kind" in qual:
            evidence = qual["artifact_kind"]
            if not isinstance(evidence, dict) or not isinstance(evidence.get("status"), str):
                raise ValueError("artifact_kind evidence must be an object with status")
            evidenced_kind = evidence["status"]
            allowed_kinds = set(KIND_TAGS.values()) | {"UNKNOWN"}
            if evidenced_kind not in allowed_kinds:
                raise ValueError("invalid artifact_kind evidence state")
            if kind_basis == "PROVIDER_TAG_CONFLICT" or (
                kind != "UNKNOWN" and evidenced_kind != kind
            ):
                kind, kind_basis = "UNKNOWN", "PROVIDER_AND_QUALIFICATION_KIND_CONFLICT"
                flags.append("ARTIFACT_KIND_EVIDENCE_CONFLICT")
            else:
                kind, kind_basis = evidenced_kind, "SUPPLIED_QUALIFICATION_EVIDENCE"
            for required in ("evidence_path", "observed_at"):
                if not isinstance(evidence.get(required), str) or not evidence[required]:
                    raise ValueError("artifact_kind evidence requires " + required)
                kind_evidence[required] = evidence[required]
        file_row = files.get(key)
        byte_state, byte_basis, byte_detail, byte_flags = byte_observation(file_row)
        flags.extend(byte_flags)
        # Validate supplied evidence even when its scope cannot qualify a
        # mixed-layout repository. A hold must not conceal malformed input.
        dimensions = {
            "training": qualification(qual, "training", TRAINING_STATES),
            "evaluation": qualification(qual, "evaluation", EVALUATION_STATES),
            "serving": qualification(qual, "serving", SERVING_STATES),
        }
        if mixed_artifact_layout(file_row):
            kind, kind_basis = "UNKNOWN", "MIXED_ARTIFACT_LAYOUT_CANDIDATE"
            kind_evidence = {}
            flags.append("MIXED_ARTIFACT_LAYOUT_CANDIDATE")
            flags.append("ARTIFACT_SCOPED_QUALIFICATION_REQUIRED")
            # v1 qualification is bound only to repository identity/revision.
            # Even a valid receipt cannot identify *which* artifact it covers.
            dimensions = {
                field: {"status": "UNKNOWN", "basis": "ARTIFACT_SCOPE_UNRESOLVED"}
                for field in dimensions
            }
        rows.append({
            "asset_id": asset["asset_id"],
            "provider_repo_id": f"{asset['namespace']}/{asset['name']}",
            "revision": asset["revision"]["revision"],
            "visibility": asset["visibility"],
            "lifecycle": asset["lifecycle"],
            "observed_at": asset.get("observed_at") or snapshot["meta"]["observed"]["hf"],
            "registry_evidence_path": asset.get("evidence_path"),
            "artifact_kind": {"status": kind, "basis": kind_basis, **kind_evidence},
            "artifact_bytes": {
                "status": byte_state, "basis": byte_basis, **byte_detail,
            },
            **dimensions,
            "flags": sorted(set(flags)),
        })
    def counts(field: str) -> dict[str, int]:
        return dict(sorted(Counter(row[field]["status"] for row in rows).items()))
    result = {
        "schema": SCHEMA,
        "source": {
            "registry": "szl-holdings/szl-asset-registry",
            "snapshot_sha256": snapshot["meta"]["snapshot_sha256"],
            "authorized_digest_pin_status": "MATCHED",
            "origin_and_freshness_status": "NOT_VERIFIED_BY_DIGEST_ALONE",
            "hf_observed_at": snapshot["meta"]["observed"]["hf"],
            "coverage": coverage,
        },
        "provider_model_entries": len(rows),
        "trained_model_count": None,
        "trained_model_count_status": "NOT_DERIVABLE_FROM_PROVIDER_ENTRIES",
        "counts": {
            "visibility": dict(sorted(Counter(row["visibility"] for row in rows).items())),
            "lifecycle": dict(sorted(Counter(row["lifecycle"] for row in rows).items())),
            "artifact_kind": counts("artifact_kind"),
            "artifact_bytes": counts("artifact_bytes"),
            "training": counts("training"),
            "evaluation": counts("evaluation"),
            "serving": counts("serving"),
        },
        "limits": [
            "The authorized digest pin must come from independent registry evidence. An embedded or recomputed digest is not a signature and does not prove origin or freshness.",
            "Coverage and file-list completeness are authorized input attestations checked for internal consistency, not fresh live enumeration by this generator.",
            "Provider model entries are not completed training runs, unique users or deployed models.",
            "Provider tags declare artifact kind; they do not verify artifact bytes or lineage.",
            "Provider LFS OIDs are Hub metadata and never establish VERIFIED or INVALID by themselves. VERIFIED requires local SHA-256 equality with an independent, evidence-bound expected digest for every recognized artifact file.",
            "MISSING requires an evidence-bound file list explicitly marked complete; a partial or unattested list remains UNKNOWN. Unrecognized files require an evidence-bound exclusion attestation before scoped MISSING or VERIFIED is emitted.",
            "UNKNOWN means unobserved; it does not mean MISSING, NOT_RUN or NOT_DEPLOYED.",
            "Training, evaluation and serving states require exact-identity, exact-revision qualification evidence.",
        ],
        "models": rows,
    }
    return result


def render_markdown(inventory: dict[str, Any]) -> str:
    lines = [
        "# Typed model inventory",
        "",
        f"Registry snapshot: `{inventory['source']['snapshot_sha256']}`  ",
        "Authorized digest pin: **MATCHED**. The pin must come from independent registry evidence; digest equality alone does not prove origin or freshness.  ",
        f"HF observation: `{inventory['source']['hf_observed_at']}`  ",
        f"Provider model entries: **{inventory['provider_model_entries']}**",
        "",
        "This is a provider-entry count, not a count of completed training runs, evaluated models, verified weight bytes or qualified deployments.",
        "",
        "Run `python scripts/build_estate_inventory.py --help` for the reproducible offline generator. `UNKNOWN` means evidence was not observed; it is not a negative operational claim.",
        "",
    ]
    labels = {
        "visibility": "Visibility", "lifecycle": "Registry lifecycle",
        "artifact_kind": "Artifact kind", "artifact_bytes": "Artifact bytes",
        "training": "Training", "evaluation": "Evaluation", "serving": "Serving",
    }
    for field, label in labels.items():
        lines.extend(["## " + label, "", "| State | Entries |", "| --- | ---: |"])
        for state, count in inventory["counts"][field].items():
            lines.append(f"| {state} | {count} |")
        lines.append("")
    mixed_count = sum(
        "MIXED_ARTIFACT_LAYOUT_CANDIDATE" in row["flags"]
        for row in inventory["models"]
    )
    if mixed_count:
        lines.extend([
            "## Mixed-artifact qualification hold", "",
            f"**{mixed_count}** entries flagged `MIXED_ARTIFACT_LAYOUT_CANDIDATE`.",
            "Filename hints suggest distinct artifacts; v1 repository-level "
            "qualification cannot bind a particular artifact. Kind, training, "
            "evaluation and serving remain UNKNOWN pending artifact-scoped evidence.",
            "",
        ])
    lines.extend([
        "## Evidence boundary",
        "",
        "Provider LFS OIDs and filename observations are labeled separately from local SHA-256 verification and never establish VERIFIED or INVALID by themselves. VERIFIED requires an evidence-bound expected SHA-256 and matching local bytes for every recognized artifact, plus an evidence-bound exclusion attestation when unrecognized files are present. MISSING, LISTED and VERIFIED require an evidence-bound file list explicitly marked complete. Exact-revision evidence is required for training, evaluation and serving states. No name-derived lineage transfer is performed. Coverage, file-list completeness and exclusions are authorized input attestations, not fresh live enumeration by this generator.",
        "",
    ])
    return "\n".join(lines)


def write_new_pair(outputs: list[tuple[Path, str]]) -> None:
    """Exclusively create and close each output; clean up every new file on failure."""
    normalized = [path.resolve(strict=False) for path, _ in outputs]
    if len(set(normalized)) != len(normalized):
        raise ValueError("output paths must be distinct")
    if any(path.exists() for path, _ in outputs):
        raise ValueError("output paths must not already exist; refusing to overwrite evidence")
    for path, _ in outputs:
        path.parent.mkdir(parents=True, exist_ok=True)
    created: list[Path] = []
    try:
        for path, text in outputs:
            with path.open("x", encoding="utf-8", newline="\n") as handle:
                created.append(path)
                handle.write(text)
    except BaseException as exc:
        cleanup_incomplete = False
        for path in reversed(created):
            try:
                path.unlink()
            except FileNotFoundError:
                pass
            except OSError:
                cleanup_incomplete = True
        if cleanup_incomplete:
            raise OSError(
                "output creation failed and cleanup was incomplete for one or more new outputs"
            ) from exc
        raise


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry-snapshot", type=Path, required=True)
    parser.add_argument("--expected-snapshot-sha256", required=True)
    parser.add_argument("--file-observations", type=Path)
    parser.add_argument("--qualification-evidence", type=Path)
    parser.add_argument("--output-json", type=Path, required=True)
    parser.add_argument("--output-md", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        snapshot = json.loads(args.registry_snapshot.read_text(encoding="utf-8"))
        file_doc = json.loads(args.file_observations.read_text(encoding="utf-8")) if args.file_observations else None
        qual_doc = json.loads(args.qualification_evidence.read_text(encoding="utf-8")) if args.qualification_evidence else None
        inventory = build_inventory(
            snapshot,
            file_doc,
            qual_doc,
            expected_snapshot_sha256=args.expected_snapshot_sha256,
        )
        json_text = json.dumps(inventory, indent=2, sort_keys=True, ensure_ascii=True, allow_nan=False) + "\n"
        md_text = render_markdown(inventory)
        write_new_pair([
            (args.output_json, json_text),
            (args.output_md, md_text),
        ])
        print(json.dumps({
            "schema": SCHEMA,
            "provider_model_entries": inventory["provider_model_entries"],
            "trained_model_count": None,
            "snapshot_sha256": inventory["source"]["snapshot_sha256"],
            "authorized_digest_pin_status": "MATCHED",
            "output_json": str(args.output_json),
            "output_md": str(args.output_md),
        }, sort_keys=True))
        return 0
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError) as exc:
        parser.exit(2, "UNAVAILABLE (fail-closed): " + str(exc) + "\n")


if __name__ == "__main__":
    raise SystemExit(main())
