# szl-lineage-ledger

**Verifiable Lineage Ledger (VLL)** - a Nemotron-proposed capability, built operational. For any Hugging Face model it produces a cryptographic lineage record: the sha256 of every file (weights included, without downloading them) rolled up into a single root hash that can be anchored to the estate receipt ledger.

Honest by design: hash sources are labeled. LFS file hashes are the sha256 OIDs the Hub computes for stored objects; small text files are downloaded and hashed directly. Nothing is claimed to be verified that was not measured.

## Install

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

209 models in the estate carry the house's name. The VLL gives every one of them a tamper-evident fingerprint that can be published to wave-logs, so "Model X is the same weights we evaluated on date D" becomes a checkable claim instead of an assertion.

## Estate wiring

Registered in szl_router (see szl_router.yaml): assistant route szl-nemotron, governance review by Kimi Pro. Proposed by Nemotron (nemotron-3-ultra:cloud, dt25 lap, eval_count 1711).

## License

MIT - SZL Holdings
