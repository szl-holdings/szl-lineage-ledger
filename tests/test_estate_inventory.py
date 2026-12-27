import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

SCRIPT_DIR = Path(__file__).resolve().parent
if SCRIPT_DIR.name == "tests":
    SCRIPT_DIR = SCRIPT_DIR.parent / "scripts"
sys.path.insert(0, str(SCRIPT_DIR))
import build_estate_inventory as inventory


OBSERVED = "2026-12-25T14:00:00Z"


def revision(name):
    return hashlib.sha256(name.encode("utf-8")).hexdigest()[:40]


def asset(name, tags, visibility="public"):
    rev = revision(name)
    return {
        "asset_id": f"hf_model:SZLHOLDINGS/{name}",
        "asset_type": "hf_model",
        "namespace": "SZLHOLDINGS",
        "name": name,
        "external_id": name,
        "visibility": visibility,
        "lifecycle": "PRESENT",
        "observed_at": OBSERVED,
        "evidence_path": f"hf/hf_inventory.json# kinds.model.items[{name}]",
        "facts": {"tags": tags, "sha": rev},
        "revision": {
            "kind": "hf_revision", "revision": rev,
            "digest_sha256": None, "digest_filename": None,
        },
    }


def snapshot(assets=None):
    rows = assets if assets is not None else [
        asset("adapter-one", ["szl-kind:adapter", "safetensors"]),
        asset("card-two", ["szl-kind:card-only"], "private"),
    ]
    doc = {
        "meta": {
            "schema_version": 1,
            "tool_version": "test",
            "observed": {"hf": OBSERVED},
            "raw_sha256": {},
        },
        "assets": rows,
        "bindings": [],
        "candidate_refs": [],
        "coverage": [{
            "source": "hf", "asset_type": "hf_model",
            "expected": len(rows), "ingested": len(rows), "missing": 0,
            "listing_authoritative": True, "detail": {},
            "evidence": "hf/hf_inventory.json#overview_counts",
        }],
    }
    resign(doc)
    return doc


def resign(doc):
    doc["meta"]["snapshot_sha256"] = inventory.snapshot_digest(doc)
    return doc


def build(doc, files=None, qualification_doc=None, pin=None):
    expected = pin or doc["meta"]["snapshot_sha256"]
    return inventory.build_inventory(
        doc,
        files,
        qualification_doc,
        expected_snapshot_sha256=expected,
    )


def file_doc(rows):
    return {
        "schema": "szl.hf.file-observations/v1",
        "observed_at": OBSERVED,
        "assets": rows,
    }


def qualification_doc(rows):
    return {
        "schema": "szl.model-qualification/v1",
        "observed_at": OBSERVED,
        "assets": rows,
    }


def file_row(model, files, local_files=None, complete=True, exclusion_attested=False):
    row = {
        "asset_id": model["asset_id"],
        "revision": model["revision"]["revision"],
        "file_list_complete": complete,
        "evidence_path": "hf/files.json#" + model["asset_id"] if complete else None,
        "files": files,
        "local_files": local_files or [],
    }
    if exclusion_attested:
        row["unrecognized_files_exclusion_attested"] = True
        row["exclusion_evidence_path"] = "hf/exclusions.json#" + model["asset_id"]
    return row


def local_file(path, local_path, expected_sha256=None, evidence=True):
    row = {"path": path, "local_path": str(local_path)}
    if expected_sha256 is not None:
        row["expected_sha256"] = expected_sha256
    if expected_sha256 is not None and evidence:
        row["expected_evidence_path"] = "local/sha256.json#" + path
    return row


def run_cli(snapshot_path, output_json, output_md, pin):
    return subprocess.run(
        [
            sys.executable,
            str(Path(inventory.__file__).resolve()),
            "--registry-snapshot", str(snapshot_path),
            "--expected-snapshot-sha256", pin,
            "--output-json", str(output_json),
            "--output-md", str(output_md),
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )


class InventoryTests(unittest.TestCase):
    def test_deterministic_and_dimensions_stay_separate(self):
        doc = snapshot()
        first = build(doc)
        second = build(copy.deepcopy(doc))
        self.assertEqual(first, second)
        self.assertEqual(first["provider_model_entries"], 2)
        self.assertIsNone(first["trained_model_count"])
        self.assertEqual(first["counts"]["visibility"], {"private": 1, "public": 1})
        self.assertEqual(first["counts"]["artifact_kind"], {"adapter": 1, "card-only": 1})
        self.assertEqual(first["counts"]["artifact_bytes"], {"UNKNOWN": 2})
        self.assertEqual(
            {row["artifact_bytes"]["scope"] for row in first["models"]},
            {"NOT_OBSERVED"},
        )
        self.assertEqual(first["counts"]["training"], {"UNKNOWN": 2})
        self.assertEqual(first["counts"]["evaluation"], {"UNKNOWN": 2})
        self.assertEqual(first["counts"]["serving"], {"UNKNOWN": 2})
        self.assertEqual(first["models"][0]["lifecycle"], "PRESENT")

    def test_snapshot_digest_mismatch_fails_closed(self):
        doc = snapshot()
        doc["assets"][0]["facts"]["tags"] = ["szl-kind:full-weights"]
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            build(doc)

    def test_resigned_tampering_fails_the_authorized_pin(self):
        doc = snapshot()
        authorized_pin = doc["meta"]["snapshot_sha256"]
        doc["assets"][0]["facts"]["tags"] = ["szl-kind:full-weights"]
        resign(doc)
        with self.assertRaisesRegex(ValueError, "authorized digest pin"):
            build(doc, pin=authorized_pin)

    def test_authorized_digest_pin_is_required(self):
        doc = snapshot()
        with self.assertRaisesRegex(ValueError, "authorized snapshot digest pin"):
            inventory.build_inventory(doc, expected_snapshot_sha256="")

    def test_non_present_lifecycle_fails_authoritative_inventory(self):
        doc = snapshot()
        doc["assets"][0]["lifecycle"] = "COVERAGE_GAP"
        resign(doc)
        with self.assertRaisesRegex(ValueError, "non-PRESENT"):
            build(doc)

    def test_incomplete_coverage_fails_closed(self):
        doc = snapshot()
        doc["coverage"][0]["listing_authoritative"] = False
        resign(doc)
        with self.assertRaisesRegex(ValueError, "coverage"):
            build(doc)

    def test_boolean_coverage_count_fails_closed(self):
        doc = snapshot()
        doc["coverage"][0]["missing"] = False
        resign(doc)
        with self.assertRaisesRegex(ValueError, "counts must be integers"):
            build(doc)

    def test_malformed_observations_fail_closed(self):
        doc = snapshot()
        doc["meta"]["observed"] = []
        resign(doc)
        with self.assertRaisesRegex(ValueError, "observations must be an object"):
            build(doc)

    def test_empty_file_evidence_document_is_rejected(self):
        doc = snapshot()
        for empty in ({}, []):
            with self.subTest(empty=empty):
                with self.assertRaisesRegex(ValueError, "unsupported evidence schema"):
                    build(doc, files=empty)

    def test_empty_qualification_evidence_document_is_rejected(self):
        doc = snapshot()
        for empty in ({}, []):
            with self.subTest(empty=empty):
                with self.assertRaisesRegex(ValueError, "unsupported evidence schema"):
                    build(doc, qualification_doc=empty)

    def test_duplicate_case_insensitive_identity_fails_closed(self):
        rows = [asset("Same-Name", ["szl-kind:adapter"]), asset("same-name", ["szl-kind:adapter"])]
        doc = snapshot(rows)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            build(doc)

    def test_unpinned_revision_fails_closed(self):
        row = asset("unpinned", ["szl-kind:adapter"])
        row["revision"]["revision"] = "main"
        doc = snapshot([row])
        with self.assertRaisesRegex(ValueError, "malformed"):
            build(doc)

    def test_conflicting_provider_kind_tags_are_unknown(self):
        doc = snapshot([asset("conflict", ["szl-kind:adapter", "szl-kind:card-only"])])
        result = build(doc)
        row = result["models"][0]
        self.assertEqual(row["artifact_kind"]["status"], "UNKNOWN")
        self.assertIn("CONFLICTING_PROVIDER_ARTIFACT_KIND_TAGS", row["flags"])

    def test_malformed_facts_fail_closed(self):
        doc = snapshot()
        doc["assets"][0]["facts"] = []
        resign(doc)
        with self.assertRaisesRegex(ValueError, "facts must be an object"):
            build(doc)

    def test_malformed_tags_fail_closed(self):
        doc = snapshot()
        doc["assets"][0]["facts"]["tags"] = {}
        resign(doc)
        with self.assertRaisesRegex(ValueError, "tags must be a list"):
            build(doc)

    def test_provider_lfs_oid_is_listed_not_verified(self):
        doc = snapshot()
        model = doc["assets"][0]
        files = file_doc([file_row(model, [{
            "path": "adapter_model.safetensors", "provider_lfs_oid": "a" * 64,
        }])])
        result = build(doc, files)
        row = next(row for row in result["models"] if row["asset_id"] == model["asset_id"])
        self.assertEqual(row["artifact_bytes"]["status"], "LISTED")
        self.assertEqual(
            row["artifact_bytes"]["scope"],
            "RECOGNIZED_MODEL_WEIGHT_OR_ARRAY_FILES_NO_EXCLUSIONS_REQUIRED",
        )
        self.assertEqual(row["artifact_bytes"]["provider_lfs_oid_file_count"], 1)
        self.assertEqual(row["artifact_bytes"]["local_verified_file_count"], 0)

    def test_local_sha256_verifies_against_independent_expected_not_provider_oid(self):
        doc = snapshot()
        model = doc["assets"][0]
        with tempfile.TemporaryDirectory() as tmp:
            local = Path(tmp) / "adapter.bin"
            payload = b"bounded-test-weight-bytes"
            local.write_bytes(payload)
            digest = hashlib.sha256(payload).hexdigest()
            path = "adapter_model.safetensors"
            files = file_doc([file_row(
                model,
                [{"path": path, "provider_lfs_oid": "0" * 64}],
                [local_file(path, local, digest)],
            )])
            result = build(doc, files)
            row = next(row for row in result["models"] if row["asset_id"] == model["asset_id"])
            self.assertEqual(row["artifact_bytes"]["status"], "VERIFIED")
            self.assertEqual(
                row["artifact_bytes"]["basis"],
                "LOCAL_SHA256_MATCHES_INDEPENDENT_EXPECTED_FOR_ALL_RECOGNIZED_ARTIFACTS",
            )
            self.assertEqual(row["artifact_bytes"]["local_verified_file_count"], 1)
            self.assertNotIn(str(local), json.dumps(result))

    def test_provider_oid_matching_local_bytes_is_still_only_listed(self):
        doc = snapshot()
        model = doc["assets"][0]
        with tempfile.TemporaryDirectory() as tmp:
            local = Path(tmp) / "adapter.bin"
            payload = b"bytes"
            local.write_bytes(payload)
            digest = hashlib.sha256(payload).hexdigest()
            path = "adapter_model.safetensors"
            files = file_doc([file_row(
                model,
                [{"path": path, "provider_lfs_oid": digest}],
                [local_file(path, local)],
            )])
            result = build(doc, files)
            row = next(row for row in result["models"] if row["asset_id"] == model["asset_id"])
            self.assertEqual(row["artifact_bytes"]["status"], "LISTED")
            self.assertEqual(row["artifact_bytes"]["local_verified_file_count"], 0)
            self.assertIn("LOCAL_EXPECTED_SHA256_MISSING:" + path, row["flags"])

    def test_local_hash_mismatch_is_invalid_even_when_provider_oid_matches(self):
        doc = snapshot()
        model = doc["assets"][0]
        with tempfile.TemporaryDirectory() as tmp:
            local = Path(tmp) / "adapter.bin"
            payload = b"actual"
            local.write_bytes(payload)
            provider_oid = hashlib.sha256(payload).hexdigest()
            path = "adapter_model.safetensors"
            files = file_doc([file_row(
                model,
                [{"path": path, "provider_lfs_oid": provider_oid}],
                [local_file(path, local, "0" * 64)],
            )])
            result = build(doc, files)
            row = next(row for row in result["models"] if row["asset_id"] == model["asset_id"])
            self.assertEqual(row["artifact_bytes"]["status"], "INVALID")
            self.assertEqual(
                row["artifact_bytes"]["basis"],
                "LOCAL_SHA256_MISMATCH_INDEPENDENT_EXPECTED",
            )
            self.assertEqual(row["artifact_bytes"]["local_invalid_file_count"], 1)

    def test_partial_local_verification_remains_listed(self):
        doc = snapshot()
        model = doc["assets"][0]
        with tempfile.TemporaryDirectory() as tmp:
            local = Path(tmp) / "one.bin"
            payload = b"one"
            local.write_bytes(payload)
            digest = hashlib.sha256(payload).hexdigest()
            files = file_doc([file_row(
                model,
                [
                    {"path": "one.safetensors", "provider_lfs_oid": "a" * 64},
                    {"path": "two.safetensors", "provider_lfs_oid": "b" * 64},
                ],
                [local_file("one.safetensors", local, digest)],
            )])
            result = build(doc, files)
            row = next(row for row in result["models"] if row["asset_id"] == model["asset_id"])
            self.assertEqual(row["artifact_bytes"]["status"], "LISTED")
            self.assertEqual(row["artifact_bytes"]["local_verified_file_count"], 1)
            self.assertIn("ONLY_A_SUBSET_OF_ARTIFACT_BYTES_VERIFIED", row["flags"])

    def test_expected_hash_without_evidence_path_is_not_verified(self):
        doc = snapshot()
        model = doc["assets"][0]
        with tempfile.TemporaryDirectory() as tmp:
            local = Path(tmp) / "adapter.bin"
            payload = b"bytes"
            local.write_bytes(payload)
            digest = hashlib.sha256(payload).hexdigest()
            path = "adapter_model.safetensors"
            files = file_doc([file_row(
                model,
                [{"path": path, "provider_lfs_oid": "not-sha256"}],
                [local_file(path, local, digest, evidence=False)],
            )])
            result = build(doc, files)
            row = next(row for row in result["models"] if row["asset_id"] == model["asset_id"])
            self.assertEqual(row["artifact_bytes"]["status"], "LISTED")
            self.assertIn("LOCAL_EXPECTED_HASH_EVIDENCE_MISSING:" + path, row["flags"])
            self.assertIn("LOCAL_ARTIFACT_BYTES_NOT_VERIFIED", row["flags"])
            self.assertNotIn("ONLY_A_SUBSET_OF_ARTIFACT_BYTES_VERIFIED", row["flags"])

    def test_unrecognized_files_block_verification_without_exclusion_attestation(self):
        doc = snapshot()
        model = doc["assets"][0]
        with tempfile.TemporaryDirectory() as tmp:
            local = Path(tmp) / "adapter.bin"
            payload = b"bytes"
            local.write_bytes(payload)
            digest = hashlib.sha256(payload).hexdigest()
            path = "adapter_model.safetensors"
            files = file_doc([file_row(
                model,
                [{"path": path, "provider_lfs_oid": "0" * 64}, {"path": "README.md"}],
                [local_file(path, local, digest)],
            )])
            result = build(doc, files)
            row = next(row for row in result["models"] if row["asset_id"] == model["asset_id"])
            self.assertEqual(row["artifact_bytes"]["status"], "LISTED")
            self.assertEqual(row["artifact_bytes"]["basis"], "VERIFICATION_SCOPE_NOT_ATTESTED")
            self.assertEqual(
                row["artifact_bytes"]["scope"],
                "RECOGNIZED_MODEL_WEIGHT_OR_ARRAY_FILES_EXCLUSIONS_NOT_ATTESTED",
            )
            self.assertFalse(row["artifact_bytes"]["verification_scope_attested"])
            self.assertIn("UNRECOGNIZED_FILES_EXCLUSION_NOT_ATTESTED", row["flags"])
            self.assertNotIn("ONLY_A_SUBSET_OF_ARTIFACT_BYTES_VERIFIED", row["flags"])

    def test_attested_exclusions_allow_scoped_verification(self):
        doc = snapshot()
        model = doc["assets"][0]
        with tempfile.TemporaryDirectory() as tmp:
            local = Path(tmp) / "adapter.bin"
            payload = b"bytes"
            local.write_bytes(payload)
            digest = hashlib.sha256(payload).hexdigest()
            path = "adapter_model.safetensors"
            files = file_doc([file_row(
                model,
                [{"path": path, "provider_lfs_oid": "0" * 64}, {"path": "README.md"}],
                [local_file(path, local, digest)],
                exclusion_attested=True,
            )])
            result = build(doc, files)
            row = next(row for row in result["models"] if row["asset_id"] == model["asset_id"])
            self.assertEqual(row["artifact_bytes"]["status"], "VERIFIED")
            self.assertEqual(
                row["artifact_bytes"]["scope"],
                "RECOGNIZED_MODEL_WEIGHT_OR_ARRAY_FILES_WITH_ATTESTED_EXCLUSIONS",
            )
            self.assertTrue(row["artifact_bytes"]["verification_scope_attested"])
            self.assertEqual(row["artifact_bytes"]["unrecognized_file_count"], 1)

    def test_unrecognized_files_without_recognized_artifacts_are_unknown(self):
        doc = snapshot()
        model = doc["assets"][0]
        files = file_doc([file_row(model, [{"path": "README.md"}])])
        result = build(doc, files)
        row = next(row for row in result["models"] if row["asset_id"] == model["asset_id"])
        self.assertEqual(row["artifact_bytes"]["status"], "UNKNOWN")
        self.assertIn("UNRECOGNIZED_FILES_EXCLUSION_NOT_ATTESTED", row["flags"])

    def test_attested_exclusion_allows_missing_for_recognized_scope(self):
        doc = snapshot()
        model = doc["assets"][0]
        files = file_doc([file_row(
            model, [{"path": "README.md"}], exclusion_attested=True,
        )])
        result = build(doc, files)
        row = next(row for row in result["models"] if row["asset_id"] == model["asset_id"])
        self.assertEqual(row["artifact_bytes"]["status"], "MISSING")

    def test_authoritative_empty_file_list_is_missing(self):
        doc = snapshot()
        model = doc["assets"][0]
        files = file_doc([file_row(model, [])])
        result = build(doc, files)
        row = next(row for row in result["models"] if row["asset_id"] == model["asset_id"])
        self.assertEqual(row["artifact_bytes"]["status"], "MISSING")

    def test_exclusion_attestation_requires_evidence_path(self):
        doc = snapshot()
        model = doc["assets"][0]
        row = file_row(model, [{"path": "README.md"}], exclusion_attested=True)
        row["exclusion_evidence_path"] = ""
        with self.assertRaisesRegex(ValueError, "exclusion_evidence_path"):
            build(doc, file_doc([row]))

    def test_exclusion_evidence_without_attestation_is_rejected(self):
        doc = snapshot()
        model = doc["assets"][0]
        row = file_row(model, [{"path": "README.md"}])
        row["exclusion_evidence_path"] = "hf/exclusions.json#unexpected"
        with self.assertRaisesRegex(ValueError, "requires an exclusion attestation"):
            build(doc, file_doc([row]))

    def test_malformed_local_files_fail_closed(self):
        doc = snapshot()
        model = doc["assets"][0]
        row = file_row(model, [{"path": "adapter_model.safetensors"}])
        row["local_files"] = {}
        with self.assertRaisesRegex(ValueError, "local_files must be a list"):
            build(doc, file_doc([row]))

    def test_revision_mismatched_file_evidence_is_rejected(self):
        doc = snapshot()
        model = doc["assets"][0]
        row = file_row(model, [])
        row["revision"] = "0" * 40
        with self.assertRaisesRegex(ValueError, "revision-mismatched"):
            build(doc, file_doc([row]))

    def test_duplicate_local_evidence_is_rejected(self):
        doc = snapshot()
        model = doc["assets"][0]
        with tempfile.TemporaryDirectory() as tmp:
            local = Path(tmp) / "adapter.bin"
            payload = b"bytes"
            local.write_bytes(payload)
            digest = hashlib.sha256(payload).hexdigest()
            local_row = {"path": "adapter_model.safetensors", "local_path": str(local)}
            files = file_doc([file_row(
                model,
                [{"path": "adapter_model.safetensors", "provider_lfs_oid": digest}],
                [local_row, local_row],
            )])
            with self.assertRaisesRegex(ValueError, "duplicate local"):
                build(doc, files)

    def mixed_layout_result(self, paths, *, complete=True, malformed=False):
        model = asset("layout", ["szl-kind:adapter"])
        doc = snapshot([model])
        row = file_row(model, [
            {"path": path, "provider_lfs_oid": "a" * 64}
            for path in paths
        ], complete=complete)
        qual = {
            "asset_id": model["asset_id"],
            "revision": model["revision"]["revision"],
            **{
                field: {
                    "status": status,
                    "evidence_path": "synthetic/receipt.json#" + field,
                    "observed_at": OBSERVED,
                }
                for field, status in (
                    ("artifact_kind", "adapter"),
                    ("training", "COMPLETED"),
                    ("evaluation", "PASSED_SCOPE"),
                    ("serving", "QUALIFIED"),
                )
            },
        }
        if malformed:
            del qual["serving"]["observed_at"]
        return build(doc, file_doc([row]), qualification_doc([qual]))

    def assert_mixed_quarantined(self, result, byte_state):
        row = result["models"][0]
        self.assertEqual(result["provider_model_entries"], 1)
        self.assertEqual(row["artifact_kind"], {
            "status": "UNKNOWN", "basis": "MIXED_ARTIFACT_LAYOUT_CANDIDATE",
        })
        self.assertEqual(row["artifact_bytes"]["status"], byte_state)
        for field in ("training", "evaluation", "serving"):
            self.assertEqual(row[field], {
                "status": "UNKNOWN", "basis": "ARTIFACT_SCOPE_UNRESOLVED",
            })
            self.assertEqual(result["counts"][field], {"UNKNOWN": 1})
        self.assertIn("MIXED_ARTIFACT_LAYOUT_CANDIDATE", row["flags"])
        self.assertIn("ARTIFACT_SCOPED_QUALIFICATION_REQUIRED", row["flags"])

    def test_mixed_adapter_and_checkpoint_do_not_borrow_v1_qualification(self):
        self.assert_mixed_quarantined(self.mixed_layout_result([
            "adapter_model.safetensors",
            "adapter-unsloth/adapter_model.safetensors",
            "model.safetensors",
        ]), "LISTED")

    def test_adapter_and_sharded_checkpoint_are_mixed(self):
        self.assert_mixed_quarantined(self.mixed_layout_result([
            "lora/adapter_model.bin",
            "model-00001-of-00002.safetensors",
            "model-00002-of-00002.safetensors",
        ]), "LISTED")

    def test_two_adapter_roots_are_mixed_even_without_checkpoint(self):
        self.assert_mixed_quarantined(self.mixed_layout_result([
            "first/adapter_model.safetensors",
            "second/adapter_model.safetensors",
        ]), "LISTED")

    def test_ordinary_checkpoint_and_adapter_shards_do_not_trigger_mixed(self):
        for paths in (
            ["model-00001-of-00002.safetensors", "model-00002-of-00002.safetensors"],
            ["adapters/adapter_model-00001-of-00002.safetensors",
             "adapters/adapter_model-00002-of-00002.safetensors"],
            ["pytorch_model-00001-of-00002.bin", "pytorch_model-00002-of-00002.bin"],
        ):
            with self.subTest(paths=paths):
                row = self.mixed_layout_result(paths)["models"][0]
                self.assertNotIn("MIXED_ARTIFACT_LAYOUT_CANDIDATE", row["flags"])
                self.assertEqual(row["artifact_kind"]["status"], "adapter")
                self.assertEqual(row["evaluation"]["status"], "PASSED_SCOPE")
                self.assertEqual(row["serving"]["status"], "QUALIFIED")

    def test_incomplete_list_with_mixed_hints_is_quarantined_not_verified(self):
        self.assert_mixed_quarantined(self.mixed_layout_result([
            "adapter_model.safetensors", "model.safetensors",
        ], complete=False), "UNKNOWN")

    def test_incomplete_list_without_mixed_hints_retains_existing_dimensions(self):
        row = self.mixed_layout_result([
            "adapter_model.safetensors",
        ], complete=False)["models"][0]
        self.assertNotIn("MIXED_ARTIFACT_LAYOUT_CANDIDATE", row["flags"])
        self.assertEqual(row["artifact_bytes"]["status"], "UNKNOWN")
        self.assertEqual(row["evaluation"]["status"], "PASSED_SCOPE")

    def test_mixed_layout_does_not_conceal_invalid_qualification(self):
        with self.assertRaisesRegex(ValueError, "serving requires observed_at"):
            self.mixed_layout_result([
                "adapter_model.safetensors", "model.safetensors",
            ], malformed=True)

    def test_mixed_layout_cli_json_and_markdown_show_hold(self):
        model = asset("layout", ["szl-kind:adapter"])
        doc = snapshot([model])
        files = file_doc([file_row(model, [
            {"path": "adapter_model.safetensors"},
            {"path": "model.safetensors"},
        ])])
        quals = qualification_doc([{
            "asset_id": model["asset_id"],
            "revision": model["revision"]["revision"],
            "evaluation": {
                "status": "PASSED_SCOPE",
                "evidence_path": "synthetic/receipt.json",
                "observed_at": OBSERVED,
            },
        }])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            snapshot_path, file_path, qual_path = (
                root / name for name in ("snapshot.json", "files.json", "quals.json")
            )
            for path, value in ((snapshot_path, doc), (file_path, files), (qual_path, quals)):
                path.write_text(json.dumps(value), encoding="utf-8")
            output_json, output_md = root / "out.json", root / "out.md"
            run = subprocess.run([
                sys.executable, str(Path(inventory.__file__).resolve()),
                "--registry-snapshot", str(snapshot_path),
                "--expected-snapshot-sha256", doc["meta"]["snapshot_sha256"],
                "--file-observations", str(file_path),
                "--qualification-evidence", str(qual_path),
                "--output-json", str(output_json),
                "--output-md", str(output_md),
            ], capture_output=True, text=True, check=False, timeout=30)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assert_mixed_quarantined(
                json.loads(output_json.read_text(encoding="utf-8")), "LISTED",
            )
            self.assertIn("MIXED_ARTIFACT_LAYOUT_CANDIDATE", output_md.read_text(encoding="utf-8"))

    def test_exact_revision_qualification_evidence(self):
        doc = snapshot()
        model = doc["assets"][0]
        qual = qualification_doc([{
            "asset_id": model["asset_id"],
            "revision": model["revision"]["revision"],
            "artifact_kind": {
                "status": "adapter", "evidence_path": "receipts/adapter.json#kind",
                "observed_at": OBSERVED,
            },
            "training": {
                "status": "COMPLETED", "evidence_path": "receipts/adapter.json#training",
                "observed_at": OBSERVED,
            },
            "evaluation": {
                "status": "PASSED_SCOPE", "evidence_path": "receipts/adapter.json#eval",
                "observed_at": OBSERVED,
            },
            "serving": {
                "status": "QUALIFIED", "evidence_path": "receipts/adapter.json#serving",
                "observed_at": OBSERVED,
            },
        }])
        result = build(doc, qualification_doc=qual)
        row = next(row for row in result["models"] if row["asset_id"] == model["asset_id"])
        self.assertEqual(row["training"]["status"], "COMPLETED")
        self.assertEqual(row["evaluation"]["status"], "PASSED_SCOPE")
        self.assertEqual(row["serving"]["status"], "QUALIFIED")
        self.assertEqual(row["artifact_kind"]["evidence_path"], "receipts/adapter.json#kind")

    def test_kind_evidence_conflict_is_not_silently_overwritten(self):
        doc = snapshot()
        model = doc["assets"][0]
        qual = qualification_doc([{
            "asset_id": model["asset_id"],
            "revision": model["revision"]["revision"],
            "artifact_kind": {
                "status": "full-checkpoint", "evidence_path": "receipts/other.json#kind",
                "observed_at": OBSERVED,
            },
        }])
        result = build(doc, qualification_doc=qual)
        row = next(row for row in result["models"] if row["asset_id"] == model["asset_id"])
        self.assertEqual(row["artifact_kind"]["status"], "UNKNOWN")
        self.assertIn("ARTIFACT_KIND_EVIDENCE_CONFLICT", row["flags"])

    def test_qualification_does_not_override_conflicting_provider_kind_tags(self):
        doc = snapshot([asset("conflict", ["szl-kind:adapter", "szl-kind:card-only"])])
        model = doc["assets"][0]
        qual = qualification_doc([{
            "asset_id": model["asset_id"],
            "revision": model["revision"]["revision"],
            "artifact_kind": {
                "status": "adapter", "evidence_path": "receipts/conflict.json#kind",
                "observed_at": OBSERVED,
            },
        }])
        result = build(doc, qualification_doc=qual)
        row = result["models"][0]
        self.assertEqual(row["artifact_kind"]["status"], "UNKNOWN")
        self.assertIn("CONFLICTING_PROVIDER_ARTIFACT_KIND_TAGS", row["flags"])
        self.assertIn("ARTIFACT_KIND_EVIDENCE_CONFLICT", row["flags"])

    def test_markdown_has_no_hardcoded_trained_model_claim(self):
        result = build(snapshot())
        text = inventory.render_markdown(result)
        self.assertIn("Provider model entries: **2**", text)
        self.assertIn("not a count of completed training runs", text)
        self.assertNotIn("339 models", text)
        self.assertNotIn("401 trained", text)

    def test_incomplete_file_list_is_unknown_not_missing_or_listed(self):
        doc = snapshot()
        model = doc["assets"][0]
        row = file_row(model, [{"path": "README.md"}], complete=False)
        result = build(doc, file_doc([row]))
        observed = next(row for row in result["models"] if row["asset_id"] == model["asset_id"])
        self.assertEqual(observed["artifact_bytes"]["status"], "UNKNOWN")
        self.assertEqual(
            observed["artifact_bytes"]["scope"],
            "FILE_LIST_COMPLETENESS_NOT_ATTESTED",
        )
        self.assertIn("FILE_LIST_NOT_AUTHORITATIVE", observed["flags"])

    def test_complete_file_list_requires_evidence_path(self):
        doc = snapshot()
        model = doc["assets"][0]
        row = file_row(model, [{"path": "README.md"}])
        row["evidence_path"] = ""
        with self.assertRaisesRegex(ValueError, "evidence_path"):
            build(doc, file_doc([row]))

    def test_output_pair_cleans_up_after_second_create_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            first = root / "first.json"
            second = root / "second.md"
            original_open = Path.open

            def fail_second(path, *args, **kwargs):
                if path == second:
                    raise OSError("simulated second create failure")
                return original_open(path, *args, **kwargs)

            with mock.patch.object(Path, "open", fail_second):
                with self.assertRaisesRegex(OSError, "simulated second create"):
                    inventory.write_new_pair([(first, "first"), (second, "second")])
            self.assertFalse(first.exists())
            self.assertFalse(second.exists())

    def test_output_pair_reports_incomplete_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            first = root / "first.json"
            second = root / "second.md"
            original_open = Path.open

            def fail_second(path, *args, **kwargs):
                if path == second:
                    raise OSError("simulated second create failure")
                return original_open(path, *args, **kwargs)

            with mock.patch.object(Path, "open", fail_second):
                with mock.patch.object(Path, "unlink", side_effect=OSError("simulated unlink failure")):
                    with self.assertRaisesRegex(OSError, "cleanup was incomplete"):
                        inventory.write_new_pair([(first, "first"), (second, "second")])
            self.assertTrue(first.exists())
            first.unlink()

    def test_cli_is_deterministic_and_refuses_overwrite(self):
        doc = snapshot()
        expected = build(doc)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "snapshot.json"
            output_json = root / "out" / "inventory.json"
            output_md = root / "out" / "inventory.md"
            source.write_text(json.dumps(doc), encoding="utf-8")
            first = run_cli(source, output_json, output_md, doc["meta"]["snapshot_sha256"])
            self.assertEqual(first.returncode, 0, first.stderr)
            self.assertEqual(json.loads(output_json.read_text(encoding="utf-8")), expected)
            self.assertEqual(output_md.read_text(encoding="utf-8"), inventory.render_markdown(expected))
            json_before = output_json.read_bytes()
            md_before = output_md.read_bytes()
            second = run_cli(source, output_json, output_md, doc["meta"]["snapshot_sha256"])
            self.assertEqual(second.returncode, 2)
            self.assertIn("fail-closed", second.stderr)
            self.assertEqual(output_json.read_bytes(), json_before)
            self.assertEqual(output_md.read_bytes(), md_before)

    def test_cli_rejects_identical_output_paths(self):
        doc = snapshot()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "snapshot.json"
            output = root / "inventory.out"
            source.write_text(json.dumps(doc), encoding="utf-8")
            result = run_cli(source, output, output, doc["meta"]["snapshot_sha256"])
            self.assertEqual(result.returncode, 2)
            self.assertIn("distinct", result.stderr)
            self.assertFalse(output.exists())

    def test_cli_invalid_snapshot_creates_no_outputs(self):
        doc = snapshot()
        doc["assets"][0]["facts"]["tags"] = ["szl-kind:full-weights"]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "snapshot.json"
            output_json = root / "inventory.json"
            output_md = root / "inventory.md"
            source.write_text(json.dumps(doc), encoding="utf-8")
            result = run_cli(source, output_json, output_md, doc["meta"]["snapshot_sha256"])
            self.assertEqual(result.returncode, 2)
            self.assertIn("digest mismatch", result.stderr)
            self.assertFalse(output_json.exists())
            self.assertFalse(output_md.exists())


if __name__ == "__main__":
    unittest.main()
