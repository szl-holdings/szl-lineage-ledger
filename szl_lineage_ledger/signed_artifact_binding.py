"""Candidate signed receipt bridge; does not establish production authority."""
from __future__ import annotations

import base64
import json
import re
from datetime import datetime, timedelta

from .artifact_binding import validate_artifact_binding

MAX_PAYLOAD_B64 = 128 * 1024
MAX_SIGNATURE_B64 = 512
MAX_PUBLIC_KEY = 16 * 1024
_HEX64 = re.compile(r"[0-9a-f]{64}")
_REQUIRED = {"payloadType", "payload", "signature", "signed", "digest", "algo"}
_ALLOWED = _REQUIRED | {"organ", "keyid", "note"}


def _result(reason: str, *, authenticated: bool = False) -> dict:
    return {
        "status": "HOLD",
        "reason_codes": [reason],
        "receipt_authentication": "VALID_FOR_SUPPLIED_KEY" if authenticated else "NOT_VERIFIED",
        "signer_authorization": "NOT_VERIFIED",
        "artifact_bytes": "NOT_VERIFIED",
        "production_authority": False,
    }


def validate_signed_artifact_binding(
    selection: object,
    envelope: object,
    *,
    expected_public_key_pem: str | bytes | None,
    as_of: datetime,
    max_receipt_age: timedelta,
) -> dict:
    """Authenticate using a caller-pinned key, then compare the signed body.

    This does not establish how the caller obtained or authorized the key.
    No keys are discovered from envelope labels. No file or network reads.
    """
    if (type(expected_public_key_pem) not in (str, bytes)
            or not expected_public_key_pem
            or len(expected_public_key_pem) > MAX_PUBLIC_KEY):
        return _result("EXPECTED_KEY_UNAVAILABLE")
    if type(envelope) is not dict or not _REQUIRED <= envelope.keys() <= _ALLOWED:
        return _result("INVALID_ENVELOPE_FIELDS")
    if envelope["signed"] is not True:
        return _result("UNSIGNED_RECEIPT")
    if (type(envelope["digest"]) is not str
            or _HEX64.fullmatch(envelope["digest"]) is None
            or not any(ch != "0" for ch in envelope["digest"])):
        return _result("INVALID_RECEIPT_DIGEST")
    if (type(envelope["payload"]) is not str
            or not 0 < len(envelope["payload"]) <= MAX_PAYLOAD_B64
            or type(envelope["signature"]) is not str
            or not 0 < len(envelope["signature"]) <= MAX_SIGNATURE_B64
            or type(envelope["payloadType"]) is not str
            or len(envelope["payloadType"]) > 128
            or envelope["algo"] != "ECDSA-P256-SHA256"):
        return _result("INVALID_OR_OVERSIZED_ENVELOPE")
    # Copy only the authenticated-format fields and digest; unsigned identity
    # labels are never inputs to key selection or artifact qualification.
    core = {field: envelope[field] for field in _REQUIRED}
    try:
        from szl_receipt.receipt import verify_receipt
    except ImportError:
        return _result("CANONICAL_VERIFIER_UNAVAILABLE")
    try:
        valid, _ = verify_receipt(core, public_key_pem=expected_public_key_pem)
    except Exception:
        return _result("CANONICAL_VERIFIER_ERROR")
    if valid is not True:
        return _result("RECEIPT_AUTHENTICATION_FAILED")
    try:
        # The canonical verifier has already matched these exact decoded bytes
        # to the signature and required canonical JSON/digest equality.
        body = json.loads(base64.b64decode(core["payload"], validate=True).decode("utf-8"))
        scoped = validate_artifact_binding(
            selection, body, as_of=as_of, max_receipt_age=max_receipt_age
        )
    except (ValueError, TypeError, RecursionError):
        return _result("AUTHENTICATED_BODY_INVALID", authenticated=True)
    return {
        "status": ("AUTHENTICATED_BINDING_MATCH_UNQUALIFIED"
                   if scoped["status"] == "STRUCTURALLY_MATCHED_UNVERIFIED" else "HOLD"),
        "reason_codes": scoped["reason_codes"],
        "receipt_authentication": "VALID_FOR_SUPPLIED_KEY",
        "signer_authorization": "NOT_VERIFIED",
        "artifact_bytes": "NOT_VERIFIED",
        "production_authority": False,
    }
