# Signed artifact binding bridge (candidate)

This bridge builds on the v2 structural binding module. This
additive module calls the existing `szl_receipt.receipt.verify_receipt`
API; it does not implement cryptographic arithmetic or select a key from
unsigned envelope labels.

Canonical source observed at `szl-holdings/szl-receipt`
`c6ba5f8b38e3cbcd7b10345be2468f0906644513`, distribution name
`szl-receipt-dsse`, source version 0.3.9. The verifier authenticates
canonical DSSE payload bytes and checks the advertised digest. The bridge
requires a digest, bounds the envelope, uses an independently supplied key,
decodes the authenticated payload, and evaluates exact v2 artifact binding.

A successful result is AUTHENTICATED_BINDING_MATCH_UNQUALIFIED: signature
valid for the supplied key, not an admission decision. Signer authorization,
artifact bytes, and production authority remain unverified/false. No live
keys, provider calls, downloads, or writes. A separate trusted, authorized
key-policy and revocation source, measured artifact/manifest bytes,
producer/data rights, evaluation thresholds and exact runtime admission are
required before integration. Do not accept caller-controlled key choice as
signer authorization.

Install the explicit `signed-receipts` extra for the canonical verifier. The
lock pins the published 0.3.9 distribution and its release-tested
cryptography 50.0.2 and in-toto-attestation 0.9.3 dependencies. The PyPI
wheel hash and three verifier source blobs match the reviewed canonical
source. Publisher provenance metadata was observed, not independently
cryptographically verified. Base installation remains optional; a missing
verifier returns HOLD. Run the signed suite with the locked extra installed.
