# Uttarakhand Exam Prep — Core Logic & Systems PRD

**Version:** 2.2 — Core-only, premium-system plan  
**Prepared:** 6 December 2026  
**Audience:** Product owners, Android/backend/content engineers, QA, and AI-assisted implementation tools  
**Platform:** Native Android; guest-first; offline-first  
**Status:** Core-system specification; UI design, visual styling, screen layouts, navigation presentation and interaction design are intentionally delegated to AI Studio and are outside this document. This is a specification audit, not proof of implementation or production security. Configuration values marked `TBD` and decisions in §21 need product-owner approval.

**Implementation status:** No production service, content, key, certificate, store listing, or integration is implied to exist yet.

---

## 0. Executive summary and binding decisions

Build a bilingual Hindi/English preparation app for UKPSC and UKSSSC aspirants. A bundled starter bank must work on a fresh installation without a network. Users can practice, take timed mock tests, review mistakes, search installed content, and retain their progress locally.

### 0.1 Architectural decisions

1. **GitHub is a read-only CMS for free content, not a user database.** Reviewed, signed free content is distributed using immutable release URLs through a CDN, with an immutable origin fallback.
2. **A small secure backend is permitted and required for verified paid features and automated reporting.** It verifies Play Integrity and Google Play purchases, manages entitlements, delivers paid-content keys, and accepts reports. It may be implemented on a serverless platform, but is not assumed to be free, infinitely scalable, or always available. The system does not require an always-running traditional server.
3. **Pro packs are encrypted before publication.** Public delivery contains ciphertext only. A valid entitlement is required to obtain a content key. Public metadata must not disclose paid questions, answers, explanations, or sensitive media. Offline decryption necessarily exposes content to an authorized device; it is a deterrent, not a guarantee against extraction.
4. **Guest-first means no forced sign-in for free study.** Play purchase restoration and cross-device association are distinct concerns. V1 restores eligible purchases through the user's Play account on a supported Play installation; optional app accounts and cross-device progress sync are out of scope unless separately approved. A guest reinstall/new device can restore a purchase online, but not automatically restore locally stored study progress.
5. **Offline entitlements are signed licenses, not locally trusted Play Integrity verdicts.** The backend issues a short-lived signed license only after its verification policy succeeds. Grace and clock-change behavior are specified below; offline revocation and tamper-proof time are not guaranteed.
6. **All release artifacts are authenticated.** A signed mutable discovery pointer resolves to an immutable signed manifest; the signed manifest binds all remotely consumed configuration, packs, media indexes, and hashes. No unverified remote configuration changes security, entitlement, or update policy.
7. **Running exams use immutable snapshots.** Content updates, deletion, purchase expiry, app restart, and repeated submission do not change a started attempt's question order, rules, answers, or score.
8. **Never silently discard user data.** Invalid full packs are rejected as a whole; last verified content remains available. A migration or recovery failure must expose an actionable path, not silently reset progress.
9. **Product claims are targets, not universal guarantees.** No promise of locked 120 FPS, absolute anti-piracy, real-time reminders, instant CDN changes, offline delivery of unbundled paid packs, or perfect trusted time without network.

### 0.2 Product boundaries

**V1:** Guest local study; bundled starter; free signed pack sync; mock/practice engine; results; revision and notes; search; local progress; paid purchase verification and offline Pro lease; rewarded unlock; queued reports and replies; settings; updates; scheduled approximate reminders; analytics.

**Explicitly not V1:** User-to-user features, accounts, cross-device automatic progress sync, online leaderboard, live proctored examinations, server-authoritative scoring, multi-answer/NAT questions, cloud backup of all progress, instant notification delivery, absolute DRM, a general-purpose CMS editor, or a promise of official affiliation. A truly live exam requires its own backend, identity, time, availability, fairness, and security specification and is not the same as a local CBT mock.

If backend implementation is deferred, ship free features independently. Disable verified Pro, key delivery, and automatic GitHub reports until the backend exists; do not replace them with hardcoded success or embedded secrets.

---

## 1. Goals, scope, and success criteria

### 1.1 Users and use cases

- Aspirants preparing for UKPSC PCS, Lower PCS, RO/ARO and UKSSSC Group C, VDO, Patwari-Lekhpal, Forest Guard, and approved special papers.
- Hindi, English, and bilingual readers, including users on low-cost devices and unreliable or metered networks.
- Core tasks: find a relevant test, practice with explanations, complete/resume a CBT, identify weak topics, revise mistakes, and use previously installed material offline.

### 1.2 Functional outcomes

- Fresh install in airplane mode makes starter study functions available after a one-time bundled seed. Seed must contain **at least 150 reviewed, licensed, bilingual questions**, not generated filler, subject to editorial approval. If launch content is not available, do not claim the requirement is met.
- Free study, installed question search, saved attempts, notes, bookmarks, and revision work without a network.
- Downloaded paid content works only while the applicable offline entitlement remains valid under §8. A fresh offline install cannot obtain unbundled Pro content, restore a Play purchase, or download a key.
- Background work is best effort. The user can manually retry; stale data stays usable when safe.
- Every metric is derived from persisted data; missing data must never become invented counts.

### 1.3 Availability and ownership

The app must communicate when content is an independent educational resource, cite source and last-reviewed date, and must not imply official UKPSC/UKSSSC affiliation. Content owners approve rights, factual correctness, bilingual equivalence, corrections, and takedown requests before release.

---

## 2. Technology and compatibility baseline

- **Core runtime:** Kotlin, coroutines and Flow/StateFlow; feature-first clean architecture and Hilt or a documented equivalent. Presentation technology and design are outside this PRD.
- **Version policy:** Pin a mutually compatible stable Kotlin, AGP, Gradle/JDK, Room, WorkManager, Play SDK, SQLCipher and Zstd dependency set in version catalogs/lockfiles. Kotlin 2.1+ is not a blanket compatibility guarantee. Validate each chosen dependency and its build requirements together. Review current Play target API and Billing requirements at release; use Play Billing **8 or later**, and upgrade as policy requires.
- **Android:** `minSdk`, `targetSdk`, supported ABI, device/RAM/storage matrix and distribution regions: **TBD before implementation**. Select compatible crypto providers and dependencies for the chosen minSdk; do not assume platform Ed25519 support on every Android release. Test 64-bit ABIs and any chosen 32-bit ABI. Test on Play and non-Play environments if supported; free functionality must not depend on Play services.
- **Storage:** SQLCipher-backed Room/SQLite with FTS5 confirmed in the exact native build; DataStore for small settings, with an explicitly implemented authenticated encryption layer where sensitive. Configure WAL, foreign keys and migrations, subject to integration tests.
- **Compression:** Zstandard, streaming decode with explicit compressed/decompressed/window bounds and memory tests. Measure compression level per dataset; `-19` is an optional CI choice, not a speed/size guarantee.
- **Distribution:** Release AAB, R8, reproducible dependency versions, baseline profiles and macrobenchmarks. Verify all native dependencies and APK/AAB packaging on 16 KB page devices; also test 4 KB devices.
- **Backend:** TLS-enabled, independently deployed, least-privilege service with durable storage, secret management, Play Developer API access, observability and idempotent processing. Serverless is a deployment option, not a security property. Define actual hosting, quota, cost owner and disaster recovery before launch.

---

## 3. System topology and trust boundaries

```text
                         FREE CONTENT PIPELINE
content editors -> review + CI -> immutable artifacts -> GitHub / CDN
                                       |                       |
                               Ed25519 release signature       |
                                                               v
Android app <--- signed discovery pointer -> immutable signed manifest
   |         verify -> hash check -> bounded decode -> validate -> atomic DB
   |
   +--- Google Play Billing / Integrity token ---> minimal secure backend
   |                                                 |-> Google Play APIs
   |<--- signed offline entitlement + content key ---|-> durable entitlement store
   |
   +--- queued anonymous report -------------------->|-> GitHub App -> issue
   |<--- authorized sanitized reply polling ---------|
   |
   +--- SQLCipher local DB + encrypted settings + bounded media cache
```

**Trust assumptions:** APK and pinned public keys establish initial trust only for an untampered app. The network, CDN, origin, cache, public GitHub repository, and incoming content are untrusted. GitHub serves ciphertext/public data; it is not an authorization server. A compromised device can patch local authorization, alter clocks, or extract decrypted material. Backend verifies externally submitted security-sensitive data independently.

**No secret in APK, public repo, URLs, logs or crash reports:** GitHub credentials, private signing keys, Play service credentials, encryption keys, and backend signing keys stay in a secret manager or controlled signing environment. Public keys and deliberately restricted public SDK identifiers are not secrets.

---

## 4. Architecture, modules, and lifecycle

Suggested modules: `app`, `core:domain`, `core:database`, `core:crypto`, `core:network`, `core:testing`, `feature:home`, `feature:tests`, `feature:exam`, `feature:revision`, `feature:search`, `feature:profile`, `feature:billing`, `feature:sync`, `feature:reports`, plus backend and content-pipeline repositories or directories. Define interfaces so repositories and clock/network/billing/crypto can be faked.

- Expose immutable domain state and lifecycle-aware events to the presentation layer. No disk, decompression, or crypto work on the main thread.
- Structured concurrency: cancellation propagates; handle expected errors explicitly, record redacted diagnostics, and never swallow exceptions silently.
- WorkManager uses unique work per job/pack and network/storage constraints where appropriate. In-process sync mutex + DB transactional state prevents overlapping installation; account for worker cancellation/process death.
- First-run seed is idempotent: bundled asset hash is pinned at build; perform bounded decode and validation, then a single seed transaction and completion marker. If it fails, show retry/recovery; never show invented content or mark seed complete prematurely.
- Normal process death is not exceptional. Database correctness relies on committed transactions and WAL recovery, **not** on running a checkpoint, `finishAndRemoveTask()`, or an exit callback. Optional checkpoint/close may be performed when safe, off the main thread; never call `exit(0)`.

---

## 5. Content distribution and signed release protocol

### 5.1 Repository layout

```text
content-repo/
  authoring/                  # reviewed source for FREE content only
  schemas/                    # JSON schemas and validator fixtures
  config/                     # public signed config + notices
  releases/<release-id>/      # immutable release files, if stored in Git
  .github/workflows/          # validation, build, sign, publish
```

Paid plaintext source must live in a private, access-controlled authoring/build environment, never in public Git history, public CI logs, public artifacts, or public issue snapshots. Public paid distribution files contain only authenticated ciphertext and non-sensitive metadata. Git stores full history: manage artifact size and retain releases without treating repository history as a secure deletion mechanism.

### 5.2 Discovery and immutable releases

- The app knows a configured stable HTTPS discovery URL and a pinned trust-root key set. Discovery is mutable and may be cached, but its payload is signed. Include `schemaVersion`, channel, monotonically increasing `releaseSequence`, `releaseId`, manifest URL/reference, exact manifest SHA-256, key ID, issued time and optional expiry.
- Pointer and manifest each use one atomic signed envelope (payload bytes plus signature) or an equivalently specified encoding that prevents detached-file races. Canonical format **MUST be fixed before coding**: e.g. a versioned envelope containing Base64 of exact UTF-8 payload bytes and Base64 Ed25519 signature over a domain-separated byte prefix plus those exact decoded bytes. Verify before parsing payload. Fix duplicate JSON-key rejection, UTF-8 rules, signature/key encodings, and size limits in shared test vectors. Do not reserialize before verification.
- The pointer refers to a unique immutable tag or commit. Manifest and artifacts use the same immutable release reference. Do not move tags or overwrite published artifacts. A static exact-version URL is not repaired by CDN purge: publish a new release ID. A rollback is a **new higher-sequence signed release** referencing approved older content.
- Store last accepted sequence and manifest digest transactionally. Reject lower sequences; reject different content at the same sequence unless an explicitly defined signed emergency recovery mechanism applies. Verify 304 responses against a previously verified cached envelope; ETag is an optimization, not a trust signal. ETags are per URL/origin; do not reuse them across CDN/origin blindly.
- A fresh install with no online trusted time or prior sequence cannot prove that a valid signed release is the newest. Expiry and local anti-rollback are best-effort; disclose this limitation in threat model.
- `minAppVersion` and all feature flags/notices must be inside the signed manifest or be separate hashed artifacts referenced by it. Only after signature and compatibility checks may they affect the app. Minimum version gates new incompatible sync; avoid locking already-installed offline study solely because a newer manifest exists.
- Restrict artifact paths to approved HTTPS hosts, expected repository/reference and relative paths; reject traversal, credentials, unexpected schemes/ports and untrusted redirects. Apply restrictions after redirects too. Signature and hash verification apply to both CDN and origin fallback.

### 5.3 Manifest example — illustrative, not a valid release

```json
{
  "schemaVersion": 1,
  "releaseSequence": 42,
  "releaseId": "v1.4.2",
  "releasedAt": "2026-12-06T10:00:00Z",
  "minAppVersionCodeForSync": 1,
  "config": {"path": "config/master_config.json", "sha256": "<64 lowercase hex characters>"},
  "packs": [{
    "packId": "uttarakhand_gk",
    "title": {"hi": "उत्तराखण्ड सामान्य ज्ञान", "en": "Uttarakhand GK"},
    "commission": "ukpsc",
    "accessTier": "free",
    "version": 1,
    "format": "full-snapshot-v1",
    "compression": "zstd",
    "cipher": null,
    "sha256": "<64 lowercase hex characters>",
    "compressedBytes": 168420,
    "uncompressedBytesMax": 4000000,
    "questionCount": 1250,
    "path": "packs/uk_gk_v1.json.zst"
  }]
}
```

Placeholders above are deliberately invalid and must be replaced by generated values. `sha256` hashes exact downloaded artifact bytes. For Pro, this means ciphertext, not plaintext; include cipher format/key ID, nonce and authenticated metadata as defined in §8. Signed metadata must not leak paid content. For media, bind each content hash and tier to signed pack/media metadata; treat paid media like paid packs.

### 5.4 Signing key lifecycle

- Separate content-release signing keys from backend entitlement-signing and Play app-signing keys; separate staging and production.
- Protect signing keys via secret manager/HSM where available; least-privilege CI, protected branches/tags, required review, minimal workflow permissions, pinned actions, audit trails and no untrusted PR access to secrets.
- Ship at least one currently trusted public key and support overlapping key IDs for planned rotation. A trusted-key update must be authorized by an already trusted uncompromised root or an app update. Publish rotation test vectors and runbook.
- For a compromised trusted root, revoke the affected release channel, publish an app update with new trust anchor and recovery instructions; an attacker with the old root can sign malicious updates, so old-key-signed revocation alone cannot restore trust. Decide how existing offline installs are warned once connected.

### 5.5 Sync state machine and download

```text
Idle -> CheckingDiscovery -> VerifyingPointer -> CheckingManifest
     -> VerifyingManifest -> Downloading -> Validating -> Committing
     -> Done | RecoverableError | UpdateRequiredForSync
```

A sync attempt exposes non-decreasing progress only when a meaningful total is known; retries/cancel/restart start a new attempt. Never report completion before commit. Expose per-pack success, installed version and failure separately. A pack is atomic; a multi-pack release need not be globally atomic.

For each changed full snapshot:

1. Enforce host, TLS, size, timeouts, redirect, available disk and content-type sanity checks; stream to a unique private temp file. `compressedBytes` is verified, not trusted as a memory allocation instruction. Avoid putting tokens in URLs.
2. Compute SHA-256 over downloaded bytes; compare exact length and constant-time hash where applicable. For encrypted packs authenticate/decrypt before decompression; reject on tag failure.
3. Stream Zstd off main thread with enforced compressed-byte, total output, window and item limits; parse and validate the complete pack. Reject whole pack on any invalid item, cross-pack UUID collision, count mismatch, unsupported schema, malformed JSON, or limit failure. Never prune based on a partially parsed/invalid pack.
4. In one transaction UPSERT permitted content fields while preserving bookmarks/notes/attempt references; mark previously active questions missing from this valid complete snapshot deleted for this pack only; update pack metadata, FTS, and release installation status. Snapshot seed ownership explicitly; do not infer it from `source`.
5. Delete temp files in `finally`; on next startup clean abandoned temp files. Keep prior installed data if any step fails, including cancellation, low storage, power loss, malformed content or rollback. Media GC runs only after successful commit and accounts for installed active content and attempt snapshots.

Retries: exponential backoff with jitter, bounded attempts and overall deadline. Distinguish permanent validation/signature errors from transient I/O. A circuit breaker is per origin, has a reset policy, and cannot skip verification on fallback. Respect metered-network and user download preferences. WorkManager scheduling, background execution, CDN latency and 304 responses are not guaranteed.

---

## 6. Content schema and editorial contract

### 6.1 Pack structure

A pack is a complete snapshot with `schemaVersion`, `packId`, `version`, `questions[]`, optional explicitly typed metadata and hashes. The manifest binds its pack ID/version/count; the client compares all three. V1 UUIDs are globally unique across all packs. A question belongs to one pack; moving it requires a reviewed migration that preserves UUID and user state. Seed questions must have a defined owner; remote promotion/migration is explicit, not inferred from source text.

Question fields:

```json
{
  "uuid": "ukgk-hist-0042",
  "subjectId": "uttarakhand_gk",
  "topicId": "katyuri_chand_dynasty",
  "commission": "ukpsc",
  "examTag": {"hi": "UKPSC PCS प्रारंभिक", "en": "UKPSC PCS Prelims"},
  "qType": "statement",
  "accessTier": "free",
  "difficulty": 2,
  "source": "UKPSC Lower PCS 2021",
  "sourceVerifiedAt": "2026-11-20",
  "stem": {"hi": "प्रश्न का पूरा पाठ यहाँ लिखें।", "en": "Write the full question text here."},
  "options": [
    {"id": "a", "text": {"hi": "केवल 1", "en": "1 only"}},
    {"id": "b", "text": {"hi": "केवल 2", "en": "2 only"}},
    {"id": "c", "text": {"hi": "1 और 2 दोनों", "en": "Both 1 and 2"}},
    {"id": "d", "text": {"hi": "न तो 1, न ही 2", "en": "Neither 1 nor 2"}}
  ],
  "correctOptionId": "c",
  "explanation": {"hi": "सत्यापित व्याख्या।", "en": "Verified explanation."},
  "mediaHash": null,
  "contentHash": "<64 lowercase hex characters>",
  "updatedAt": "2026-11-20"
}
```

Example text is illustrative only and not approved study content. V1 supports a single correct option for direct, not-correct, statement, match, assertion-reason and arrangement formats by presenting their complete bilingual structures in the stem/options. Structured subparts may be added in a versioned future schema; do not imply multi-answer support. Media can be optional or required; required media must be present before starting an offline attempt.

### 6.2 Validation rules

Run the same versioned validator in CI and app; CI fails a release on any invalid record. Client rejects the entire invalid snapshot and preserves installed state.

- Strict JSON parser, UTF-8, bounded nesting/string/array sizes, duplicate-key rejection, schema version and allowed enums.
- Non-empty globally unique UUID; subject/topic/commission/tier must match signed catalog policy. UUID format and length limits are defined in the machine-readable schema.
- Both Hindi and English required for V1 reviewed question stem, options and explanation; stem in each language at least eight non-whitespace characters. For future explicitly monolingual material, declare language availability and fallback rather than falsely label it bilingual.
- 2–6 options; unique stable non-empty option IDs; all option text non-empty; no duplicates after defined Unicode normalization, case/whitespace normalization appropriate to language. Correct option must exist exactly once.
- Difficulty within 1–5; valid dates; valid SHA-256 hex; consistent media references/tier; question count equals manifest count; enforce declared uncompressed size and hard app limits.
- `contentHash` is SHA-256 over a documented canonical representation of content fields, excluding mutable user state and the hash itself. Define canonical ordering and normalization, and provide cross-language fixtures before implementation. Artifact SHA-256 remains independent.
- Parse HTML through a maintained allowlist sanitizer: `b`, `i`, `strong`, `br`, `sub`, `sup`, with **no attributes**. Remove scripts/styles/unsafe nodes and reject dangerous links; render safely without executing HTML/JS. Prefer plain text or typed rich-text spans. Sanitize before storage/render and test malformed encodings.
- No raw user data, paid question snapshots or secrets in logs. Error reports contain pack ID, item ID if safe, validation category and release ID; never entire content.

### 6.3 Editorial workflow

Review source rights, source citation, answer key, bilingual equivalence, difficulty/topic tags, dated facts, media ownership, accessibility text and updated timestamps. Require two-person approval for paid/free release and corrections. Support flagged/dropped questions and corrections through new releases; define whether historical attempts use their frozen answer keys (V1: yes) or are recalculated through an explicit future migration. Publish correction and takedown runbooks.

---

## 7. Local storage, FTS and recovery

### 7.1 Security and keys

Generate a 256-bit random SQLCipher database secret. Generate an Android Keystore AES-GCM wrapping key; store the wrapped DB secret, IV and authentication tag in app-private storage with format/version metadata. The SQLCipher passphrase/key must be unwrapped into app memory when opening the database; minimize lifetime, never log it, and acknowledge that a compromised process may invoke Keystore operations or access in-use plaintext.

Attempt StrongBox when supported and appropriate, otherwise use TEE or documented software-backed fallback. Check `KeyInfo` and expose honest security state; do not claim hardware backing universally. Define behavior for key invalidation, unsupported hardware and migration: show recovery/export options when possible; never silently create a new DB over an existing inaccessible one. Use a separate domain/key for DataStore encryption; Proto DataStore itself is not encrypted by default.

Set SQLCipher key before accessing DB, enable and verify `foreign_keys=ON` on each connection, `journal_mode=WAL`, and documented sync settings compatible with chosen library. Test actual behavior on the shipping SQLCipher build. Use transactions, proper concurrent access, migration tests, integrity checks and storage-full handling. Encrypt sensitive media or cache files; ensure temp files do not leak paid plaintext.

### 7.2 Logical schema and constraints

Actual Room entities and migrations are implementation artifacts; the following logical contract is binding. Use explicit `FOREIGN KEY`, `CHECK`, `UNIQUE`, indexes, and transactions; enabling foreign keys alone does not create relationships. Save timestamps in UTC epoch milliseconds; define ISO date-only content dates separately.

- `packs(pack_id PK, title_hi, title_en, commission, access_tier, version, artifact_sha256, installed_bytes, question_count, origin, installed_at, release_sequence)`. Origin explicitly distinguishes starter/remote; do not overload citation `source`.
- `pack_meta(key PK, value)`: accepted discovery sequence/hash, verified cache metadata, schema version and sync data. Never treat arbitrary values here as proof of entitlement.
- `questions(uuid PK, pack_id FK, subject_id, topic_id, commission, q_type, access_tier, difficulty, source, source_verified_at, stem_hi, stem_en, options_json, correct_option_id, explanation_hi, explanation_en, media_hash, content_hash, content_updated_at, is_bookmarked, deleted_at)`. Index active subject/topic and pack. `UPSERT ... DO UPDATE` updates content only; never `INSERT OR REPLACE`. Soft-deleted rows remain addressable for references and are filtered out of new sessions/search.
- `attempts(attempt_id PK, mode, title, rules_snapshot_json, total_questions, duration_ms, timer_state, status, score, correct_count, wrong_count, skipped_count, started_at, ended_at, submitted_at)`. Status enum, score precision and legal transitions enforced. Keep durable timer anchors as described in §9.
- `attempt_answers(attempt_id FK, question_uuid, order_index, question_snapshot_json, chosen_option_id, is_correct, is_marked_review, is_visited, eliminated_options_json, ms_spent, PK(attempt_id, question_uuid), UNIQUE(attempt_id, order_index))`. Snapshot includes text, options, correct answer, scoring rule, subject and required media reference/version. Snapshot must remain usable if original content changes/deletes; don't depend on cascade-delete of questions.
- `srs_cards(question_uuid PK/FK, scheduler_version, scheduler_state_json, due_at, last_review_at)`; `srs_reviews` as needed for deterministic history. Include all state required by the chosen FSRS implementation, not only a subset guessed in the PRD.
- `user_notes(question_uuid PK/FK, body, updated_at)` with size limit; reports use `report_uuid PK`, `question_uuid`, category, sanitized body, state, retry count, remote reference, reply metadata, created/updated timestamps. Never store credentials here.
- `entitlements` stores signed server-issued license and locally encrypted delivery material; it is not a source of independent purchase truth. Ad-unlock records store grant ID, tier/scope, grant time and expiry. Define reset/reinstall semantics.

Question clearing must preserve attempts, notes and bookmarks. For paid snapshots, encrypt at rest and gate future viewing under entitlement policy; retain the result summary even if content access has expired. Deletion/reset behavior must be confirmed with the user and must not assume cloud recovery.

### 7.3 FTS and search

Use the exact SQLCipher SQLite build with FTS5 enabled and verified in release builds. Maintain external-content FTS via correct insert/update/delete triggers or transactionally maintained index; provide initial build and repair/rebuild migration. Index Hindi and English stems/explanations and user notes in a compatible design (e.g., separate notes index joined by UUID). Ensure soft-deleted/inaccessible paid content is filtered, and note changes update the index.

Normalize Unicode consistently; define tokenization, matra handling, query escaping, prefix and case behavior. Bind parameters and limit query length/results; malformed FTS syntax must not crash. Test Hindi matras, conjuncts, composed/decomposed forms, English, notes, updated/deleted content and BM25 behavior on actual native SQLite.

### 7.4 Backup, reset and data recovery

Keystore keys and ciphertext tied to a device cannot be assumed portable. Define Android cloud/D2D backup exclusion rules for the encrypted DB, wrapped keys, sensitive files, caches and tokens unless a tested recovery scheme exists. V1 default: local progress survives normal updates/process death but **is lost on uninstall, device loss, or unconfigured device transfer**. Clearly disclose this before local reset and in help.

Provide an optional user-initiated encrypted export/import of bookmarks, notes, attempt summaries and SRS state using a user-provided recovery passphrase and a reviewed authenticated encryption format; specify version, KDF, salt, nonce, integrity check, size limit, recovery warning and conflict resolution. Never export Pro decryption keys or raw purchase tokens. Import must be atomic and re-encrypt using the new device's DB key. If export/import is not implemented, mark it out of scope in release notes and do not claim recovery. Reset offers explicit choices for downloaded packs vs all local data, with confirmation; it does not cancel a Play subscription or delete public GitHub content.

---

## 8. Backend, Play Billing, integrity and paid content

### 8.1 Backend boundary and requirements

Backend owns secrets and provides authenticated/abuse-controlled endpoints for entitlement verification, offline license issuance, paid key delivery and reports. Choose provider, deployment region, costs, retention, on-call owner and recovery objectives before launch. It requires durable storage for purchase processing, entitlement state, idempotency keys and report mapping. Publish OpenAPI/JSON schemas, compatibility rules, timeouts, errors, rate limits, request size limits, privacy policy, and staging environment.

Use Google-recommended server-side verification with least-privilege service accounts, no client-embedded Play API credentials. Validate caller inputs independently; require TLS; verify Play Integrity request details server-side as described below. Do not treat Integrity as identity or as a substitute for purchase verification.

### 8.2 Purchase lifecycle

1. User chooses an available Play product; app displays Play-provided localized price and terms. Billing listeners and `queryPurchasesAsync` reconcile purchases on startup/resume and reconnect.
2. Send purchase token and relevant request context to backend over HTTPS; never log or expose token. Validate product, package, purchase state and token with Google Play Developer API. Grant only verified `PURCHASED`, never `PENDING`. Idempotently associate a token with the appropriate entitlement/device policy.
3. Acknowledge initial eligible purchases promptly, within Play's required window; backend acknowledgment is preferred. Handle lost callbacks, retries, duplicate events and explicit error states.
4. Reconcile renewals, cancellation, expiration, grace, account hold, refunds, chargebacks, voided purchases, product changes and linked tokens using Play Developer API and RTDN where available. RTDN is a notification, not final state: deduplicate `messageId`, fetch current authoritative purchase state, and periodically reconcile missed events.
5. Restore purchases online with the relevant Play account. V1 does not promise recovery of local progress or a universal app account across devices. Set and document device/concurrency limits if any; avoid unfairly denying legitimate transfers.
6. No subscription cancellation via local reset. Link to Play subscription management and provide an accessible support/refund route.

### 8.3 Standard Play Integrity

Prepare the token provider on launch/network availability as appropriate. On a sensitive online request, calculate a stable SHA-256 request hash binding relevant operation, request ID/challenge and request payload; request the token and send it to backend. Backend asks Google to decrypt/verify and checks package, request hash, freshness, recognized app/certificate, configured device/licensing signals and replay policy. Handle invalid provider by preparing again, network errors, quotas and supported-device exceptions. Never embed decryption credentials in app or trust a client-supplied `isVerified` flag.

Define policy tiers rather than treating every unavailable/unevaluated result as fraud. Free offline use remains available. If online verification fails, explain what is unavailable and allow retry/support; do not lock existing verified Pro inside its valid offline license solely for a transient outage. Installer information is an additional signal, not standalone proof.

### 8.4 Offline license and content-key policy

- Backend verifies purchase + its current integrity/risk policy before issuing a signed entitlement license with issuer, key ID, license ID, app/package and product IDs, scope/pack IDs, installation/device binding policy, issued/expiry times, and entitlement version. Use a separate backend signing key and pinned verification keys/rotation plan. Do not store or call it a cached Integrity verdict.
- License expires at the earliest of a server-chosen grace limit (default **7 days**, configurable only through trusted backend policy) and known entitlement expiry. Renew on successful online verification; maintain existing access within its actual valid period during transient outages. Refund/revocation cannot be enforced while fully offline.
- Encrypt each Pro pack and Pro media using a versioned reviewed authenticated-encryption scheme (e.g., AES-256-GCM, with unique nonce per key and authenticated pack/version metadata). Generate and manage content keys securely; deliver a key only after server-side entitlement verification over TLS, preferably wrapped to a device-bound key under a reviewed protocol. Cache key material encrypted with Keystore-backed wrapping as supported; retain only as long as needed. A shared symmetric key embedded in the APK is prohibited.
- Locally verify license signature, scope and expiry before decrypting/showing Pro material. Tie license to an installation key where supported, but do not claim device binding defeats a compromised client.
- Use monotonic elapsed time while boot/session continuity exists; persist trusted server-time and boot-related anchors. Detect obvious wall-clock rollback/reboot anomalies. On ambiguous time require online revalidation when possible; document that no purely offline implementation can guarantee a trustworthy clock, tamper-proof expiry, or immediate revocation. Define a fair support/recovery path; never imply absolute protection.
- An active already-started mock may be completed and its result summary retained if license expires mid-session; accessing paid review content afterward follows the entitlement policy. No new Pro session starts without a valid license.

### 8.5 Rewarded unlock and ads

Define tier enum once as `free | ad_unlock | pro`; map legacy input only via explicit migration. A rewarded unlock is scoped to the specified pack/content for 24 hours after an actually earned reward, with clear duration and non-transferability. User explicitly opts in and sees terms before each ad; skipping does not break normal free use. No ads during any active exam. Use cancellable ad-loading timeout (up to 8 seconds), cancel on completion/failure/lifecycle disposal and handle no fill, network loss, duplicate callbacks and late callback after timeout.

Client callback-only reward grants are best-effort and can be patched; if server-verified reward is a product requirement, validate provider server-side callbacks with idempotency and use the backend. Implement applicable consent, privacy options, age treatment and Play/AdMob policies; test with test ad units only.

---

## 9. CBT and practice engine

### 9.1 Configuration and question selection

Each paper definition includes immutable ID/version, commission, title, subject distribution, duration, allowed question types, count, per-question marks and negative-mark rule, randomization policy, availability tier, language support and source. V1 is single-correct MCQ. Builder supports subject, difficulty, 10–100 count and `all | unseen | wrong_before | bookmarked`; insufficient matching questions produces a clear choice, never silent padding.

At start, within a transaction generate a UUIDv4 attempt and freeze selected question snapshots, ordering/options, full scoring configuration and required media references. No active attempt depends on a future pack update or network. Background sync may proceed without mutating the snapshot. Do not return answer/explanation through exam-facing application APIs before submit; acknowledge content on a client can still be inspected by a determined attacker.

### 9.2 Countdown and process death

- Exam runs continuously after start, including background and Save & Exit; practice is untimed unless explicitly configured. Confirm this policy before starting. Persist timer anchors and all user actions transactionally; derive remaining time from persisted timer anchors rather than treating a decrementing counter as the source of truth.
- Within the same boot use `SystemClock.elapsedRealtime()` including sleep and a persisted elapsed deadline. Persist wall-clock start/deadline and boot/session marker to support process recreation. On relaunch in the same boot derive remaining from elapsed deadline; timer ticks are presentation/checkpoints, not the sole authority.
- After reboot or detected inconsistent wall/monotonic time, use the persisted wall deadline as a best-effort fallback, flag uncertainty, and follow a transparent recovery policy: do not grant time beyond the stored original duration; prompt user to continue or submit, log a local non-PII reason. Online server time may help only when available. Offline clock manipulation cannot be fully prevented.
- Expired sessions submit automatically and exactly once when the app next runs. No background process is assumed to execute precisely at expiry. Answer/review/elimination changes save immediately; periodic timer checkpoint no more than 5 seconds while visible is supplementary. Per-question time uses monotonic intervals and explicit background policy.
- Session actions are Continue, Save & Exit (timer continues), and Submit. After process death, resume if still eligible; otherwise auto-submit.

### 9.3 State and scoring

Question states: `unvisited`, `visited_unanswered`, `answered`, `marked_unanswered`, `answered_and_marked`. Elimination is independent of chosen answer; selected option may be changed/cleared. Review marking never changes correctness.

For each question: correct earns its snapshotted marks; wrong subtracts `marks × negative_ratio`; unanswered earns zero; marked questions are graded if answered. A paper can set ratio 0, 1/4 or 1/3. Use rational/integer-based or decimal arithmetic with documented rounding; no floating-point surprises. Example: marks 2, correct 10, wrong 4, ratio 1/4 = 18. Accuracy = correct / attempted × 100, with explicit zero-attempt state; avg time denominator and capped/background policy must be shown.

Submission uses a transactional status transition `in_progress -> completed`, conditional update/idempotency and a client-side re-entry lock. Timer expiry and user submit racing must yield one completed record and identical score. Results include raw/negative breakdown, accuracy, skipped, time and per-subject statistics, and wrong/marked review filters. No ranking/normalization claim without a defined official rule.

---

## 10. Adaptive revision and analytics

- Wrong submitted answers create or update learning cards; correct answers do not silently create fake review history. Duplicate submission must not duplicate cards/reviews.
- Pin a maintained FSRS implementation/version, default parameters, exact serialization, desired retention, scheduler timezone/day boundaries and migration strategy. Record reviews with Again/Hard/Good/Easy; only a user rating invokes a review transition. Define repeat-review/undo behavior and due ordering. Validate against published reference test vectors for the pinned implementation.
- If answer key or question meaning changes, flag card for re-evaluation/reset according to versioned policy; do not silently erase learner state.
- Mastery/weakness calculations are transparent and based on real attempts, with minimum sample threshold and empty/insufficient-data states. Define which modes count and prevent duplicate scoring.

---

## 11. Feedback and reply loop

- A report is user initiated with category `wrong_answer | typo | translation | outdated | other`, a length-limited optional description and consent notice explaining publication/retention. Avoid names, emails, notes, purchase tokens and full paid question text. For Pro report use question ID plus safe metadata; support staff access private content through an authorized system if necessary.
- Generate a client `report_uuid`; persist locally as `queued`, then unique WorkManager job sends to backend. Backend validates/sanitizes, rate limits, handles abuse and creates an issue using a server-side least-privilege GitHub App credential. Store mapping durably; on timeout/retry reconcile using the report ID so one submission does not create multiple issues. Never put GitHub tokens in the APK.
- A random high-entropy report capability can authorize status/reply retrieval without forcing a login; store it encrypted and never include it in a URL or logs. It is a bearer credential and can be lost on reinstall. Backend must not let callers enumerate others' reports. Choose actual capability issuance and abuse protections during API design; security-review it before launch.
- Poll sanitized allowed replies with backoff/ETag where supported, track unread/read state, handle closed/deleted issues and API rate limits. A public GitHub issue is public and cannot be promised private or fully erasable; describe retention and takedown/contact path. Offline queuing is best-effort; queued local reports disappear on uninstall unless exported by a separately approved design.
- If backend unavailable, retain queue and offer retry or user-initiated email support; do not claim automatic submission succeeded.

---

## 12. Platform-level security and service contracts

- Apply Android `FLAG_SECURE` while protected Pro material or an active mock is being accessed; clear it when the protected context ends. It is a capture deterrent, not complete copy protection.
- No banner or rewarded ad may be served within an active exam. Rewarded access and other monetization actions cannot change a running attempt's snapshot or rules.
- If deep links or external intents are implemented, validate the destination and identifier, and perform the same entitlement and session checks as any other entry point. External data must never be treated as authorization.
- The domain layer must return explicit loading, offline, unavailable, recovery, unsupported-version, pending-purchase and error states rather than fake success; how these states are presented is outside this PRD.

---

## 13. Notifications, media, updates and observability

### 13.1 Reminders

User-configurable approximate local morning/evening reminders for due cards/tests. Request Android 13+ notification permission in context after a completed study session or explicit enable, never on cold launch. WorkManager may run late due to OS constraints; do not promise exact times. Handle timezone, reboot, permission denial, channel changes, quiet hours and duplicate scheduling. Prefer inexact scheduling; request exact-alarm permissions only if future product requirements and applicable platform policy justify them.

### 13.2 Media

Free media uses signed metadata/content SHA-256 verified on download; Pro media is encrypted/authenticated like Pro packs. Store in private bounded cache with size accounting and low-storage handling. Include alt text. Pin media needed by active attempt snapshots; after successful content commit, GC only verified orphan files not referenced by active content or retained snapshots. A missing required diagram prevents starting that question set offline; optional media shows a useful fallback.

### 13.3 Updates and review

Check Play update availability and allowed type. Flexible updates are optional and user-consented; immediate flow only when available/appropriate. A signed `minAppVersionCodeForSync` can stop unsupported new content installation; preserve existing compatible offline content unless a separately justified, reviewed safety issue requires stronger restrictions. Handle staged rollout, offline, Play unavailable and no compatible update; show actionable support path.

Request in-app review after a completed 25+ question test when appropriate; avoid gating by the user's exam score or soliciting only positive reviews. Apply a local maximum frequency of one request per 14 days, knowing Play has its own quota and may not display a dialog. Do not infer whether the user saw or submitted a review.

### 13.4 Telemetry and privacy

Crashlytics is optional until configured; use redacted operational breadcrumbs for sync error category, release ID, app version and device class. Do not transmit question text, notes, reports, purchase tokens, cryptographic secrets or PII. Crash/analytics SDK data collection, opt-outs and regional obligations must match privacy policy and Play Data Safety declarations. Catch errors at relevant boundaries; do not claim all runtime failures can always be safely recovered. No fabricated telemetry. Alert on backend errors, failed signatures, verification outages and queue backlog, without logging sensitive payloads.

---

## 14. Security, privacy and threat model

### 14.1 Goals and limitations

Defend against accidental corruption, CDN/origin content substitution without signing key, casual offline file inspection, unauthorized key delivery and common purchase/report abuse. Protect signing and backend secrets. Do not claim protection against a fully compromised app/device, physical camera capture, a stolen signing key, offline revocation delays, all replay on a fresh install, or compromised upstream authoring/account.

### 14.2 Required controls

- HTTPS only, no cleartext; supported TLS version/cipher policy based on minSdk and tested compatibility. If certificate pinning is chosen, ship backup pins, expiry/rotation and incident recovery; content signatures remain mandatory and independent of TLS.
- `android:exported` only where necessary, scoped intents, validated deep links, private storage, least-privilege permissions, dependency/SDK vulnerability review, SBOM, dependency verification/lockfiles, secret scanning, R8 rules and mapping upload under controlled access.
- Redacted logs; no silent catch; safe errors; strict network/JSON/media bounds; test decompression bombs, zip-like expansion, malformed frames and corrupt ciphertext.
- Privacy policy, support contact, data collection and retention inventory, user consent where legally required, local deletion/reset, incident response, key rotation and security disclosure contact. Review India and all distribution-region legal requirements with qualified counsel; do not assert legal compliance by specification alone.
- Users do not need an account for V1 free features. If accounts are introduced later, separately design account deletion, authentication, server data deletion and Play policy compliance.

---

## 15. Non-functional targets and performance budgets

Finalize minSdk/device matrix and measure before release. The following are **initial targets**, not blanket guarantees. Document hardware model, OS, build, data size, thermal/network conditions, repetitions and p50/p95 in CI or release report.

| Metric | Initial test target |
|---|---|
| First-run bundled seed | 150 reviewed questions; p95 ≤ 3 s on agreed low-end reference device after app starts; show setup/retry state if longer |
| Warm offline search | 10,000 indexed questions plus notes; p95 ≤ 100 ms for defined Hindi/English query corpus on agreed reference device |
| Resume/submit durability | No committed answer lost on kill; one result per attempt under submit race |
| Sync correctness | Signature/hash/validation failure never changes previously installed pack; interruption at any stage recovers safely |
| Resource ceilings | Define maximum compressed/decompressed bytes, Zstd window, per-pack question/media count, concurrent downloads, temporary disk and low-RAM peak memory from device testing |

Use release-build startup benchmarks and Baseline Profiles where supported. Measure Zstd, SQLCipher, FTS5 and network fallback on actual low-end ARM devices and 16 KB environments. First-launch speed, CDN latency and network delivery are dependent on real devices and connectivity.

---

## 16. Release pipeline and operations

1. Editorial approval and licensing checks; schema and fixtures versioned.
2. CI validates all input, global UUID ownership, counts, hashes and translations; tests paid plaintext isolation.
3. Build deterministic pack payloads, compress with pinned Zstd and resource bounds; encrypt Pro artifacts in controlled private environment. Produce signed config/media indexes; compute artifact byte sizes and SHA-256.
4. Build exact immutable manifest and signature envelope; sign with protected content key. Reproducibility means fixed serialization, dependency versions and documented build metadata; encryption nonces must remain cryptographically unique even if that means ciphertext differs between builds.
5. Publish unique immutable release/tag, verify all artifacts from both CDN and origin, then update signed discovery pointer last. Never mutate the exact release or rely on purging it. Protect releases/tags and audit approvals.
6. App release CI: static analysis, unit/instrumented tests, dependency/security checks, 16 KB ELF and ZIP alignment checks across native dependencies, R8 verification, baseline profile generation, AAB signing through controlled Play pipeline, privacy/Data Safety review and staged rollout.
7. Rollback: publish higher sequence pointing to approved content; for app code use Play rollback/release procedures. Maintain incident runbooks for exposed keys, malicious content, backend outage, broken pack, unavailable update, restore failure, GitHub rate limit and erroneous purchase entitlement.
8. Record costs, GitHub/CDN/provider rate limits, data retention, backup/restore of backend state, on-call contact and recovery objectives. Free tiers and external providers may change or impose restrictions; monitor actual usage and acceptable-use policies.

---

## 17. Automated verification and acceptance criteria

### 17.1 Unit and contract tests

- Signature test vectors: exact bytes, altered payload/signature/key, unknown key, key rotation, malformed encodings, duplicate JSON keys, stale/equal-sequence conflict, 304 cache and compromised-key recovery scenarios.
- Validator: each schema violation, global UUID collision, missing languages, duplicate option IDs/text, invalid answer, bounds, dates, dangerous HTML, malicious paths, truncated JSON, hash and size mismatch, Pro cipher/tag failure.
- Sync: CDN failure/fallback, redirect rejection, retry jitter/circuit reset, cancellation at every stage, storage full, process kill, parallel jobs, crash during commit, invalid snapshot and no pruning, seed migration, rollback release with higher sequence, media GC pins.
- CBT: 1/4, 1/3, zero and variable marks, rounding, skipped/marked, zero attempted, consistent snapshot after pack update, same-boot process kill, background, reboot, clock anomaly, time expiry, concurrent double-submit/auto-submit and restore.
- FSRS fixed reference vectors, timezone/day boundaries, duplicate event, repeat rating, correction and migration.
- Billing/backend: pending/purchased, acknowledgement retry, duplicate purchase/RTDN, renew/cancel/refund/void, ownership restore, bad token/request hash, expired provider, network failure, license expiry/clock anomaly, key access and idempotency. Use Play test tracks and test accounts, never real payment assumptions.
- Reports: offline queue, duplicate delivery/timeout, backend/GitHub rate limit, capability authorization, sanitization, abuse controls, redacted logs and public-content disclosure.

### 17.2 DB, device and integration tests

- Test the actual SQLCipher + Room build: key wrap/unwrap/fallback, invalidation, WAL recovery, transaction rollback, real FTS5, external-content triggers/rebuild, bilingual queries/notes, soft delete filtering, migrations, low-storage errors and backup/restore/export across devices.
- Test question and exam state transitions, process recreation, offline states, validated deep links, ads suppressed during exams and secure-window lifecycle at the platform/domain boundary.
- Integration tests against staging signing, CDN/origin, backend, GitHub test repo, Play internal test track and ad test environment. Test 4 KB/16 KB page device images and real representative hardware. Verify each shipped `.so` and actual packaged alignment.
- Test offline first install with network disabled, seed succeeds once, practice/search works; uninstall/reinstall behavior clearly matches documented data recovery policy.
- Security review: public artifact scan for Pro plaintext or secrets, backend authorization, key management, URL policy, private temp cleanup, supply chain, privacy and threat model. Run dependency scanning and independently review cryptographic protocol before production.

### 17.3 Launch gates

**Block launch if:** seed content is unlicensed/unreviewed; signed discovery/manifest cannot be verified; invalid sync can prune data; an attempt can be submitted twice or altered by sync; database migration/reset loses data silently; paid pack plaintext is publicly accessible; secrets appear in APK/repo; Pro is advertised as verified without backend verification; or critical privacy/Play requirements are unmet.

**Release checklist:** finalized device/SDK matrix and versions; actual content inventory; test results/performance budgets; backend and operational owner/cost; key rotation/incident procedures; Play product configuration and test evidence; legal/privacy review; staged rollout and rollback; accessible support channel.

---

## 18. Implementation order and definitions of done

### Phase 0 — decisions and prototypes

Finalize minSdk/target, ABIs, provider/cost, content rights, 150-question seed, security review and service/API ownership. Prototype SQLCipher + FTS5 + Zstd + 16 KB on chosen versions. Deliver documented threat model and machine-readable JSON/envelope test vectors.

### Phase 1 — free offline core

Seed, database/migrations, bilingual practice, timed CBT snapshots/timer/results, search, notes/bookmarks, revision, settings, and process-death tests. Works in airplane mode on first install. No placeholder production data.

### Phase 2 — verified free content pipeline

Content validation, signing/rotation, immutable release, signed pointer discovery, pack update, media, background scheduling and failure recovery. Verified installed data survives malformed releases and interrupted sync.

### Phase 3 — backend and monetization

Play Billing and Integrity backend, entitlement lifecycle, signed offline licenses, encrypted Pro distribution/key delivery, reward policy and support flows. Use test tracks and complete privacy/security reviews before release.

### Phase 4 — reporting and production hardening

Secure feedback/replies, reminders, updates, observability, export/import if approved, security tests, 16 KB checks, benchmarks and rollout runbooks. Disable any unfinished feature honestly rather than simulating it.

**Definition of done for every phase:** runnable code, configuration documentation, automated tests, explicit operational states, failure handling, no secret/fake success, reproducible build instructions and product-owner acceptance.

---

## 19. Implementation handoff to AI Studio / coding agents

Implement this specification in phases. First inspect the repository; don't claim existing functionality that isn't present. Generate a buildable native Android core with pinned compatible dependencies, tested modules, explicit TODOs for unavailable credentials/content, and no fake verified purchase or dummy statistics. Leave UI design decisions to the separate AI Studio design task. Use real test doubles in tests and clearly labeled development fixtures only. Don't embed private keys, service-account files or GitHub tokens. Where product decisions remain `TBD`, choose the least-privileged safe default and document the decision; do not silently claim the associated launch gate is complete. Deliver build/test instructions and a list of unimplemented production integrations.

---

## 20. Primary references (recheck at implementation/release)

- [Play Integrity standard requests and server verification](https://developer.android.com/google/play/integrity/standard)
- [Play Integrity overview and threat considerations](https://developer.android.com/google/play/integrity/overview)
- [Google Play Billing integration and purchase lifecycle](https://developer.android.com/google/play/billing/integrate)
- [Play Billing security](https://developer.android.com/google/play/billing/security)
- [One-time purchases and Billing library policy](https://developer.android.com/google/play/billing/lifecycle/one-time)
- [Android Keystore](https://developer.android.com/privacy-and-security/keystore)
- [SQLite FTS5 external content and tokenizers](https://sqlite.org/fts5.html)
- [jsDelivr documentation and immutable caching](https://www.jsdelivr.com/documentation)
- [GitHub REST authentication](https://docs.github.com/en/rest/using-the-rest-api/getting-started-with-the-rest-api)
- [Android 16 KB page-size support](https://developer.android.com/guide/practices/page-sizes)
- [WorkManager periodic work limitations](https://developer.android.com/develop/background-work/background-tasks/persistent/getting-started/define-work)
- [In-app update availability](https://developer.android.com/guide/playcore/in-app-updates/kotlin-java)
- [In-app review flow and quota](https://developer.android.com/guide/playcore/in-app-review)
- [AdMob rewarded ad policies](https://support.google.com/admob/answer/7313578?hl=en)
- [Android restore and device-bound ciphertext](https://developer.android.com/identity/sign-in/restore-credentials)

---

## 21. Follow-up systems audit: unresolved decisions and extra safeguards

This section records gaps identified by a second **specification-only** review. These are not claims that the corresponding code or services have been built or tested. The defaults below are recommendations; items marked decision required need product-owner acceptance.

### 21.1 P0 — decide before implementing paid access

1. **Purchase/device ownership in a guest app — decision required.** A Play purchase token proves a verified transaction to the backend; it is not by itself a durable application user identity, and Play Integrity is not a login. Decide lifetime vs subscription, product-to-pack scope, how many devices are allowed, device transfer/reinstall recovery, and how customer support resolves disputed bindings. No forced login is needed for free use; add an optional account or another independently reviewed recovery/linking mechanism only if reliable cross-device ownership is required. A client-generated installation ID alone must not establish ownership. Do not promise both anonymous unlimited restore and strict anti-sharing.
2. **Define the key-delivery protocol before production.** Document installation public-key registration, proof of possession, device binding, key exchange/wrapping algorithm, server identity, request freshness, authorization, key rotation, lost key and reset. Use reviewed cryptographic libraries/protocols, not an improvised scheme. TLS protects transport but does not by itself solve device binding or prevent a modified authorized client from extracting plaintext. Test stolen token, replay, reinstall, supported hardware fallback and device replacement.
3. **Choose shared key versus per-entitlement delivery explicitly.** Encryption may use a pack-level content key, but granting that key to authorized devices does not make it individually revocable once extracted. Version and rotate pack keys on future releases after compromise; past downloaded keys/content cannot be recalled offline. Backend should issue only keys covered by a valid license and enforce its device/abuse policy.
4. **License renewal ordering and race.** Verify current Play entitlement and the bound integrity request first; issue a new signed license and authorized keys only after backend records the decision. An offline license cannot extend beyond verified entitlement expiry. Specify behavior for integrity unavailable, expired provider, refund received during offline grace and app killed during renewal; keep the last still-valid license atomically, never extend it from local time alone.

### 21.2 P0 — local data and sync correctness

5. **Clear pack and question ownership — decision required.** Define a signed starter-to-remote migration and use an atomic transfer of ownership. Ordinary imports reject a UUID already owned by a different pack; pack deletion cannot erase a migrated question, notes, or an attempt. Reject a new pack that changes ownership without an approved migration; cover collisions between bundled and downloaded packs in CI. A release removing an entire pack needs explicit signed retirement policy; omission from a partial manifest must not mean deletion.
6. **Actual removal vs user progress.** 'Clear downloaded pack' removes or marks content unavailable without cascading away snapshots, notes, bookmarks or review history. Model tombstones/retained question identities or separate user-state tables so foreign-key constraints and user-data preservation are both possible. Define whether a cleared pack can be re-downloaded and how its retained state reconnects. Test free/Pro clearing, soft deletion and later reintroduction.
7. **Snapshot completeness and corrections.** Capture question/option version, marks, answer key, paper rules, required media hash and permission/tier at start; include explanations needed for future review if product policy permits. Historical results remain based on their original snapshot. A later answer-key correction must be versioned; if regrading is introduced, record original and revised scores in a separately approved auditable migration. Do not silently change history.
8. **Reboot and wall-clock uncertainty.** Persist the last valid remaining-time upper bound in addition to the monotonic deadline. On reboot or clock anomaly cap recovered time by both original duration and the last persisted bound; use wall time only to reduce it when plausible. Any uncertain offline recovery remains best effort, may lose up to the checkpoint interval, and can still be manipulated; it is unsuitable for high-stakes proctoring. Record an uncertainty flag and provide a support/retry policy. User interactions and submit/expiry must be serialized with DB transactions.
9. **Storage and plaintext handling.** Estimate space for old pack, new ciphertext, bounded decoding, encrypted database/WAL and media before import; preserve the old release on low disk. Stream where practical and avoid plaintext Pro temporary files, logs, exported backups, notifications and public caches. A shared encrypted database protects at rest but does not enforce Pro access by itself: every search, notes association, practice, result-review, export, media and API path must check tier/entitlement consistently. Include Pro expiry during an ongoing attempt and cached/FTS result leakage in tests.
10. **DB implementation reality.** FTS5 and SQLCipher/Room integration depend on the exact library and SQLite driver; Room does not automatically create an FTS5 schema merely because the PRD says so. Prototype and test the chosen native driver, FTS5 DDL/triggers, Room migrations, pooling and WAL configuration together before fixing dependencies. Document pinned versions and compatible alternatives if the combination fails.

### 21.3 P1 — operational and product safeguards

11. **GitHub report duplicate edge case.** A successful GitHub issue POST may time out before the backend receives the issue number. A local idempotency key alone cannot make that external write atomic. Use a durable outbox, unique report marker, serialized worker and reconciliation/search before retry; if the outcome is ambiguous, retain an `unknown/reconciling` state instead of immediately retrying. GitHub search/index latency or outages may still cause duplicates: add operator reconciliation and do not promise mathematically guaranteed exactly-once issue creation.
12. **Content quality and freshness.** Classify dated questions and notices by subject/source/review date; add reviewed-at, optional valid-until, correction reason and replacement references. Expired content can be flagged or excluded from new mocks by signed policy while historical snapshots remain intact. Validate bilingual answer consistency and copyright before release. Do not automatically ingest unverified exam alerts.
13. **Paper rules deserve a versioned content contract.** Publish a validated paper-definition schema and fixtures for section distribution, question selection, unique IDs, difficulty constraints, language availability, marks, negative ratio, duration and low-inventory behavior. If the official commission changes rules, publish a new paper version instead of rewriting active attempts.
14. **Endpoint limits and monitoring.** Define request and response schemas, authentication/authorization per endpoint, rate/concurrency limits, quotas, abuse mitigation, retryable vs permanent error codes, deadline, idempotency window, retention and deletion, audit logs and production incident ownership. GitHub, Google Play, CDN and serverless dependencies have independent quotas and failure modes. A chosen free tier is not an availability or cost guarantee.
15. **Release compatibility and retirement.** Each signed artifact must declare schema compatibility; reject unsupported formats without replacing current content. Define pack retirement versus temporary absence, manifest/pointer rollout order, partial CDN propagation and installed pack versions. CI must simulate mixed cached release states and verify last-good data is retained.
16. **Operational monitoring and disaster recovery.** Define named owners, error and verification-failure alerts, backup/recovery of backend entitlement/report data, periodic restore drills, credential rotation, release signing incidents, abuse response, cost budgets, and outage communication. Signing key backups must be protected and independently recoverable. Exact recovery point/time objectives are decision required; do not fabricate them.
17. **Pro entitlement and ad expiration are distinct.** Centralize entitlement decisions using verified Pro license, scoped ad grant and free tier; test clock anomalies, session grace, consent denial, no-fill, duplicate rewards and the same content in multiple modes. Client-only rewarded grants are explicitly best effort.
18. **Observability privacy.** Failure reasons must be actionable without logging stems, notes, capability secrets, purchase tokens or key material; define retention and alert thresholds with the actual provider. A public GitHub report cannot be fully erased from third-party caches; offer a private support route when confidentiality is needed.

### 21.4 Product decisions still open before launch

| Decision | Why it matters | Suggested starting point, not yet approved |
|---|---|---|
| Backend budget/provider | Verified Pro/reporting require operations | Small serverless backend with durable DB and spending alerts; choose region and monthly cap |
| Pro product | Billing, license scope and refund behavior depend on it | Choose one-time or subscription and publish exact coverage before coding |
| Devices/recovery | Guest purchase restoration and anti-sharing conflict | Free guest; support normal Play-account restore; define limit and support procedure before imposing one |
| Progress portability | Device-bound DB may be lost | Ship tested passphrase-encrypted user export/import before calling progress recoverable; otherwise disclose local-only |
| Offline grace | Availability vs revocation risk | Up to 7 days, never past known subscription expiry; get explicit product approval |
| Exam on exit/reboot | Fairness and continuity | Timer continues when exiting; cap recovery to last persisted bound; disclose offline time limitations |
| Content coverage | Product value and license risk | 150 reviewed bundled questions plus a dated editorial roadmap; no invented official data |
| Reminders and analytics | Privacy and complexity | Local calculations first; network telemetry opt-in/controlled as policy requires |
| Target devices and performance | Native compatibility and realistic acceptance tests | Define low-end reference devices, minSdk/ABIs, storage and p95 budgets after prototype |

### 21.5 Additional product ideas — proposed, not mandatory V1

- **Syllabus coverage map:** versioned, editorially curated subject/topic mapping and per-topic completion based on real attempts; do not claim complete official coverage without verification.
- **Personal weak-topic recommendations:** transparent weighted counts of wrong/recent attempts with minimum sample sizes; default to simple deterministic rules, not unvalidated AI scoring.
- **Daily offline mini-test:** deterministic selection from installed authorized questions, no network or duplicate score inflation; user can opt in to approximate reminders.
- **PYQ source and correction history:** question-level exam/year citation, answer-key provenance, last review date, and versioned correction notes; confirm licensing and source authenticity.
- **User-controlled progress backup:** passphrase-encrypted export/import of eligible user state; prioritize if users changing phones are common.

These are product proposals. Do not add scope, accounts, cloud sync, ranking, AI generation, or paid services without explicit approval and a new acceptance contract.

---

## 22. Premium core-system plan — engineering and learning quality

**Purpose:** Premium means trustworthy content, exam-correct results, meaningful revision, dependable offline behavior and respectful paid access. It does not mean fabricated scores, decorative features, or maximum technical complexity. This section extends the core requirements above and intentionally contains no visual/UI design.

**Status and precedence:** Requirements explicitly marked **Baseline** refine existing V1 systems. Items marked **Proposed** are recommendations for product-owner approval and are not new launch commitments. Existing security limitations and open decisions in §§0 and 21 remain binding; no new optional feature changes purchase or privacy policy automatically. The actual app, content, backend and tests do not yet exist in this repository.

### 22.1 Content quality is the first premium feature

**Baseline:** Maintain a versioned, signed curriculum catalog containing commission, exam/paper, subject and topic identifiers, bilingual labels, valid-from date, citation to a verified syllabus, and reviewer/verification metadata. The data team must not claim official completeness or affiliation without evidence. A question maps to one primary topic for analytics; other topic references are optional metadata. IDs remain stable across renamed labels. If syllabus coverage is incomplete, retain the actual coverage state rather than filling gaps with generated material.

**Baseline question quality gates:**

1. Review provenance/rights, fact/source date, answer-key evidence and explanation, Hindi-English equivalence, duplicate content and paid/free classification before publication.
2. Any disputed factual answer is tracked through `reported -> under_review -> confirmed | corrected | rejected`; every transition is attributable to an authorized reviewer. This is an internal editorial workflow, not a promise that a GitHub issue will be processed immediately.
3. A correction gets a new question/content version, correction reason and review date in the next signed release. Prior attempt snapshots and original scores remain unchanged; future users receive the corrected version. Where a correction makes an old question unsafe or factually misleading, define a signed retirement/takedown policy. Do not silently modify historical attempt snapshots.
4. Date-sensitive content can have a reviewed validity window; do not infer that all unexpired questions are correct. Official alerts require an independently verified source, issue date and expiry. Signed notices that have expired must not be treated as current; offline or manipulated clocks make freshness best effort.
5. Editorial release metrics include total reviewed items, known content gaps and unresolved critical reports. Never count unreviewed questions as premium inventory. Public source metadata must not expose licensed Pro question text.

**Acceptance:** CI rejects an invalid content release; an installed prior release and existing user data remain unchanged. A corrected question changes future sessions but not an in-progress or completed attempt. Reported content remains traceable to a source/version without logging the stem or exposing paid content.

### 22.2 Versioned paper engine

**Baseline:** Each locally available test is generated from a signed, versioned paper definition, not from hardcoded UI labels. A definition contains `paperId`, `version`, commission/exam identifiers, question count, duration, section IDs, selection rules, per-section or per-question marks, wrong-answer penalty ratio, language requirements, authorized tiers, and a source/review date. Define negative marking as a rational numerator/denominator of the question's marks. Date-specific official rules are editorial inputs, not hardcoded claims in this PRD.

**Generation contract:**

- Select only installed, active, valid and currently authorized questions with compatible language and required media; no duplicate UUID within an attempt. Do not expose paywalled content through question selection or search.
- Validate section counts and constraints before starting. If there are not enough eligible questions, return an explicit `insufficient_inventory` result with available counts. Never silently lower the question count, alter an official paper blueprint, substitute another commission, or insert dummy questions.
- Freeze the precise question set, order, options, per-question marks, answer keys, required media and paper rules transactionally at start. Store a stable creation ID and algorithm version. A seeded pseudorandom generator may be used for reproducible selection; do not use it to claim anti-cheat protection.
- Single correct answer is the only V1 scoring model. If section-specific marks or rules exist, use the snapshotted values. Never apply one commission's assumed negative marking to all papers.
- Score with exact rational/decimal arithmetic. Decide and document the display/rounding rule for each paper. A correct +2 and wrong -1/2 over 10 correct and 4 wrong produces 18. A marked question is scored if answered. Accuracy denominator is attempted, with zero-attempt explicitly undefined.
- Submit, auto-submit and user cancellation compete through one serialized transition; attempt row, answer evaluations, analytics source events and any mistake-bank inserts are committed once. Resume derives remaining time according to §§9 and 21, not from a UI tick.

**Acceptance:** Fixed paper fixtures produce the same totals across restart and later content updates. An invalid or short inventory cannot create a partial attempt. Race tests show one completed attempt and at most one derived completion event.

### 22.3 Learning data semantics and trust

**Baseline:** Use explicit, versioned definitions for every derived metric so analytics and recommendations cannot disagree:

- An **attempted question** has a submitted answer. For a completed CBT, all unanswered questions are skipped. For practice, specify when an item is finalized; intermediate option taps must not inflate totals.
- **Unseen** means no finalized attempt for that question on this installation. A bookmarked but never attempted question is unseen. Restored/imported history participates only after a validated import.
- **Wrong before** means at least one finalized wrong result in eligible completed/practice records, regardless of the latest result. A separate `latest_wrong` filter may be added later, but must not be silently substituted.
- **Accuracy** = correct / attempted; an empty denominator is unavailable, not 0% or 100%. Define mode and date filters in every aggregate.
- A question contributes once per finalized attempt to subject totals. Replaying submission or rebuilding aggregates must not create additional observations. Tag calculations with rules/version so a later algorithm upgrade does not silently rewrite historical records.
- Time attribution uses monotonic intervals where possible; explicitly cap or exclude background time according to the chosen session policy. A total duration is not automatically equal to the sum of per-question time.
- Old attempt results use the subject, marks and answer key captured at the time. Content corrections do not silently rewrite historical results; any future regrade is an explicit auditable operation.

**Acceptance:** The same fixed attempts yield the same totals after app restart, re-import of a duplicate event and aggregate rebuild. A skipped question is not counted as wrong; wrong and review flags remain independent. Test no-data and partial-data cases.

### 22.4 Smart revision without misleading claims

**Baseline:** Wrong answers enter the mistake bank exactly once per finalized attempt. The bank may have many observations for a single question but one current revision card per question. Record the pinned FSRS implementation/version and the user's actual recall rating. Do not fabricate review events or describe a heuristic as FSRS. Content corrections and retired questions must have an explicit card policy; no accidental deletion of user notes or history.

**Proposed recommendation algorithm, approval required:** Rank *eligible* topics on-device using a versioned, explainable rule: (1) due revision cards, (2) recent wrong attempts, (3) coverage gaps from the selected syllabus. Require a configurable minimum evidence count (initial suggestion: 5 finalized attempts per topic); otherwise return `insufficient_evidence`. Use a rolling window whose size and timezone are configured and versioned, not a secret machine-learning claim. The recommendation must identify the reason and never treat inability to access Pro content as a learner weakness. Do not claim an exam pass probability or predictive score without appropriate validation.

**Acceptance:** A single submitted wrong answer creates one card, no duplicate user rating, and no repeated analytics event on retry. Recommendation fixtures cover insufficient data, no due cards, content retirement, missing authorization, timezone changes and algorithm migration.

### 22.5 Optional offline study features

These are **proposals**, not mandatory for V1:

- **Daily mini-test:** Choose from installed, authorized, active and language-compatible items. Record chosen IDs and rules when started; the test works without the network and does not change mid-attempt. Treat the user's timezone/date changes as a product policy issue; do not promise anti-clock cheating or cross-device synchronization. A new daily test is not automatically available if eligible inventory is insufficient.
- **Syllabus coverage:** Match local finalized activity to the versioned syllabus. Distinguish `not started`, `started`, and coverage based on a documented rule; questions attempted do not prove syllabus mastery or official completeness.
- **Practice sets:** Version every selection filter and explicitly report insufficient matching inventory. Keep seen/wrong/bookmarked definitions consistent with §22.3.
- **Question correction history:** Keep editorial issue/release references and source dates; avoid including full Pro content in public history.
- **Encrypted user export:** Cover bookmarks, notes, local SRS state and attempt summaries only under the agreed export policy. Ensure paid snapshots, pack keys, report capabilities and purchase tokens are not accidentally exported. A restored summary without a licensed question snapshot may not support full question review; state that limitation. Unknown-schema or wrong-passphrase imports must fail without modifying existing data.

### 22.6 Reliability and data-safety matrix

| Event | Required core outcome |
|---|---|
| Fresh install offline | Seed verified and committed once; free starter functions work; unbundled packs and online purchase restore remain unavailable |
| Network drops during update | Staged artifacts are cleaned or resumed under explicit rules; last committed pack and saved progress remain intact |
| Signature, hash, ciphertext authentication or full-pack validation fails | Reject the release/pack before installation; do not prune existing questions |
| Storage fills during DB transaction | Roll back; do not mark install or seed complete; retain last usable data |
| Process dies during answer selection or submit | Committed writes survive; uncommitted writes may be lost; result transition remains idempotent |
| Content changes during active exam | Frozen snapshot and marking stay unchanged; new sessions use the new eligible version |
| Device reboots or wall clock changes | Apply the documented bounded best-effort timer and offline-license policy; never assert a trusted offline clock |
| Subscription refund while offline | Previously issued unexpired license can remain usable until its local expiry; revoke/deny renewal on later verified contact |
| Pro expires during exam | Permit completion of the existing started attempt under §8; prevent new Pro sessions and enforce review/access rules thereafter |
| GitHub report POST times out | Keep durable ambiguous/reconciliation state; do not assert guaranteed exactly-once external issue creation |
| Device lost, app uninstalled, or Keystore key invalidated | Recover only via the implemented, tested and user-enabled export/recovery mechanism; otherwise disclose loss instead of pretending a cloud backup exists |
| Unsupported new manifest schema | Preserve existing compatible installed content; do not trust the new release or force a destructive reset |

Test each failure on the actual release-compatible app/backend configuration where possible. No production-readiness claim until test evidence exists.

### 22.7 Security and trust boundary checklist

**Baseline:**

- One centralized access-decision service handles free, rewarded and verified Pro scopes, including data access through search, reports, sessions, saved snapshots, exports and media. Authorized active-session continuation is a narrow explicit exception, not a general Pro extension. Test enforcement on every domain route.
- Treat installed encrypted content as protected *at rest*, not as proof of content secrecy against a patched device. Pro keys are never embedded in the APK or free pack. Integrity and purchase verification are server-side; a signed offline license is bounded by verified entitlement. User privacy and legitimate offline access matter as well as abuse prevention.
- Never let CI, crash logs, GitHub issues or public repository history leak paid question plaintext, user notes, purchase tokens, capability secrets or signing keys. Run release artifact scans and independent security review; scanning alone cannot prove absence of every leak.
- Consent, ad reward rules, purchase refunds, retention and source licenses must be checked against actual applicable policy at release. No legal compliance guarantee is made in advance.

### 22.8 Testable release gates and priorities

**P0 — free core is actually usable:** reviewed starter content; offline seed/search/practice/mock; exact scoring and snapshots; data-safe migrations; restore/recovery disclosure; signed sync with failure isolation; starter/remote ownership reconciliation; negative cases and process-death tests.

**P0 — before enabling paid functionality:** Play product policy and restore/device decisions; real server verification and operational ownership; reviewed key delivery; encrypted Pro artifacts; expiration and active-session rules; Play test-track, abuse, refund and offline-grace tests. If these are incomplete, disable paid entitlement/key delivery instead of simulating success.

**P1 — premium learning quality:** reviewed exam-specific paper definitions, source/correction trail, pinned FSRS, transparent subject metrics, validated bilingual search, deterministic recommendations if approved, and optional encrypted export if approved.

**P1 — operational reliability:** security/backup/restore drills, publish/rollback runbooks, quota/cost monitoring, alert ownership, documented open incidents, privacy review and real device matrix. Do not call an app premium or production ready solely because these items are written in a PRD.

**P2 — after evidence from real use:** daily mini-tests, deeper progress trends, optional additional packs, and more advanced personalization. Decide using measurable user needs and a reviewed data/privacy policy; do not introduce a leaderboard, cloud account, generative answers or live exam under this section without a separate approved specification.

### 22.9 Implementation handoff and evidence

Before writing production code, resolve the launch decisions in §21.4 and produce: (a) machine-readable content/paper schemas and real validator fixtures, (b) actual device/dependency compatibility matrix, (c) signed release/key-management protocol and test vectors, (d) backend endpoint and abuse model, and (e) acceptance test plan. Build in §18 phases. For every completed feature, record its code location, test command, passing result, remaining limitations and any required external setup; do not mark an integration complete simply because interfaces or mock responses exist.
