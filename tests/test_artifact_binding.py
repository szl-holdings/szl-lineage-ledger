import copy
from datetime import datetime, timedelta, timezone
import json
import unittest

from szl_lineage_ledger.artifact_binding import (
    RECEIPT_SCHEMA, SELECTION_SCHEMA, validate_artifact_binding,
)

NOW = datetime(2026, 12, 27, 19, 0, tzinfo=timezone.utc)
MAX_AGE = timedelta(hours=1)


def selection():
    return {
        "schema": SELECTION_SCHEMA,
        "binding": {
            "artifact": {
                "repo_id": "synthetic/model",
                "revision": "a" * 40,
                "path": "merged/model.safetensors",
                "sha256": "b" * 64,
            },
            "base": {"repo_id": "synthetic/base", "revision": "c" * 40},
            "tokenizer": {"repo_id": "synthetic/tokenizer", "revision": "d" * 40},
            "evaluation_scope": {
                "suite_id": "scope-v1",
                "suite_sha256": "e" * 64,
                "dataset": {"repo_id": "synthetic/eval", "revision": "f" * 40},
                "split": "heldout",
            },
        },
    }


def receipt(selected=None):
    selected = selected if selected is not None else selection()
    return {
        "schema": RECEIPT_SCHEMA,
        "binding": copy.deepcopy(selected["binding"]),
        "observed_at": "2026-12-27T18:30:00Z",
        "status": "PASSED_SCOPE",
    }


def validate(selected, evaluated, as_of=NOW, max_age=MAX_AGE):
    return validate_artifact_binding(
        selected, evaluated, as_of=as_of, max_receipt_age=max_age,
    )


class ArtifactBindingTests(unittest.TestCase):
    def assert_not_authority(self, result):
        self.assertEqual(result["receipt_authentication"], "NOT_VERIFIED")
        self.assertEqual(result["artifact_bytes"], "NOT_VERIFIED")
        self.assertIs(result["production_authority"], False)

    def assert_hold(self, result, reason):
        self.assertEqual(result["status"], "HOLD")
        self.assertEqual(result["reason_codes"], [reason])
        self.assert_not_authority(result)

    def test_exact_match_remains_unverified_not_authorized(self):
        result = validate(selection(), receipt())
        self.assertEqual(result["status"], "STRUCTURALLY_MATCHED_UNVERIFIED")
        self.assertEqual(result["reason_codes"], [])
        self.assert_not_authority(result)

    def test_cross_artifact_and_revision_receipts_do_not_transfer(self):
        for field, changed in (
            ("repo_id", "synthetic/sister"),
            ("revision", "1" * 40),
            ("path", "adapter/adapter_model.safetensors"),
            ("sha256", "2" * 64),
        ):
            with self.subTest(field=field):
                evaluated = receipt()
                evaluated["binding"]["artifact"][field] = changed
                self.assert_hold(validate(selection(), evaluated), "ARTIFACT_BINDING_MISMATCH")

    def test_reuse_after_selected_digest_change_is_rejected(self):
        old_receipt = receipt()
        chosen = selection()
        chosen["binding"]["artifact"]["sha256"] = "3" * 64
        self.assert_hold(validate(chosen, old_receipt), "ARTIFACT_BINDING_MISMATCH")

    def test_base_and_tokenizer_each_require_exact_identity_and_revision(self):
        for part in ("base", "tokenizer"):
            for field, changed in (("repo_id", "synthetic/other"), ("revision", "4" * 40)):
                with self.subTest(part=part, field=field):
                    evaluated = receipt()
                    evaluated["binding"][part][field] = changed
                    self.assert_hold(
                        validate(selection(), evaluated), part.upper() + "_BINDING_MISMATCH",
                    )

    def test_scope_identity_digest_split_and_dataset_are_exact(self):
        for field, changed in (
            ("suite_id", "scope-v2"),
            ("suite_sha256", "5" * 64),
            ("split", "train"),
            ("dataset", {"repo_id": "synthetic/eval", "revision": "6" * 40}),
            ("dataset", {"repo_id": "synthetic/other-eval", "revision": "f" * 40}),
        ):
            with self.subTest(field=field, value=changed):
                evaluated = receipt()
                evaluated["binding"]["evaluation_scope"][field] = changed
                self.assert_hold(validate(selection(), evaluated), "EVALUATION_SCOPE_MISMATCH")

    def test_floating_missing_or_unknown_pin_rejected_in_both_documents(self):
        for part in ("artifact", "base", "tokenizer"):
            for bad in ("main", "main@merge-time", "UNKNOWN", None, "0" * 40, "A" * 40):
                with self.subTest(part=part, pin=bad):
                    chosen = selection()
                    chosen["binding"][part]["revision"] = bad
                    self.assert_hold(
                        validate(chosen, receipt()), "SELECTION_INVALID_" + part.upper() + "_IDENTITY",
                    )
                    evaluated = receipt()
                    evaluated["binding"][part]["revision"] = bad
                    self.assert_hold(
                        validate(selection(), evaluated), "RECEIPT_INVALID_" + part.upper() + "_IDENTITY",
                    )

    def test_unknown_or_malformed_scope_is_held(self):
        for field, bad in (
            ("split", "UNKNOWN"), ("suite_id", "pending"),
            ("suite_sha256", None), ("dataset", {"repo_id": "synthetic/eval", "revision": "main"}),
        ):
            with self.subTest(field=field):
                evaluated = receipt()
                evaluated["binding"]["evaluation_scope"][field] = bad
                self.assert_hold(validate(selection(), evaluated), "RECEIPT_INVALID_EVALUATION_SCOPE")

    def test_paths_and_digests_reject_ambiguous_or_invalid_values(self):
        for field, values in (
            ("path", ("../weights.bin", "/weights.bin", "a//weights.bin", "./weights.bin",
                      "a\\weights.bin", "https://example.invalid/model", None, "a/../model")),
            ("sha256", ("UNKNOWN", "0" * 64, "A" * 64, "b" * 63, None, 2)),
        ):
            for bad in values:
                with self.subTest(field=field, value=bad):
                    evaluated = receipt()
                    evaluated["binding"]["artifact"][field] = bad
                    self.assert_hold(
                        validate(selection(), evaluated), "RECEIPT_INVALID_ARTIFACT_PATH_OR_DIGEST",
                    )

    def test_repo_ids_and_case_are_not_coerced(self):
        evaluated = receipt()
        evaluated["binding"]["artifact"]["repo_id"] = "Synthetic/model"
        self.assert_hold(validate(selection(), evaluated), "ARTIFACT_BINDING_MISMATCH")
        for bad in ("model", "/model", "synthetic/../model", "synthetic/..", "https://x/y", None):
            with self.subTest(repo=bad):
                evaluated = receipt()
                evaluated["binding"]["artifact"]["repo_id"] = bad
                self.assert_hold(validate(selection(), evaluated), "RECEIPT_INVALID_ARTIFACT_IDENTITY")

    def test_missing_and_non_object_receipts_do_not_qualify(self):
        self.assert_hold(validate(selection(), None), "RECEIPT_MISSING")
        for bad in ({}, [], "receipt", 42, {"schema": RECEIPT_SCHEMA, "binding": {}}):
            with self.subTest(value=bad):
                self.assert_hold(validate(selection(), bad), "INVALID_RECEIPT_SCHEMA")
        for bad in (None, [], {}, {"schema": SELECTION_SCHEMA, "binding": None}):
            with self.subTest(selection=bad):
                expected = "SELECTION_INVALID_BINDING_FIELDS" if isinstance(bad, dict) and bad.get("schema") else "INVALID_SELECTION_SCHEMA"
                self.assert_hold(validate(bad, receipt()), expected)

    def test_known_nonpassing_and_invalid_status_are_held(self):
        for state in ("FAILED", "NOT_RUN", "UNKNOWN", "PASSED_SCOPE_ISH", None, False, []):
            with self.subTest(state=state):
                evaluated = receipt()
                evaluated["status"] = state
                expected = "RECEIPT_NOT_PASSED_SCOPE" if state in ("FAILED", "NOT_RUN", "UNKNOWN") else "INVALID_RECEIPT_STATUS"
                self.assert_hold(validate(selection(), evaluated), expected)

    def test_freshness_window_boundary_and_stale_replay(self):
        evaluated = receipt()
        evaluated["observed_at"] = "2026-12-27T18:00:00Z"
        self.assertEqual(validate(selection(), evaluated)["status"], "STRUCTURALLY_MATCHED_UNVERIFIED")
        evaluated["observed_at"] = "2026-12-27T17:59:59.999999Z"
        self.assert_hold(validate(selection(), evaluated), "RECEIPT_STALE")
        evaluated["observed_at"] = "2026-12-27T19:00:00.000001Z"
        self.assert_hold(validate(selection(), evaluated), "RECEIPT_FROM_FUTURE")

    def test_invalid_timestamps_and_policy_do_not_qualify(self):
        for stamp in ("UNKNOWN", "2026-02-30T01:00:00Z", "2026-12-27T18:00:00",
                      "2026-12-27T18:00:00+00:00", None, 1):
            with self.subTest(stamp=stamp):
                evaluated = receipt()
                evaluated["observed_at"] = stamp
                self.assert_hold(validate(selection(), evaluated), "INVALID_RECEIPT_TIMESTAMP")
        for as_of, age in (
            (datetime(2026, 12, 27), MAX_AGE), (None, MAX_AGE),
            (NOW, timedelta(0)), (NOW, timedelta(seconds=-1)), (NOW, True),
            (NOW.astimezone(timezone(timedelta(hours=1))), MAX_AGE),
        ):
            with self.subTest(as_of=as_of, age=age):
                self.assert_hold(validate(selection(), receipt(), as_of, age), "INVALID_FRESHNESS_POLICY")

    def test_extra_authority_fields_or_v1_receipts_fail_closed(self):
        for field, value in (("receipt_authentication", "VERIFIED"), ("artifact_bytes", "VERIFIED"),
                             ("production_authority", True), ("signature", "fake")):
            evaluated = receipt()
            evaluated[field] = value
            self.assert_hold(validate(selection(), evaluated), "INVALID_RECEIPT_SCHEMA")
        evaluated = receipt()
        evaluated["schema"] = "szl.model-qualification/v1"
        self.assert_hold(validate(selection(), evaluated), "INVALID_RECEIPT_SCHEMA")

    def test_nested_missing_or_extra_fields_fail_closed(self):
        for part in ("artifact", "base", "tokenizer", "evaluation_scope"):
            evaluated = receipt()
            del evaluated["binding"][part]
            self.assert_hold(validate(selection(), evaluated), "RECEIPT_INVALID_BINDING_FIELDS")
        evaluated = receipt()
        evaluated["binding"]["artifact"]["proof"] = "provider metadata"
        self.assert_hold(validate(selection(), evaluated), "RECEIPT_INVALID_ARTIFACT_IDENTITY")

    def test_static_result_does_not_echo_raw_inputs_or_mutate_documents(self):
        chosen, evaluated = selection(), receipt()
        evaluated["binding"]["artifact"]["repo_id"] = "sensitiveinvalidvalue"
        chosen_copy, receipt_copy = copy.deepcopy(chosen), copy.deepcopy(evaluated)
        result = validate(chosen, evaluated)
        self.assertNotIn("sensitiveinvalidvalue", json.dumps(result))
        self.assertEqual(chosen, chosen_copy)
        self.assertEqual(evaluated, receipt_copy)


if __name__ == "__main__":
    unittest.main()
