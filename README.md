# szl-lineage-ledger

**Verifiable Lineage Ledger (VLL)** - a Nemotron-proposed Python capability for Hugging Face lineage records. It rolls up observed file hashes into a root hash that can be anchored to the estate receipt ledger. Proposal and implementation do not prove deployment, training, evaluation or serving readiness.

Hash sources are labeled. LFS file hashes are provider-supplied OIDs for stored objects; their semantics are not assumed to be SHA-256 of raw local bytes. They are provider metadata, not local verification of weight bytes. Small text files may be downloaded and hashed directly. Nothing is claimed to be verified beyond the actual measurement.

## Scope and data boundary

The repository produces cryptographic lineage records for Hugging Face models. Whether it is non-clinical, and whether it accepts PHI or patient data, is UNKNOWN; the excerpt states no clinical or data-acceptance boundary.

## Install

Supported Python floor: **3.11+**. The maintained lock is resolved for Python 3.11 and later; the CI matrix exercises 3.11 and 3.12 with the exact default and signed-receipts dependencies. Python 3.10 is no longer in this source support contract. No new package release is implied by this change.

```bash
pip install .
```

For reproducible development/test installs, use uv 0.13.9 and the committed lock:

```bash
uv sync --locked --python 3.11
uv sync --locked --extra signed-receipts --python 3.11
```

The optional signed-receipts extra remains `szl-receipt-dsse==0.3.9`; its existing cryptography and in-toto-attestation constraints are unchanged. CI runs synthetic tests with Hugging Face offline mode; provider/model runtime behavior is not exercised.

## What this is NOT

- It does not download weights merely to build a provider-metadata lineage record.
- It is not direct local hashing of every file; LFS hashes are provider-supplied OIDs whose raw-byte semantics are not assumed, while small text files may be downloaded and hashed directly.
- Provider metadata and local byte verification are different evidence classes.
- A provider model-entry count is not a completed-training, evaluation or qualified-deployment count.
- It is not verification without a recorded root; the verify command uses `--root <sha256>`.
- It is not a claim of verification beyond measurement; nothing is claimed to be verified that was not measured.
- It is not stated to anchor or publish roots automatically; ledger anchoring and wave-log publication are described as possibilities.

## Use

```bash
# full lineage record (JSON)
szl-vll lineage SZLHOLDINGS/SZL-Khipu-1.5B-abstain

# just the root hash
szl-vll root SZLHOLDINGS/SZL-Khipu-1.5B-abstain

# verify a model against a recorded root
szl-vll verify SZLHOLDINGS/SZL-Khipu-1.5B-abstain --root <sha256>
```

The root hash is the SHA-256 of the canonical observed file list (path, hash and size per line, sorted by path). It changes when an observed path, hash or size changes. It does not detect an unobserved local byte change; local verification requires hashing the actual bytes.

## Why it matters

A provider-entry total is not a trained-model total. Historical hard-coded headlines are not a substitute for a current registry snapshot matched to an independently authorized digest pin and authoritative HF coverage. Use the typed inventory generator below rather than copying an earlier count forward.

## Typed estate inventory

Run offline from an authorized registry evidence bundle:

```bash
python scripts/build_estate_inventory.py \
  --registry-snapshot /path/to/registry/snapshots/snapshot.json \
  --expected-snapshot-sha256 "$AUTHORIZED_SNAPSHOT_SHA256" \
  --file-observations /path/to/file-observations.json \
  --qualification-evidence /path/to/qualification.json \
  --output-json /path/to/new/inventory.json \
  --output-md /path/to/new/inventory.md
```

`--file-observations` and `--qualification-evidence` are optional; without them the corresponding dimensions remain `UNKNOWN`. Both output paths must be new and distinct. The generator performs no network access or weight downloads.

The registry snapshot must have schema version 1, a valid `meta.snapshot_sha256`, pinned 40-hex HF revisions, unique typed identities, only `PRESENT` current model rows, and exactly one HF model coverage row with `listing_authoritative: true`, zero missing, and matching expected/ingested/live-row counts. `$AUTHORIZED_SNAPSHOT_SHA256` must come independently from authorized registry evidence, not from the snapshot being checked. An embedded or recomputed digest is not a signature and does not prove origin or freshness. Coverage is an authorized input attestation checked for internal consistency, not fresh live enumeration by this generator.

File observations use schema `szl.hf.file-observations/v1`. Each asset row binds `asset_id` and `revision`. An evidence-bound list explicitly marked `file_list_complete: true` with a non-empty `evidence_path` can support `LISTED`, or scoped `MISSING` when no recognized artifact is present; a partial or unattested list remains `UNKNOWN`. The generator does not independently enumerate HF or prove completeness; the authorized evidence producer must supply that attestation. Provider filenames and LFS OIDs alone never establish `VERIFIED` or `INVALID`; recognized files without independent local byte evidence remain at most `LISTED`. `VERIFIED` requires a local SHA-256 measurement matching an independent `expected_sha256` with a non-empty `expected_evidence_path` for every recognized artifact file. `INVALID` records a mismatch against that independent expected digest. When the complete provider list contains unrecognized files, scoped `MISSING` or `VERIFIED` also requires `unrecognized_files_exclusion_attested: true` and a non-empty `exclusion_evidence_path`. Without that attestation, scoped `MISSING` or `VERIFIED` is forbidden and the result remains `UNKNOWN` or `LISTED` unless independent local evidence establishes `INVALID`. Each output row records whether its scope was not observed, completeness was unattested, no exclusions were required, exclusions were attested, or exclusions were not attested.

Qualification evidence uses schema `szl.model-qualification/v1` and exact identity/revision rows. Artifact-kind evidence and non-`UNKNOWN` training, evaluation, and serving claims require `evidence_path` and `observed_at`. Similar names never transfer lineage or qualification between assets.

A single repository can contain different artifacts. Standard adapter-weight names in more than one directory, or alongside standard full-checkpoint names, are flagged as `MIXED_ARTIFACT_LAYOUT_CANDIDATE`. Shards in the same directory are grouped, and ordinary full-checkpoint shards alone do not trigger this flag. Positive filename hints may be present even in an incomplete list; their absence does not establish a single-artifact layout. These are layout hints only, not verified artifacts. v1 qualifications bind only the repository/revision, so a mixed candidate has `UNKNOWN` artifact kind and `UNKNOWN` training, evaluation and serving dimensions pending artifact-scoped evidence. Independently measured byte state still follows the existing byte-verification rules. Existing receipt inputs are validated before this hold is applied.

No current inventory is checked in by this change. `UNKNOWN` means unobserved, not `MISSING`, `NOT_RUN`, or `NOT_DEPLOYED`.

## Estate wiring

The historical proposal names `szl_router` route `szl-nemotron`, governance review by Kimi Pro, and Nemotron as proposer. Current router registration, deployment, review and evaluation results are not asserted here; verify the exact source revision and independent receipts before making those claims.

## License

MIT - SZL Holdings
