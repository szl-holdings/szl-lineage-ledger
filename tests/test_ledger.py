import hashlib

from szl_lineage_ledger.ledger import FileHash, canonical_lines, root_hash


def _mk():
    return [
        FileHash(path="config.json", sha256="a" * 64, size=10, source="downloaded"),
        FileHash(path="model.safetensors", sha256="b" * 64, size=1000, source="hub-lfs-oid"),
    ]


def test_root_is_deterministic():
    assert root_hash(_mk()) == root_hash(_mk())


def test_root_changes_when_one_hash_changes():
    tampered = _mk()
    tampered[1] = FileHash("model.safetensors", "c" * 64, 1000, "hub-lfs-oid")
    assert root_hash(tampered) != root_hash(_mk())


def test_root_is_order_independent():
    assert root_hash(_mk()) == root_hash(list(reversed(_mk())))


def test_canonical_lines_sorted():
    lines = canonical_lines(_mk())
    assert lines == sorted(lines)
    assert lines[0].startswith("config.json\t")


def test_root_matches_manual_sha256():
    canon = "\n".join(sorted([
        "config.json\t" + "a" * 64 + "\t10",
        "model.safetensors\t" + "b" * 64 + "\t1000",
    ]))
    assert root_hash(_mk()) == hashlib.sha256(canon.encode("utf-8")).hexdigest()
