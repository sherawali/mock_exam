#!/usr/bin/env python3
"""Validate reviewed free packs and build an offline, signed release candidate.

This tool does not publish, make tags, provision keys, encrypt Pro packs, or
implement an Android client. See content/README.md for the v1 protocol.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

import jsonschema
import zstandard as zstd
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

ROOT = Path(__file__).resolve().parent
MAX_INPUT = 8 * 1024 * 1024
MAX_ARTIFACT = 8 * 1024 * 1024
MAX_PACKS = 100
PREFIX = b"uk-exam:manifest:v1\x00"
RELEASE_RE = re.compile(r"^v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$")
KEY_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")


class Invalid(ValueError):
    pass


def no_duplicates(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise Invalid("duplicate JSON key")
        obj[key] = value
    return obj


def reject_constant(_):
    raise Invalid("non-finite JSON number")


def reject_float(_):
    raise Invalid("floating-point numbers are not allowed in v1")


def load_json(path: Path):
    try:
        with path.open("rb") as f:
            data = f.read(MAX_INPUT + 1)
        if len(data) > MAX_INPUT:
            raise Invalid("file exceeds size limit")
        return json.loads(data.decode("utf-8"), object_pairs_hook=no_duplicates,
                          parse_constant=reject_constant, parse_float=reject_float)
    except (OSError, UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise Invalid(f"could not read strict UTF-8 JSON ({type(exc).__name__})") from exc


def canonical(obj) -> bytes:
    # v1 accepts integers, booleans, null, NFC strings, arrays and objects only.
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                      allow_nan=False).encode("utf-8")


def check_strings(value):
    """Require NFC plain text, avoiding unsafe markup instead of sanitizing it."""
    if isinstance(value, str):
        if unicodedata.normalize("NFC", value) != value:
            raise Invalid("all strings must be Unicode NFC")
        if any((unicodedata.category(c) == "Cc" and c not in "\n\r\t") or unicodedata.category(c) == "Cs" for c in value):
            raise Invalid("control character in string")
        if "<" in value or ">" in value:
            raise Invalid("markup and angle brackets are not allowed in v1 plain text")
    elif isinstance(value, list):
        for item in value:
            check_strings(item)
    elif isinstance(value, dict):
        for key, item in value.items():
            check_strings(key)
            check_strings(item)


def normalized_text(value):
    return " ".join(unicodedata.normalize("NFC", value).casefold().split())


def validate_packs(directory: Path):
    schema = load_json(ROOT / "schemas" / "pack.schema.json")
    jsonschema.Draft202012Validator.check_schema(schema)
    validator = jsonschema.Draft202012Validator(schema, format_checker=jsonschema.FormatChecker())
    if not directory.is_dir():
        raise Invalid("pack directory does not exist")
    paths = sorted(directory.glob("*.json"))
    if len(paths) > MAX_PACKS:
        raise Invalid("too many packs")
    packs, all_ids, pack_ids = [], set(), set()
    for path in paths:
        try:
            pack = load_json(path)
            # Do not print the error value: source files may contain sensitive text.
            errors = sorted(validator.iter_errors(pack), key=lambda e: list(map(str, e.absolute_path)))
            if errors:
                location = "/".join(map(str, errors[0].absolute_path)) or "root"
                raise Invalid(f"schema validation failed at {location} ({errors[0].validator})")
            check_strings(pack)
            if pack["packId"] in pack_ids:
                raise Invalid("duplicate packId")
            pack_ids.add(pack["packId"])
            for q in pack["questions"]:
                if q["uuid"] in all_ids:
                    raise Invalid("question UUID is not globally unique")
                all_ids.add(q["uuid"])
                if q["commission"] != pack["commission"]:
                    raise Invalid("question commission does not match pack")
                if not q["source"].strip():
                    raise Invalid("source is blank")
                for label in (pack["title"], q["examTag"], q["stem"], q["explanation"]):
                    if any(not label[lang].strip() for lang in ("hi", "en")):
                        raise Invalid("blank bilingual field")
                for lang in ("hi", "en"):
                    if sum(not c.isspace() for c in q["stem"][lang]) < 8:
                        raise Invalid("stem must contain at least 8 non-whitespace characters in each language")
                ids = [o["id"] for o in q["options"]]
                if len(ids) != len(set(ids)) or q["correctOptionId"] not in ids:
                    raise Invalid("option IDs must be unique and include correctOptionId")
                for lang in ("hi", "en"):
                    texts = [normalized_text(o["text"][lang]) for o in q["options"]]
                    if any(not t for t in texts) or len(texts) != len(set(texts)):
                        raise Invalid("blank or duplicate option text")
            packs.append(pack)
        except (Invalid, RecursionError) as exc:
            raise Invalid(f"{path.name}: {exc}") from exc
    return packs


def sha(data):
    return hashlib.sha256(data).hexdigest()


def signing_key(path):
    try:
        key = serialization.load_pem_private_key(path.read_bytes(), password=None)
    except (OSError, TypeError, ValueError) as exc:
        raise Invalid("cannot load an unencrypted Ed25519 PEM private key") from exc
    if not isinstance(key, Ed25519PrivateKey):
        raise Invalid("signing key must be Ed25519")
    return key


def build(args):
    if not RELEASE_RE.fullmatch(args.release_id):
        raise Invalid("release ID must be an immutable vMAJOR.MINOR.PATCH")
    if not KEY_ID_RE.fullmatch(args.key_id):
        raise Invalid("invalid key ID")
    if not 1 <= args.sequence <= 2147483647 or not 1 <= args.min_app_version <= 2147483647:
        raise Invalid("sequence and min app version must be positive integers")
    try:
        # Require a fixed UTC instant, rather than silently using a local clock.
        date = datetime.strptime(args.released_at, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError as exc:
        raise Invalid("released-at must be a valid UTC YYYY-MM-DDTHH:MM:SSZ") from exc
    packs = validate_packs(args.packs_dir)
    if not packs:
        raise Invalid("no reviewed packs found; refusing to build an empty release")
    key = signing_key(args.signing_key)
    out = args.output.resolve()
    source = args.packs_dir.resolve()
    if out == ROOT or out in ROOT.parents or out == source or source in out.parents or out in source.parents:
        raise Invalid("output must not overlap the source pack directory or repository content root")
    if out.exists():
        raise Invalid("output already exists; releases must never be overwritten")
    out.parent.mkdir(parents=True, exist_ok=True)
    temp = Path(tempfile.mkdtemp(prefix=".content-release-", dir=out.parent))
    try:
        (temp / "packs").mkdir()
        (temp / "config").mkdir()
        config = load_json(ROOT / "config" / "master_config.json")
        # Config v1 deliberately has no runtime flags or notices yet.
        if config != {"schemaVersion": 1, "notices": []} or type(config.get("schemaVersion")) is not int:
            raise Invalid("unsupported master config; v1 supports empty notices only")
        config_bytes = canonical(config)
        (temp / "config" / "master_config.json").write_bytes(config_bytes)
        entries = []
        for pack in packs:
            published = dict(pack)
            published["questions"] = [dict(q, contentHash=sha(canonical(q))) for q in pack["questions"]]
            raw = canonical(published)
            if len(raw) > MAX_INPUT:
                raise Invalid("generated pack exceeds uncompressed limit")
            compressed = zstd.ZstdCompressor(level=19, write_content_size=True).compress(raw)
            if len(compressed) > MAX_ARTIFACT or zstd.get_frame_parameters(compressed).window_size > MAX_INPUT:
                raise Invalid("generated pack exceeds compressed size or window limit")
            path = f"packs/{pack['packId']}_v{pack['version']}.json.zst"
            (temp / path).write_bytes(compressed)
            entries.append({"packId": pack["packId"], "title": pack["title"],
                            "commission": pack["commission"], "accessTier": "free",
                            "version": pack["version"], "format": "full-snapshot-v1",
                            "compression": "zstd", "cipher": None, "sha256": sha(compressed),
                            "compressedBytes": len(compressed), "uncompressedBytesMax": len(raw),
                            "questionCount": len(pack["questions"]), "path": path})
        manifest = {"schemaVersion": 1, "releaseSequence": args.sequence,
                    "releaseId": args.release_id, "releasedAt": date.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "minAppVersionCodeForSync": args.min_app_version,
                    "config": {"path": "config/master_config.json", "sha256": sha(config_bytes)},
                    "packs": entries}
        payload = canonical(manifest)
        sig = key.sign(PREFIX + args.key_id.encode("ascii") + b"\x00" + payload)
        envelope = {"envelopeVersion": 1, "keyId": args.key_id,
                    "payloadBase64": base64.b64encode(payload).decode("ascii"),
                    "signatureBase64": base64.b64encode(sig).decode("ascii")}
        (temp / "manifest.envelope.json").write_bytes(canonical(envelope))
        # Rename the complete staged directory only; never change an existing release.
        os.rename(temp, out)
    finally:
        if temp.exists():
            shutil.rmtree(temp)
    print(f"Built {len(entries)} free pack(s) in {out}; not published.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    validate = sub.add_parser("validate")
    validate.add_argument("--packs-dir", type=Path, default=ROOT / "authoring" / "packs")
    validate.add_argument("--require-content", action="store_true")
    release = sub.add_parser("build")
    release.add_argument("--packs-dir", type=Path, default=ROOT / "authoring" / "packs")
    release.add_argument("--release-id", required=True)
    release.add_argument("--sequence", required=True, type=int)
    release.add_argument("--released-at", required=True)
    release.add_argument("--min-app-version", required=True, type=int)
    release.add_argument("--key-id", required=True)
    release.add_argument("--signing-key", type=Path, required=True)
    release.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "validate":
            packs = validate_packs(args.packs_dir)
            if args.require_content and not packs:
                raise Invalid("no reviewed packs found")
            print(f"Validated {len(packs)} pack(s)." + (" No production content yet." if not packs else ""))
        else:
            build(args)
    except (Invalid, OSError, RecursionError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
