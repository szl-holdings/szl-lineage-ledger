# szl-lineage-ledger

**Verifiable Lineage Ledger (VLL)** - a Nemotron-proposed capability, built operational. For any Hugging Face model it produces a cryptographic lineage record: the sha256 of every file (weights included, without downloading them) rolled up into a single root hash that can be anchored to the estate receipt ledger.

Honest by design: hash sources are labeled. LFS file hashes are the sha256 OIDs the Hub computes for stored objects; small text files are downloaded and hashed directly. Nothing is claimed to be verified that was not measured.

## Scope and data boundary

The repository produces cryptographic lineage records for Hugging Face models. Whether it is non-clinical, and whether it accepts PHI or patient data, is UNKNOWN; the excerpt states no clinical or data-acceptance boundary.

## Install

## What this is NOT

- It is not a process that downloads weights for hashing; weights are included without being downloaded.
- It is not direct local hashing of every file; LFS hashes are Hub-computed sha256 OIDs, while small text files are downloaded and hashed directly.
- It is not verification without a recorded root; the verify command uses `--root <sha256>`.
- It is not a claim of verification beyond measurement; nothing is claimed to be verified that was not measured.
- It is not stated to anchor or publish roots automatically; ledger anchoring and wave-log publication are described as possibilities.

```bash
pip install .
```

## Use

```bash
# full lineage record (JSON)
szl-vll lineage SZLHOLDINGS/SZL-Khipu-1.5B-abstain

# just the root hash
szl-vll root SZLHOLDINGS/SZL-Khipu-1.5B-abstain

# verify a model against a recorded root
szl-vll verify SZLHOLDINGS/SZL-Khipu-1.5B-abstain --root <sha256>
```

The root hash is the sha256 of the canonical file list (path, sha256, size per line, sorted by path). Change one byte of one weight file anywhere in the chain and the root changes.

## Why it matters

339 models in the estate carry the house's name (measured 2026-12-24 via HF API enumeration of SZLHOLDINGS models; the previous figure of 209 dates to the 2026-12-10 audit and was already flagged as unre-crawled in docs/LEADERS-STUDY.md tranche t10). The VLL gives every one of them a tamper-evident fingerprint that can be published to wave-logs, so "Model X is the same weights we evaluated on date D" becomes a checkable claim instead of an assertion.

## Estate wiring

Registered in szl_router (see szl_router.yaml): assistant route szl-nemotron, governance review by Kimi Pro. Proposed by Nemotron (nemotron-3-ultra:cloud, dt25 lap, eval_count 1711).

## License

MIT - SZL Holdings
