"""Candidate v2 artifact-to-evaluation binding, offline and structural only.

Matching asserted records proves neither record true or authorized. No file,
signature, network, or serving checks are performed.
"""
from __future__ import annotations

from datetime import datetime, timedelta
import re
from typing import Any

SELECTION_SCHEMA = "szl.artifact-selection/v2"
RECEIPT_SCHEMA = "szl.artifact-evaluation-receipt/v2"
HEX40 = re.compile(r"[0-9a-f]{40}")
HEX64 = re.compile(r"[0-9a-f]{64}")
REPO_COMPONENT = re.compile(r"[A-Za-z0-9_](?:[A-Za-z0-9_.-]{0,94}[A-Za-z0-9_])?")
PATH_COMPONENT = re.compile(r"[A-Za-z0-9_.-]+")
LABEL = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}")
UTC_TIMESTAMP = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z")
UNKNOWN_LABELS = {"unknown", "unavailable", "none", "null", "tbd", "not_run", "pending"}
BINDING_FIELDS = {"artifact", "base", "tokenizer", "evaluation_scope"}
REF_FIELDS = {"repo_id", "revision"}
ARTIFACT_FIELDS = REF_FIELDS | {"path", "sha256"}
SCOPE_FIELDS = {"suite_id", "suite_sha256", "dataset", "split"}
EVALUATION_STATES = {"PASSED_SCOPE", "FAILED", "NOT_RUN", "UNKNOWN"}


def _exact_fields(value: object, fields: set[str]) -> bool:
    return type(value) is dict and value.keys() == fields


def _valid_hex(value: object, pattern: re.Pattern[str]) -> bool:
    return (isinstance(value, str) and pattern.fullmatch(value) is not None
            and any(char != "0" for char in value))


def _valid_repo(value: object) -> bool:
    if not isinstance(value, str):
        return False
    parts = value.split("/")
    return len(parts) == 2 and all(
        REPO_COMPONENT.fullmatch(part) is not None and ".." not in part and "--" not in part
        for part in parts
    )


def _valid_ref(value: object, *, artifact: bool = False) -> bool:
    if not _exact_fields(value, ARTIFACT_FIELDS if artifact else REF_FIELDS):
        return False
    return _valid_repo(value["repo_id"]) and _valid_hex(value["revision"], HEX40)


def _valid_path(value: object) -> bool:
    if not isinstance(value, str) or not value or len(value) > 1024:
        return False
    return all(
        PATH_COMPONENT.fullmatch(part) is not None and part not in {".", ".."}
        for part in value.split("/")
    )


def _valid_label(value: object) -> bool:
    return (isinstance(value, str) and LABEL.fullmatch(value) is not None
            and value.lower() not in UNKNOWN_LABELS)


def _binding_error(value: object) -> str | None:
    if not _exact_fields(value, BINDING_FIELDS):
        return "INVALID_BINDING_FIELDS"
    artifact = value["artifact"]
    if not _valid_ref(artifact, artifact=True):
        return "INVALID_ARTIFACT_IDENTITY"
    if not _valid_path(artifact["path"]) or not _valid_hex(artifact["sha256"], HEX64):
        return "INVALID_ARTIFACT_PATH_OR_DIGEST"
    if not _valid_ref(value["base"]):
        return "INVALID_BASE_IDENTITY"
    if not _valid_ref(value["tokenizer"]):
        return "INVALID_TOKENIZER_IDENTITY"
    scope = value["evaluation_scope"]
    if not _exact_fields(scope, SCOPE_FIELDS):
        return "INVALID_EVALUATION_SCOPE"
    if not (
        _valid_label(scope["suite_id"])
        and _valid_hex(scope["suite_sha256"], HEX64)
        and _valid_ref(scope["dataset"])
        and _valid_label(scope["split"])
    ):
        return "INVALID_EVALUATION_SCOPE"
    return None


def _parse_utc_timestamp(value: object) -> datetime | None:
    if not isinstance(value, str) or UTC_TIMESTAMP.fullmatch(value) is None:
        return None
    try:
        return datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError:
        return None


def _result(reason: str | None = None) -> dict[str, Any]:
    return {
        "status": "HOLD" if reason else "STRUCTURALLY_MATCHED_UNVERIFIED",
        "reason_codes": [reason] if reason else [],
        "receipt_authentication": "NOT_VERIFIED",
        "artifact_bytes": "NOT_VERIFIED",
        "production_authority": False,
    }


def validate_artifact_binding(
    selection: object,
    receipt: object,
    *,
    as_of: datetime,
    max_receipt_age: timedelta,
) -> dict[str, Any]:
    """Compare selected v2 artifact and an asserted v2 evaluation receipt.

    Caller supplies comparison time and maximum age as unauthenticated policy
    inputs. No case folding, floating revisions, path normalization, or
    digest coercion. Return only static reasons, never raw input contents.
    """
    if (
        type(as_of) is not datetime
        or as_of.utcoffset() != timedelta(0)
        or type(max_receipt_age) is not timedelta
        or max_receipt_age <= timedelta(0)
    ):
        return _result("INVALID_FRESHNESS_POLICY")
    if not _exact_fields(selection, {"schema", "binding"}) or selection["schema"] != SELECTION_SCHEMA:
        return _result("INVALID_SELECTION_SCHEMA")
    if error := _binding_error(selection["binding"]):
        return _result("SELECTION_" + error)
    if receipt is None:
        return _result("RECEIPT_MISSING")
    if not _exact_fields(receipt, {"schema", "binding", "status", "observed_at"}) or receipt["schema"] != RECEIPT_SCHEMA:
        return _result("INVALID_RECEIPT_SCHEMA")
    if error := _binding_error(receipt["binding"]):
        return _result("RECEIPT_" + error)
    state = receipt["status"]
    if not isinstance(state, str) or state not in EVALUATION_STATES:
        return _result("INVALID_RECEIPT_STATUS")
    if state != "PASSED_SCOPE":
        return _result("RECEIPT_NOT_PASSED_SCOPE")

    observed_at = _parse_utc_timestamp(receipt["observed_at"])
    if observed_at is None:
        return _result("INVALID_RECEIPT_TIMESTAMP")
    if observed_at > as_of:
        return _result("RECEIPT_FROM_FUTURE")
    if as_of - observed_at > max_receipt_age:
        return _result("RECEIPT_STALE")

    selected_binding = selection["binding"]
    receipt_binding = receipt["binding"]
    for field, reason in (
        ("artifact", "ARTIFACT_BINDING_MISMATCH"),
        ("base", "BASE_BINDING_MISMATCH"),
        ("tokenizer", "TOKENIZER_BINDING_MISMATCH"),
        ("evaluation_scope", "EVALUATION_SCOPE_MISMATCH"),
    ):
        if selected_binding[field] != receipt_binding[field]:
            return _result(reason)

    return _result()
