# Checkpoint bundle evidence candidate

Hugging Face Transformers sharded checkpoints expose an index whose
`weight_map` maps parameter names to shard filenames; multiple parameters
may refer to one shard. It is not an independent digest or size manifest.
See https://huggingface.co/docs/transformers/main/big_models and versioned
model lineage https://www.mlflow.org/docs/latest/model-registry/.

The standalone validator accepts exact manifest and index bytes, a separately
pinned manifest SHA-256, exact repository identity and immutable revision,
and optionally an exact dictionary of caller-opened binary streams. Manifest
schema `szl.checkpoint-bundle/v1` requires `schema`, `repo_id`, `revision`,
`index` and `shards`. File records contain only `path`, `size` and
`sha256`. Paths are simple basenames, not filesystem lookup paths.

The exact raw index digest and size must match; the set of unique referenced
shard filenames must equal the manifest shard set. Duplicate JSON keys,
ambiguous paths, floating revisions, missing/extra shards and wrong byte
counts/digests are held. Documents are separately bounded; the default and hard ceiling for the sum of
declared shard sizes is 1 GiB (1,073,741,824 bytes). The caller may lower,
not raise, that ceiling. Index/manifest bytes are not included in this sum.
Stream reads are capped per shard, including a one-byte EOF probe; a caller
must supply trusted local streams positioned at the beginning and enforce
time/resource bounds. No files or network resources are opened by the API.

Metadata matching without a stream remains unmeasured. A byte match means
only supplied streams match the independently pinned asserted manifest.
Signer authorization remains unverified, production authority always false.
No model loading, inference, deployment, rights, actual provider data, or
integration is claimed. Tests use synthetic byte strings only.

Run `python -B -m unittest discover -s tests -p test_checkpoint_bundle.py`
and repeat under `python -O -B`.
