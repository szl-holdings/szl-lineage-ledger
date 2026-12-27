# Candidate artifact/evaluation binding v2 (offline)

This additive library candidate is **not connected to inventory generation,
model loading, release, or serving**. The existing v1 mixed-artifact hold
remains in effect. Use the v2 validator to reject receipt re-use across
individual artifacts and evaluation scopes, not to authorize production.

`szl_lineage_ledger.artifact_binding.validate_artifact_binding(selection,
receipt, as_of=..., max_receipt_age=...)` accepts two decoded JSON objects.
The selection schema is `szl.artifact-selection/v2` and contains only
`schema` and `binding`. The receipt schema is
`szl.artifact-evaluation-receipt/v2`, containing only `schema`, `binding`,
`observed_at` (UTC ISO-8601 with a Z suffix), and `status`.

Both bindings have the following exact mandatory shape, with **synthetic
illustrative values only**:

```json
{
  "artifact": {
    "repo_id": "synthetic/model",
    "revision": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    "path": "merged/model.safetensors",
    "sha256": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
  },
  "base": {
    "repo_id": "synthetic/base",
    "revision": "cccccccccccccccccccccccccccccccccccccccc"
  },
  "tokenizer": {
    "repo_id": "synthetic/tokenizer",
    "revision": "dddddddddddddddddddddddddddddddddddddddd"
  },
  "evaluation_scope": {
    "suite_id": "scope-v1",
    "suite_sha256": "eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee",
    "dataset": {
      "repo_id": "synthetic/eval",
      "revision": "ffffffffffffffffffffffffffffffffffffffff"
    },
    "split": "heldout"
  }
}
```

Require an explicit UTC-aware comparison time and positive caller-defined
maximum receipt age. Missing, malformed, floating, stale, future-dated,
non-passing, cross-artifact, cross-revision and scope-mismatched assertions
return `HOLD`. A matching `PASSED_SCOPE` assertion returns
`STRUCTURALLY_MATCHED_UNVERIFIED`, **not** a passed release gate. Every
result states receipt authentication and artifact bytes are `NOT_VERIFIED`
and `production_authority: false`. Provider OIDs, matching digest strings,
receipt timestamps and pass labels are not independently authenticated here.

Before integration, define independently authorized signer trust, canonical
receipt bytes and signature verification, provenance and byte measurements,
an independently required dataset, evaluation suite and passing thresholds,
and a trusted time and age policy. This candidate intentionally handles a
single selected file; sharded bundles require a separately defined
canonical immutable manifest and digest semantics. It is only a structural
comparison interface and makes no claim of dataset rights, actual training,
runtime correctness, evaluation success or production admission.

Tests: `python -m unittest discover -s tests -p test_artifact_binding.py`
and the same with `python -O`. All fixtures are synthetic.
