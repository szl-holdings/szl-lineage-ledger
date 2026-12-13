# Absorb LAP175: revision-pinned lineage roots as subject identity v1 (PROPOSE-ONLY)

Source: OUROBOROS LAP169 Kimi study absorb queue item 2 (szl-lineage-ledger revision-pinned lineage roots as subject identity).
Owner green light 2026-12-13 (~19:05Z): "open them". Merge only when all checks green + receipt comment.

## Goal
A model's subject identity is not its name. It is the tuple (repo_id, revision_sha, root_hash). Names move; revisions do not.

## Spec
- S1 Every lineage record MUST pin the exact Hub revision sha (full 40-hex commit sha of the repo at record time), not a branch or tag.
- S2 subject_id = sha256("szl-vll-subject-v1" + repo_id + revision_sha + root_hash), hex encoded, domain-separated.
- S3 verify MUST accept subject_id and resolve it by re-pinning: fetch revision_sha, recompute root, compare. Verification against a bare name is labeled NAME-ONLY and is not admissible as proof.
- S4 If the revision is force-moved or the root no longer matches, output REVISION-MISMATCH and exit nonzero (fail closed).
- S5 Records anchored to wave-logs carry subject_id so the ledger entry is checkable offline.

## Tests (tests/)
- test_s2_subject_id_vector: known tuple -> expected subject_id.
- test_s3_name_only_rejected: verify by name only -> NAME-ONLY warning + not admissible.
- test_s4_tamper: one byte changed -> REVISION-MISMATCH, nonzero exit.

## Non-goals
No claim that a matching root implies anything about quality; identity and integrity only.

Markers: PROPOSE-ONLY; LAP175; ABSORB_LINEAGE_ROOTS; NO_MERGE_UNTIL_GREEN.