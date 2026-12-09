# LEADERS-STUDY: szl-lineage-ledger (tranche t10, 2026-12-09)

Status: PROPOSE-ONLY research card. This file is a study proposal, not an approved plan and not an implementation. Nothing here authorizes any change to this repository. Merge or close is an owner decision. Scope: public-surface study (GitHub + published standards). Detection rule: every technique carries a source + an applicability test. Unverifiable claims are marked unverified and are not adopted.

## Repository under study (measured 2026-12-09)

szl-lineage-ledger: Verifiable Lineage Ledger (VLL) for the SZL governed-AI estate. Self-labels (verbatim, requester-supplied from the README): "a Nemotron-proposed capability, built operational. For any Hugging Face model it produces a cryptographic lineage record: the sha256 of every file (weights included, without downloading them) rolled up into a single root hash that can be anchored to the estate receipt ledger. Honest by design: hash sources are labeled. LFS file hashes are the sha256 OIDs the Hub computes for stored objects; small text files are downloaded and hashed directly. Nothing is claimed to be verified that was not measured." No docs/ existed at qualification time (fresh raw root listing 2026-12-09: .github, .gitignore, LICENSE, README.md, pyproject.toml, szl_lineage_ledger, szl_router.yaml, tests); no study of any name existed; 0 open PRs (raw: {"result":[]}).

## Domain leaders (cryptographic provenance / artifact lineage)

L1. DSSE PAE byte-stability. Source: https://github.com/secure-systems-lab/dsse/blob/master/protocol.md (estate round-2 pack). Absorb candidate: a signed DSSE envelope over the lineage root hash with frozen canonical serialization (sorted file list, one line per path+sha256+size). Test: byte-identical re-serialization of any record; signature verifies only over the canonical bytes.
L2. Raucle Provenance Receipt v1. Source: https://cloud.raucle.com/spec/provenance/v1/ (estate round-2 pack, self-marked unverified depth -> watch only). Watch reason: spec page unverified by this study; applicability test unrunnable until the spec is independently read; not adopted.
L3. sigstore / Rekor public-transparency anchoring (OUTSIDE-PACK SOURCE, flagged per doctrine: public open-source transparency-log standard, not in the estate round packs). Absorb candidate: anchoring VLL roots in a public transparency log so lineage claims are publicly auditable. Test: an inclusion proof verifies against a log checkpoint; a tampered root fails.
W1. (watch only) The LFS sha256-OID trust anchor is Hub-computed, not independently re-derived by this repo; independent verification of LFS objects (download + hash) is a cost/scale tradeoff owned by the repo maintainers. Watch item, not adopted by this card.

## UNAPPROVED absorb candidates (none approved by this card)

A1. DSSE signed-envelope pilot over the canonical root serialization. A2. Rekor/transparency-log anchoring pilot for VLL roots. A3. (watch) independent LFS hash re-derivation mode. A4. (watch) Raucle Receipt v1, pending independent spec verification.

## Honest gaps

209-model estate coverage is a README claim, not re-crawled by this study. Hub-computed LFS OIDs are trusted as reported (W1). Public-log anchoring requires external-contact owner-gated action; this card only sketches the test. Energy/carbon: UNAVAILABLE (not measured). This study is UNSIGNED and is not an authorization artifact, not a merge approval. Observations are same-day and can drift; re-verify before any use.

## Doctrine preserves

Fail-closed stays the default. MEASURED-only claims. NO_RANKING. Hash-labeling honesty is a correctness property, never a performance claim. Research pilot only; this card creates no obligation and no deadline.
