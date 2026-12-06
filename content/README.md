# Free content database — foundation (v1)

This directory is the first **content pipeline**, not the Android app. GitHub is
used as a read-only CMS for **free** content; user progress belongs in the app's
local database. No production questions, notices, release tags, discovery
endpoint, keys, paid-content service or Android importer are supplied yet.
The synthetic files in `tests/fixtures` are not approved exam material.

## Layout

```text
content/
  authoring/packs/          # reviewed, licensed FREE pack JSON only
  config/master_config.json # deliberately empty v1 config
  schemas/                  # authoring/published pack and envelope schemas
  tests/fixtures/           # synthetic fixture and public test vector
  tests/test_content_tool.py
  content_tool.py           # validation and local release candidate build
  build/                    # generated output, gitignored
```

`authoring/packs/*.json` contains full snapshots. A question UUID must be
unique across all current packs, pack IDs must be unique, question/pack
commission must match, and both languages are mandatory. Version 1 only accepts
`free` and `mediaHash: null`; do not use this public directory for Pro plaintext.
No question may be published merely because it passes the technical validator:
editorial correctness, rights, source verification and approval remain manual.
The validator cannot establish editorial review or catch UUID reuse in older
releases not supplied to it. Never use the test fixture as production content.

The authoring schema is `schemas/pack.schema.json`. The generated pack includes
`contentHash` and follows `schemas/published-pack.schema.json`. For now, v1
accepts **plain text only** and rejects angle brackets and control characters
other than newline/tab/carriage return; it does not implement HTML sanitizing.
All strings must be NFC. For each language, option text must be distinct after
NFC, Unicode casefold and whitespace normalization. Source dates are checked as
calendar dates. Each pack input and generated uncompressed pack is limited to
8 MiB; at most 100 packs per build, and each pack at most 10,000 questions.

## Local setup and tests

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-content.txt
python content/content_tool.py validate
python -m unittest discover -s content/tests -v
```

Validation intentionally passes on an empty authoring directory so CI can run
before content exists; the output clearly reports zero packs. For a release
gate use `python content/content_tool.py validate --require-content`. The build
command always rejects zero packs. CI performs validation and tests on push/PR;
it does **not** possess signing secrets or publish anything.

## Create a local release candidate

After review and with a secure signing setup, build locally using an existing
**Ed25519 PKCS#8 PEM private key** stored outside this repository. The current
prototype requires an unencrypted PEM; only run it in an environment where the
file is appropriately protected and ephemeral. This is not an HSM/secret
manager integration. Never commit the private key or use the test-vector key.
Replace the sample values below with approved, unique release metadata; the
parent directory must be writable and the output must not already exist.

```bash
python content/content_tool.py build \
  --release-id v1.0.0 --sequence 1 \
  --released-at 2026-12-06T10:00:00Z --min-app-version 1 \
  --key-id release-key-1 --signing-key /secure/path/release-key.pem \
  --output content/build/v1.0.0
```

The tool writes a complete local directory using a staging directory, then
renames it to the new output path. It writes no tag, GitHub release, stable
pointer or CDN URL. `--sequence` is validated as positive but cannot check
previously published releases: the operator must allocate it monotonically
with a protected release ledger before production. Protect release IDs/tags,
perform release approval, and verify all bytes before publishing. Concurrent
release orchestration and server-side durable sequence allocation are not
implemented. A compromised signing key requires a real recovery/rotation
procedure before release; this prototype is not a complete publishing system.

## Canonical data and manifest signature protocol

- All strings in authored data are valid NFC Unicode. Canonical JSON uses UTF-8,
  object keys sorted by Unicode code point, no insignificant whitespace,
  `ensure_ascii=false`, and Python JSON escaping (`"`, `\\`, controls); no
  trailing newline. Supported data values are objects, arrays, strings,
  integers, booleans and null. Floats are forbidden by the v1 author schema.
- The question `contentHash` is lowercase SHA-256 of canonical authoring
  question JSON **before** `contentHash` is added. It excludes user state;
  no user state is present in pack files.
- The artifact hash is SHA-256 over the exact `.json.zst` bytes. The manifest
  also records compressed size, exact uncompressed byte count as its bound,
  question count and relative path. Zstd uses level 19 and a maximum 8 MiB
  frame window/decoded output for this prototype.
- The manifest is serialized to canonical bytes and Base64-encoded in the
  `manifest.envelope.json` field `payloadBase64`. The Ed25519 signature is over
  the exact bytes `b"uk-exam:manifest:v1\x00" + ASCII(keyId) + b"\x00" + payload`;
  `signatureBase64` is standard padded Base64 of the 64-byte signature. The
  key ID is authenticated as part of the signed bytes. Envelope version is 1.
- Consumers must restrict envelope size, reject duplicate/unknown keys and
  invalid Base64, select a pinned trusted public key for the exact key ID,
  verify the signature over the exact decoded bytes **before trusting or
  parsing the payload**, then strictly validate the manifest, paths, version,
  hashes, sizes and pack contents. Never reserialize before verification.
  A valid signature alone does not establish freshness or prevent rollback.
- `tests/fixtures/protocol-vector-v1.json` contains a **public synthetic test
  private seed**, public key, payload, signature and example question hash for
  interoperability tests. It is deliberately not a production credential.

## Not implemented / production blockers

- Signed discovery pointer, immutable tag publication, CDN/origin deployment,
  verified rollback protection, key rotation and recovery, and cross-release
  UUID ownership registry. The manifest envelope alone is not auto-discovery.
- Mobile verifier/importer, SQLCipher, offline starter asset and the Android app.
- Paper-definition schema, catalog, source workflow, real notices and media.
- Paid pack encryption/key delivery, Play Integrity/Billing or a backend.
- Dependency hashes/transitive lock, signed-build provenance, security review,
  device tests, automatic editorial/license verification and full release CI.

Do not expose this prototype as a production release before those items and the
launch gates in `docs/uttarakhand-exam-app-production-prd.md` are addressed.
