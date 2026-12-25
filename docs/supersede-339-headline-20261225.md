# Supersede: the "339 models" headline, corrected to a typed 401-entry inventory

**Status: SUPERSEDES** the model-count headline introduced by PR #4 and merged into `main`.
**Authorization:** Stephen P. Lutar, owner decision of 2026-12-25 (LINEAGE SUPERSEDE track, Dec 25, 2026 CTO execution directive).
**This document + the checked-in inventory are the superseding record. The superseded merge is left untouched; history is not rewritten.**

## 1. What is superseded, and how it landed

- PR #4, "docs: refresh estate model count 209 -> 339 (measured 2026-12-24)", was merged to `main` on **2026-12-25T14:33:27Z** via merge commit `a06660b8e58cb023c0e7ac87b5738ea9966bf6e2` (PR head `f739193a5c2274e2b67a42902a9f8335c4c5ff01`).
- **That merge carried zero reviews** (the PR's review list is empty). The "339" figure therefore entered `main` as an unreviewed single-line README edit, superseding an earlier "209" headline.
- This supersession is opened as a pull request specifically so that the corrected record is **reviewed before it is merged**. Do not merge this PR without independent review.

## 2. The corrected record: 401 ENTRIES, not 401 trained models

Today's live enumeration (authenticated HF Hub API ls/find, full org sweep, no sampling, 2026-12-25T17:45:03Z-17:57:00Z UTC) finds **401 provider model entries** in the `SZLHOLDINGS` organization: **161 public / 240 private**.

These are provider model entries (repositories) - **not 401 trained models**. `trained_model_count` is `null` (`NOT_DERIVABLE_FROM_PROVIDER_ENTRIES`). Cards that self-report historical training or evaluations are `HISTORICAL_OWNER_RECORDS_UNQUALIFIED`. No weight bytes were downloaded or verified in this measurement (`weight_bytes_verified: false` for every entry; byte states: LISTED 172 / MISSING 229 / **VERIFIED 0** - provider LFS OIDs are provider metadata, not local verification).

Class counts (typed taxonomy, derived from today's provider file lists; the full per-entry record is in `inventory/typed_model_inventory_20261225.json`):

| Class | Entries | Meaning (basis) |
|---|---:|---|
| adapter | 148 | adapter weight files listed (provider metadata) |
| card-only | 101 | no recognized artifacts; card + assets only |
| software | 83 | code files listed, no recognized artifacts |
| receipt-evidence | 42 | receipts / logs / eval-run outputs dominant |
| gguf | 14 | quantized GGUF files listed |
| weights-small | 7 | small array/weight files listed |
| full-checkpoint | 3 | root or sharded safetensors (2) or provider card tag `szl-kind:full-weights` (1) |
| adapter-config-only | 3 | adapter_config.json without adapter weights |
| **total** | **401** | 172 with recognized artifact files / 229 without |

## 3. Count lineage: 209 -> 339 -> 401

| Headline | Where | Date | Status |
|---|---|---|---|
| 209 | ledger README, pre-PR #4 | historical | superseded 2026-12-25T14:33:27Z |
| 339 | PR #4 README edit ("measured 2026-12-24") | merged 2026-12-25T14:33:27Z, zero reviews | **superseded by this record** |
| **401 entries** | this inventory (live enumeration 2026-12-25T17:45:03Z-17:57:00Z) | 2026-12-25 | authoritative as of its observation window |

All three are provider-entry counts. None was or is a trained-model count.

## 4. Root cause of the 339 undercount: the uppercase-name enumeration gap

The stale enumeration partitioned the organization by lowercase name ranges. **53 of today's 401 entries start with an uppercase letter** (`ReceiptAgent-*`, `SZL-*`, `KHIPU-*`, `A11OY-*`, `ChaskaLLM`, `START-HERE`, `YARQA-ATTN`, ...) and are invisible to a lowercase-only partition. 401 - 53 - 9 = 339: the Dec-25 root-cause analysis attributes the remaining 9-entry gap to lowercase `a`-initial entries listed below.

The 53 uppercase-starting entries (verified directly against today's enumeration):

- `A11OY-MINI`
- `ChaskaLLM`
- `Chaski-Qwen35-0.8B-ou30`
- `Chaski5050-Qwen35-0.8B-ou30`
- `ChaskiR2-Qwen35-0.8B-ou30`
- `ChaskiR4-Qwen35-0.8B-ou30`
- `Khipu-Nano-v2`
- `KHIPU-R2`
- `KHIPU-R2-estate-sft-v1`
- `MiniEmbed-Nano`
- `Moons-Nano`
- `Nemotron-Mini-4B-Instruct-st`
- `ReceiptAgent-Nano`
- `ReceiptAgent-Nano-v2`
- `ReceiptAgent-Qwen35-0.8B-v2`
- `ReceiptAgent-Qwen35-0.8B-v2-merged`
- `ReceiptAgent-Qwen35-0.8B-v3`
- `ReceiptAgent-Qwen35-0.8B-v3c`
- `START-HERE`
- `SZL-Acoustic-Governance-1.7B`
- `SZL-Creative-1.7B`
- `SZL-Doctrine-Abstain-1.7B`
- `SZL-Forge-1.5B-ReceiptAgent`
- `SZL-Forge-1.5B-ReceiptAgent-estate-sft-v1`
- `SZL-Forge-1.5B-ReceiptAgent-GGUF`
- `SZL-Khipu-1.5B`
- `SZL-Khipu-1.5B-abstain`
- `SZL-Khipu-1.5B-estate-sft-v1`
- `SZL-Khipu-1.5B-GGUF`
- `SZL-Khipu-1.5B-sft-v2`
- `SZL-Lean-Invariants-1.7B`
- `SZL-Math-Honesty-1.7B`
- `SZL-Measurement-Honesty-1.7B`
- `SZL-MiniEmbed-0.8B`
- `SZL-Nemotron-Mini-4B-Doctrine-v1`
- `SZL-Nemotron-Mini-4B-Estate-DPO-v1`
- `SZL-Nemotron-Mini-4B-Estate-DPO-v2`
- `SZL-Nemotron-Mini-4B-Estate-v1`
- `SZL-Nemotron-Mini-4B-Estate-v3`
- `SZL-Ouroboros-Auditor-1.7B`
- `SZL-Paper-Reader-1.7B`
- `SZL-Puzzle-Reasoner-1.7B`
- `SZL-Quant-Research-1.7B`
- `SZL-Qwen2.5-7B-Instruct-GGUF`
- `SZL-ScienceQA-1.7B`
- `SZL-Triage-0.8B`
- `SZlabeler`
- `SZLHOLDINGS`
- `TinyKhipu-Nano`
- `WILLAY`
- `WILLAY-estate-sft-v1`
- `Willay-Qwen25-0.5B-ou30`
- `YARQA-ATTN`

The 9 `a`-initial entries attributed to the gap by the 2026-12-25 root-cause analysis:

- `a-11-oy.github.io`
- `a11oy-code-r1-candidate`
- `a11oy-ghsa-hch6-g4gg-wvv2`
- `a11oy-net`
- `a11oy-r1`
- `a11oy-r2`
- `a11oy-v19-substrate`
- `acoustic-validation`
- `aifor-science-protocol`

Honest caveats:
- PR #4 published a count only; **the stale 339 enumeration's per-name list was never checked in**, so the 62-entry decomposition (53 + 9) is the Dec-25 analysis of the enumeration method, not a diff against a published list.
- Today's enumeration contains **14** lowercase `a`-initial entries; the 5 not attributed to the gap are `alloyscape-estate-backup`, `alloyscape-sandbox-forge`, `amaru`, `anatomy-tutor-r1`, `ayllu-hf-space`. Which of these predate the 2026-12-24 measurement cannot be established from retained evidence (provider `updated_at` values cluster around 2026-12-24T21:51-52Z, hours after the claimed measurement date).

## 5. Reconciliation against the registry snapshot (and why today wins)

The estate registry snapshot (`szl-holdings/szl-asset-registry` @ `f8a3ddf16b328a4441288947ec0039bbd2101a93`, files dated 2026-11-27 - 28 days stale) is cross-reference only; it is **not** treated as today's counts:

| Source | Date | Models | Datasets | Spaces |
|---|---|---|---|---|
| registry `data/hf_census_20261127.json` | 2026-11-27 | 134 (73 public / 61 private) | 183 (173/10) | 80 (76/4) |
| live enumeration (this record) | 2026-12-25 | **401 (161/240)** | **213 (162/51)** | **96 (84/12)** |

- Model entries grew 134 -> 401 in 28 days; where the catalog and today's sweep disagree, **today's verified counts are authoritative** and the discrepancy is recorded, not smoothed over.
- Datasets match the directive briefing exactly (213 = 162 + 51). Spaces: today's sweep finds 96 (84/12) versus a briefing figure of 95 (84/11); the difference is `org-health-portal` (private, docker, provider `updated_at` 2026-12-25T17:26:48Z - same-day estate motion, hours before this enumeration).
- Cross-evidence, provider-published estate audit (2026-12-21, `401` rows): kinds ADAPTER_ONLY 136 / CARD_ONLY 235 / WEIGHTS 29 / TINY_WEIGHTS 1 - a coarser scheme, consistent in direction with today's 8-class taxonomy. 400/401 rows match by name; `START-HERE` has no audit row, and audit row `szl-dojo-phase-learn-20261217t043817z-rep2` has no live repo today (one repo swapped in the four days between).
- Hub tag search totals (2026-12-25): `szl-kind:adapter`=146, `szl-kind:card-only`=231, `szl-kind:adapter-config-only`=3. No provider tags exist for software / receipt-evidence / gguf / weights-small / full-checkpoint, so those classes rest on today's file evidence.
- Context: 121 GitHub mirror-stubs (49 model + 71 dataset + 1 unresolved) are tracked in the registry separately and are not part of this provider-entry inventory.

## 6. Provenance (every count traces to a source)

| What | Source | SHA / revision | Date |
|---|---|---|---|
| 401 entries, 161/240, per-repo file lists, classes | live HF Hub enumeration (authenticated ls/find, hf_fs) | n/a (live API; window 17:45:03-17:57:00Z) | 2026-12-25 |
| registry cross-reference (134/183/80 census, 182 GitHub repos, 356 mapped) | `szl-asset-registry` `data/hf_census_20261127.json` | repo `f8a3ddf16b328a4441288947ec0039bbd2101a93`, blob `d3c10421dfe351651c89050598c40f2bafc51bdb` | 2026-11-27 |
| catalog cross-reference | `data/repo_catalog_20261127.json` | blob `d848317f26303a251b29be9460fee9bd4456bbe8` | 2026-11-27 |
| registry pins (NOT used as fresh pins) | `data/source_pins.json` | blob `6de25a81307a4b2809e5bd1b66c114d2651c0f24` | 2026-11-27 |
| unresolved assets (41; 22 models) | `data/unresolved_assets.json` | blob `1c7c95f9b969bc044f0e79a8f220661648b2e441` | 2026-11-27 |
| superseded headline (339) | szl-lineage-ledger PR #4 | merge `a06660b8e58cb023c0e7ac87b5738ea9966bf6e2`, head `f739193a5c2274e2b67a42902a9f8335c4c5ff01`, zero reviews | merged 2026-12-25T14:33:27Z |
| ledger baseline for this PR | szl-lineage-ledger `main` | `47326de4c2ec20a695dfc8fc58388e7f7829df6d` | 2026-12-25T17:45:03Z |
| estate audit cross-evidence | `hf://datasets/SZLHOLDINGS/wave-logs/mesh/2026-12-21/org-model-audit/audit_final.csv` | provider-published dataset file | 2026-12-21 |

## 7. Method, and what this record does NOT claim

- Classification was derived from today's provider file lists (397 complete; 4 repos over the connector output budget covered by partial pages plus exhaustive per-suffix find across all 13 recognized artifact suffixes), with two documented tie-breaks: `SZL-Khipu-1.5B-abstain` counted gguf (its dominant published artifact is the 3.1GB `khipu-f16.gguf`, adapter files notwithstanding) and `storage-quota-probe-retired` counted full-checkpoint via its provider card tag `szl-kind:full-weights` (no root/sharded safetensors present). Software requires code files or a `.github/` tree; config and result files (`.toml`/`.yaml`/`.yml`/`.jsonl`) are not software evidence - which is why the four eval-output repositories (`salad-chaski-frontier-9b-op1-posthoc3`, `salad-chaski-frontier-9b-op1-r20-reval1`, `salad-chaski-frontier-9b-op1-r20-shrink25-eval`, `salad-chaski-frontier-9b-op1-r20-shrink50-eval`) land in receipt-evidence and `ChaskaLLM` (card + self-reported benchmark results, no code) lands in card-only.
- **Not claimed:** training completion (nowhere, for any entry); evaluation results (`UNKNOWN` for all; card self-reports are `HISTORICAL_OWNER_RECORDS_UNQUALIFIED`); serving readiness; **locally verified weight bytes (VERIFIED count is 0)** - provider LFS hash metadata and locally verified bytes are different evidence classes and are never conflated; revision pinning (per-repo revision SHAs are not exposed by the evidence channel; every row is `UNPINNED_NAME_SCOPED_OBSERVATION`, and the LAP175 revision-pinned subject identity is therefore not established); any digest-pin match (`authorized_digest_pin_status: NOT_ESTABLISHED`).
- The inventory follows the shape of `szl.typed-model-inventory/v1` (as implemented by `scripts/build_estate_inventory.py` at ledger `main` `47326de4...`) with **documented deviations** (see `deviations` in the JSON): it was assembled manually from live enumeration evidence, not by running the generator against an authorized snapshot bundle.

## 8. What independent review must check before merging

1. Re-enumerate `SZLHOLDINGS` models with an independent authenticated client: the total must be 401 (161 public / 240 private) as of the review time; note any same-day motion.
2. Reproduce the uppercase-gap arithmetic: 53 uppercase-starting entries (list in section 4); 401 - 53 - 9 = 339.
3. Spot-check per-repo classes against provider file lists (e.g. `szl-receiptagent-qwen35-0.8b-v2-merged` root `model.safetensors`; `cosmos3-nano-vlm-forge-run2` 5 shards; the three `adapter-config-only` repos; the four eval-output repositories).
4. Confirm no row claims VERIFIED bytes, non-UNKNOWN training/evaluation/serving, a revision pin, or a digest-pin match.
5. Confirm the superseded merge (`a06660b8...`) is untouched and that this PR does not rewrite any history.
6. Check the corrections note against PR #4's review state (zero reviews) and the merge timestamp.

*Maintained under the Dec 25, 2026 CTO execution directive, LINEAGE SUPERSEDE track. All timestamps UTC.*
