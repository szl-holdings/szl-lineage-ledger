"""Synthetic keys only; tests require canonical szl_receipt implementation."""
import copy
from datetime import datetime, timedelta, timezone
import unittest
import importlib.util
from unittest.mock import patch
import builtins

HAS_SIGNED_VERIFIER = importlib.util.find_spec('szl_receipt') is not None
if HAS_SIGNED_VERIFIER:
    from szl_receipt._sign import generate_keypair
    from szl_receipt.receipt import Receipt, sign_receipt
from szl_lineage_ledger.artifact_binding import SELECTION_SCHEMA, RECEIPT_SCHEMA
from szl_lineage_ledger.signed_artifact_binding import validate_signed_artifact_binding, MAX_PAYLOAD_B64

NOW = datetime(2026, 12, 27, 19, 0, tzinfo=timezone.utc)


@unittest.skipUnless(HAS_SIGNED_VERIFIER, 'signed-receipts extra not installed')
class SignedBindingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.private, cls.public = generate_keypair()
        cls.wrong_private, cls.wrong_public = generate_keypair()

    def setUp(self):
        ref = lambda label, rev: {"repo_id": "synthetic/" + label, "revision": rev * 40}
        binding = {
            "artifact": {**ref("model", "a"), "path": "merged/model.safetensors", "sha256": "b" * 64},
            "base": ref("base", "c"), "tokenizer": ref("tokenizer", "d"),
            "evaluation_scope": {"suite_id": "governance", "suite_sha256": "e" * 64,
                                 "dataset": ref("eval", "f"), "split": "heldout"}
        }
        self.selection = {"schema": SELECTION_SCHEMA, "binding": binding}
        self.body = {"schema": RECEIPT_SCHEMA, "binding": copy.deepcopy(binding),
                     "observed_at": "2026-12-27T18:55:00Z", "status": "PASSED_SCOPE"}

    def envelope(self, body=None, key=None):
        return sign_receipt(Receipt("evaluation", body if body is not None else self.body),
                            self.private if key is None else key, organ="synthetic", keyid="fixture")

    def check(self, envelope, key="default", selection=None):
        result = validate_signed_artifact_binding(
            self.selection if selection is None else selection, envelope,
            expected_public_key_pem=self.public if key == "default" else key,
            as_of=NOW, max_receipt_age=timedelta(hours=1))
        self.assertFalse(result["production_authority"])
        self.assertEqual(result["signer_authorization"], "NOT_VERIFIED")
        self.assertEqual(result["artifact_bytes"], "NOT_VERIFIED")
        return result

    def test_valid_signed_binding_still_unqualified(self):
        result = self.check(self.envelope())
        self.assertEqual(result["status"], "AUTHENTICATED_BINDING_MATCH_UNQUALIFIED")
        self.assertEqual(result["receipt_authentication"], "VALID_FOR_SUPPLIED_KEY")

    def test_untrusted_or_missing_key(self):
        for key in (self.wrong_public, None, b"", "not-a-key"):
            with self.subTest():
                self.assertEqual(self.check(self.envelope(), key)["status"], "HOLD")

    def test_unsigned(self):
        unsigned = sign_receipt(Receipt("evaluation", self.body), None)
        self.assertEqual(self.check(unsigned)["status"], "HOLD")

    def test_unsigned_metadata_does_not_select_key(self):
        env = self.envelope(key=self.wrong_private)
        env["organ"], env["keyid"] = "trusted-label", "trusted-key"
        self.assertEqual(self.check(env)["status"], "HOLD")
        valid = self.envelope()
        valid["organ"], valid["keyid"] = "different-label", "different-key"
        self.assertEqual(self.check(valid)["status"], "AUTHENTICATED_BINDING_MATCH_UNQUALIFIED")

    def test_payload_signature_and_digest_changes_fail_closed(self):
        for field, value in (("payload", "e30="), ("signature", "AAAA"), ("digest", "f" * 64)):
            with self.subTest(field=field):
                env = self.envelope()
                env[field] = value
                self.assertEqual(self.check(env)["status"], "HOLD")

    def test_signed_scope_path_digest_revision_mismatch(self):
        for field, value in (("path", "other/model.safetensors"), ("sha256", "c" * 64),
                             ("revision", "9" * 40)):
            with self.subTest(field=field):
                body = copy.deepcopy(self.body)
                body["binding"]["artifact"][field] = value
                result = self.check(self.envelope(body=body))
                self.assertEqual(result["status"], "HOLD")
                self.assertEqual(result["receipt_authentication"], "VALID_FOR_SUPPLIED_KEY")

    def test_signed_but_stale_or_failed(self):
        for field, value in (("observed_at", "2026-12-26T18:55:00Z"), ("status", "FAILED")):
            with self.subTest(field=field):
                body = copy.deepcopy(self.body)
                body[field] = value
                self.assertEqual(self.check(self.envelope(body=body))["status"], "HOLD")

    def test_missing_digest_malformed_and_oversized(self):
        missing = self.envelope(); del missing["digest"]
        extra = self.envelope(); extra["public_key"] = "untrusted"
        large = self.envelope(); large["payload"] = "A" * (MAX_PAYLOAD_B64 + 1)
        for env in (None, [], {}, missing, extra, large):
            with self.subTest():
                self.assertEqual(self.check(env)["status"], "HOLD")


class OptionalDependencyTests(unittest.TestCase):
    def test_missing_verifier_fails_closed_without_core_import_failure(self):
        original = builtins.__import__
        def missing(name, *args, **kwargs):
            if name == "szl_receipt.receipt":
                raise ModuleNotFoundError("synthetic absent verifier")
            return original(name, *args, **kwargs)
        envelope = {"payloadType": "synthetic", "payload": "e30=", "signature": "AAAA",
                    "signed": True, "digest": "a" * 64, "algo": "ECDSA-P256-SHA256"}
        with patch("builtins.__import__", side_effect=missing):
            result = validate_signed_artifact_binding({}, envelope, expected_public_key_pem="synthetic",
                as_of=NOW, max_receipt_age=timedelta(hours=1))
        self.assertEqual(result["reason_codes"], ["CANONICAL_VERIFIER_UNAVAILABLE"])
        self.assertFalse(result["production_authority"])
        self.assertEqual(result["receipt_authentication"], "NOT_VERIFIED")


if __name__ == "__main__":
    unittest.main()
