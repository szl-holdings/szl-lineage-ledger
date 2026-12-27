import hashlib
import io
import json
import unittest

from szl_lineage_ledger.checkpoint_bundle import validate_checkpoint_bundle, SCHEMA

REPO = "synthetic/example"
REV = "a" * 40


def sha(data):
    return hashlib.sha256(data).hexdigest()


def raw(value):
    return json.dumps(value, separators=(",", ":")).encode()


def record(path, data):
    return {"path": path, "size": len(data), "sha256": sha(data)}


class BundleTests(unittest.TestCase):
    def setUp(self):
        self.a, self.b = b"alpha", b"beta"
        self.index = raw({"metadata": {"total_size": 9}, "weight_map": {"x": "a.bin", "y": "a.bin", "z": "b.bin"}})
        self.manifest = {"schema": SCHEMA, "repo_id": REPO, "revision": REV,
                         "index": record("model.index.json", self.index),
                         "shards": [record("a.bin", self.a), record("b.bin", self.b)]}

    def evaluate(self, *, index=None, manifest=None, pin=None, repo=REPO, revision=REV, streams=None, **kwargs):
        index = self.index if index is None else index
        manifest = raw(self.manifest) if manifest is None else manifest
        result = validate_checkpoint_bundle(manifest, index, expected_manifest_sha256=sha(manifest) if pin is None else pin,
                                            expected_repo_id=repo, expected_revision=revision, streams=streams, **kwargs)
        self.assertFalse(result["production_authority"])
        self.assertEqual(result["signer_authorization"], "NOT_VERIFIED")
        return result

    def streams(self, a=None, b=None):
        return {"a.bin": io.BytesIO(self.a if a is None else a), "b.bin": io.BytesIO(self.b if b is None else b)}

    def test_unmeasured(self):
        r = self.evaluate()
        self.assertEqual(r["status"], "MANIFEST_MATCH_UNMEASURED")
        self.assertEqual(r["shard_bytes"], "NOT_VERIFIED")

    def test_matching_streams_and_shared_shard(self):
        r = self.evaluate(streams=self.streams())
        self.assertEqual(r["status"], "BYTES_MATCH_UNQUALIFIED")
        self.assertEqual(r["measured_shards"], 2)

    def test_missing_or_wrong_pin(self):
        for pin in ("", "f" * 64):
            self.assertEqual(self.evaluate(pin=pin)["status"], "HOLD")

    def test_floating_revision_and_identity_mismatch(self):
        for revision in ("main", "b" * 40):
            self.assertEqual(self.evaluate(revision=revision)["status"], "HOLD")
        self.assertEqual(self.evaluate(repo="synthetic/other")["status"], "HOLD")

    def test_raw_index_not_semantic_json(self):
        self.assertEqual(self.evaluate(index=self.index + b" ")["reason_codes"], ["INDEX_BYTES_MISMATCH"])

    def test_duplicate_json_parameter_key(self):
        index = b'{"weight_map":{"x":"a.bin","x":"b.bin"}}'
        self.manifest["index"] = record("model.index.json", index)
        self.assertEqual(self.evaluate(index=index)["reason_codes"], ["DUPLICATE_JSON_KEY"])

    def test_duplicate_manifest_keys(self):
        m = raw(self.manifest)[:-1] + b',"schema":"szl.checkpoint-bundle/v1"}'
        self.assertEqual(self.evaluate(manifest=m)["reason_codes"], ["DUPLICATE_JSON_KEY"])

    def test_manifest_missing_extra_shard(self):
        self.manifest["shards"].pop()
        self.assertEqual(self.evaluate()["reason_codes"], ["SHARD_SET_MISMATCH"])

    def test_duplicate_manifest_path(self):
        self.manifest["shards"].append(record("A.bin", self.a))
        self.assertEqual(self.evaluate()["reason_codes"], ["DUPLICATE_OR_AMBIGUOUS_PATH"])

    def test_ambiguous_names(self):
        for path in ("../a.bin", "/a.bin", "a/b.bin", "a\\b.bin", ".", "a.bin.", "CON.bin", "LPT1.bin"):
            with self.subTest(path=path):
                self.manifest["shards"][0]["path"] = path
                self.assertEqual(self.evaluate()["status"], "HOLD")

    def test_stream_set_mismatch(self):
        streams = self.streams()
        streams["unlisted.bin"] = io.BytesIO(b"x")
        self.assertEqual(self.evaluate(streams=streams)["reason_codes"], ["STREAM_SET_MISMATCH"])
        self.assertEqual(self.evaluate(streams={})["reason_codes"], ["STREAM_SET_MISMATCH"])

    def test_short_extra_and_changed_bytes(self):
        for data, reason in ((b"a", "SHARD_SIZE_MISMATCH"), (b"alphax", "SHARD_SIZE_MISMATCH"),
                             (b"ALPHA", "SHARD_DIGEST_MISMATCH")):
            r = self.evaluate(streams=self.streams(a=data))
            self.assertEqual(r["reason_codes"], [reason])
            self.assertEqual(r["manifest_binding"], "MATCHED")
            self.assertEqual(r["shard_bytes"], "NOT_VERIFIED")

    def test_unreadable_invalid_stream(self):
        class Broken:
            def read(self, _n):
                raise OSError("private detail")
        class Invalid:
            def read(self, n):
                return b"x" * (n + 1)
        for stream, reason in ((Broken(), "STREAM_UNREADABLE"), (Invalid(), "INVALID_STREAM_READ")):
            streams = self.streams()
            streams["a.bin"] = stream
            r = self.evaluate(streams=streams)
            self.assertEqual(r["reason_codes"], [reason])
            self.assertNotIn("private detail", str(r))

    def test_byte_budget(self):
        self.assertEqual(self.evaluate(max_total_bytes=8)["reason_codes"], ["BYTE_BUDGET_EXCEEDED"])
        self.assertEqual(self.evaluate(max_total_bytes=True)["reason_codes"], ["INVALID_BYTE_BUDGET"])

    def test_manifest_digest_tamper(self):
        pin = sha(raw(self.manifest))
        self.manifest["shards"][0]["sha256"] = "c" * 64
        self.assertEqual(self.evaluate(pin=pin)["reason_codes"], ["MANIFEST_DIGEST_MISMATCH"])

    def test_extra_manifest_shard(self):
        self.manifest["shards"].append(record("extra.bin", b"extra"))
        self.assertEqual(self.evaluate()["reason_codes"], ["SHARD_SET_MISMATCH"])

    def test_nonfinite_json_number(self):
        index = b'{"metadata":{"bad":1e999},"weight_map":{"x":"a.bin","y":"b.bin"}}'
        self.manifest["index"] = record("model.index.json", index)
        self.assertEqual(self.evaluate(index=index)["reason_codes"], ["NONFINITE_JSON"])

    def test_default_shard_byte_ceiling(self):
        limit = 1024**3
        self.manifest["shards"][0]["size"] = limit - self.manifest["shards"][1]["size"]
        self.assertEqual(self.evaluate()["status"], "MANIFEST_MATCH_UNMEASURED")
        self.assertEqual(self.evaluate(max_total_bytes=limit)["status"], "MANIFEST_MATCH_UNMEASURED")
        self.manifest["shards"][0]["size"] += 1
        class NoRead:
            calls = 0
            def read(self, _n):
                self.calls += 1
                raise AssertionError("must not read")
        recorder = NoRead()
        streams = {"a.bin": recorder, "b.bin": recorder}
        self.assertEqual(self.evaluate(streams=streams)["reason_codes"], ["BYTE_BUDGET_EXCEEDED"])
        self.assertEqual(self.evaluate(streams=streams, max_total_bytes=limit+1)["reason_codes"],
                         ["INVALID_BYTE_BUDGET"])
        self.assertEqual(recorder.calls, 0)
