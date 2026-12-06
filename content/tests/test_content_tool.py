import argparse
import base64
import contextlib
import copy
import hashlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

import jsonschema
import zstandard
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import content_tool as tool


class ContentToolTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.packs = self.root / 'packs'
        self.packs.mkdir()
        self.fixture = tool.load_json(ROOT / 'tests/fixtures/example-pack.json')

    def put(self, pack, filename='one.json'):
        (self.packs / filename).write_text(json.dumps(pack, ensure_ascii=False), encoding='utf8')

    def test_empty_allowed_for_ci_but_no_release(self):
        self.assertEqual(tool.validate_packs(self.packs), [])
        args = self.args()
        with self.assertRaisesRegex(tool.Invalid, 'no reviewed packs'):
            tool.build(args)
        self.assertFalse(args.output.exists())

    def test_valid_fixture(self):
        self.put(self.fixture)
        self.assertEqual(len(tool.validate_packs(self.packs)), 1)

    def test_duplicate_keys_and_bad_utf8_rejected(self):
        (self.packs / 'one.json').write_bytes(b'{"x":1,"x":2}')
        with self.assertRaisesRegex(tool.Invalid, 'duplicate JSON key'):
            tool.validate_packs(self.packs)
        (self.packs / 'one.json').write_bytes(b'\xff')
        with self.assertRaises(tool.Invalid):
            tool.validate_packs(self.packs)

    def test_float_and_nonfinite_json_numbers_rejected(self):
        for value in ('1.0', '1e0', 'NaN', 'Infinity'):
            with self.subTest(value=value):
                (self.packs / 'one.json').write_text('{"schemaVersion":' + value + '}')
                with self.assertRaises(tool.Invalid):
                    tool.validate_packs(self.packs)

    def test_invalid_questions_rejected(self):
        for mutate in (
            lambda q: q.update(correctOptionId='z'),
            lambda q: q['options'][1].update(id='a'),
            lambda q: q['options'][1]['text'].update(en=' FIRST   OPTION '),
            lambda q: q['stem'].update(hi='छोटा'),
            lambda q: q['explanation'].update(en='<script>bad</script>'),
            lambda q: q['explanation'].update(en='\ud800'),
            lambda q: q.update(sourceVerifiedAt='2026-02-30'),
            lambda q: q.update(accessTier='pro'),
            lambda q: q.update(commission='ukpsc'),
            lambda q: q.update(mediaHash='a' * 64),
        ):
            with self.subTest(mutate=mutate):
                p = copy.deepcopy(self.fixture)
                mutate(p['questions'][0])
                # ASCII escapes allow writing invalid surrogate test safely.
                (self.packs / 'one.json').write_text(json.dumps(p), encoding='utf8')
                with self.assertRaises(tool.Invalid):
                    tool.validate_packs(self.packs)

    def test_duplicate_uuid_across_packs(self):
        self.put(self.fixture)
        second = copy.deepcopy(self.fixture)
        second['packId'] = 'second'
        self.put(second, 'two.json')
        with self.assertRaisesRegex(tool.Invalid, 'globally unique'):
            tool.validate_packs(self.packs)

    def test_duplicate_pack_ids(self):
        self.put(self.fixture)
        second = copy.deepcopy(self.fixture)
        second['questions'][0]['uuid'] = 'other'
        self.put(second, 'two.json')
        with self.assertRaisesRegex(tool.Invalid, 'duplicate packId'):
            tool.validate_packs(self.packs)

    def args(self):
        key = Ed25519PrivateKey.generate()
        self.key = key
        key_path = self.root / 'key.pem'
        key_path.write_bytes(key.private_bytes(serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
        return argparse.Namespace(packs_dir=self.packs, release_id='v1.0.0', sequence=1,
            released_at='2026-12-06T10:00:00Z', min_app_version=1,
            key_id='test-key', signing_key=key_path, output=self.root / 'release')

    def test_release_signature_hash_and_output_schema(self):
        self.put(self.fixture)
        args = self.args()
        with contextlib.redirect_stdout(io.StringIO()):
            tool.build(args)
        env = tool.load_json(args.output / 'manifest.envelope.json')
        payload = base64.b64decode(env['payloadBase64'], validate=True)
        signature = base64.b64decode(env['signatureBase64'], validate=True)
        self.key.public_key().verify(signature, tool.PREFIX + b'test-key\x00' + payload)
        with self.assertRaises(InvalidSignature):
            self.key.public_key().verify(signature, tool.PREFIX + b'test-key\x00' + payload + b' ')
        manifest = json.loads(payload)
        item = manifest['packs'][0]
        artifact = (args.output / item['path']).read_bytes()
        self.assertEqual(hashlib.sha256(artifact).hexdigest(), item['sha256'])
        self.assertEqual(len(artifact), item['compressedBytes'])
        unpacked = zstandard.ZstdDecompressor().decompress(artifact, max_output_size=tool.MAX_INPUT)
        self.assertEqual(len(unpacked), item['uncompressedBytesMax'])
        pack = json.loads(unpacked)
        schema = tool.load_json(ROOT / 'schemas/published-pack.schema.json')
        jsonschema.Draft202012Validator(schema, format_checker=jsonschema.FormatChecker()).validate(pack)
        q = pack['questions'][0]
        expected = q.pop('contentHash')
        self.assertEqual(expected, hashlib.sha256(tool.canonical(q)).hexdigest())
        config = (args.output / manifest['config']['path']).read_bytes()
        self.assertEqual(hashlib.sha256(config).hexdigest(), manifest['config']['sha256'])
        with self.assertRaisesRegex(tool.Invalid, 'already exists'):
            tool.build(args)

    def test_static_cross_language_vector(self):
        vector = tool.load_json(ROOT / 'tests/fixtures/protocol-vector-v1.json')
        payload = base64.b64decode(vector['payloadBase64'], validate=True)
        signature = base64.b64decode(vector['signatureBase64'], validate=True)
        public = Ed25519PublicKey.from_public_bytes(bytes.fromhex(vector['publicKeyHex']))
        public.verify(signature, tool.PREFIX + vector['keyId'].encode('ascii') + b'\x00' + payload)
        with self.assertRaises(InvalidSignature):
            public.verify(signature, tool.PREFIX + b'other-key\x00' + payload)
        self.assertEqual(tool.sha(tool.canonical(self.fixture['questions'][0])), vector['exampleQuestionSha256'])

    def test_reproducible_candidate_with_same_inputs_and_key(self):
        self.put(self.fixture)
        args = self.args()
        with contextlib.redirect_stdout(io.StringIO()):
            tool.build(args)
            first = args.output
            args.output = self.root / 'release2'
            tool.build(args)
        for path in first.rglob('*'):
            if path.is_file():
                self.assertEqual(path.read_bytes(), (args.output / path.relative_to(first)).read_bytes())

    def test_output_cannot_be_written_into_pack_source(self):
        self.put(self.fixture)
        args = self.args()
        args.output = self.packs / 'nested'
        with self.assertRaisesRegex(tool.Invalid, 'overlap'):
            tool.build(args)

    def test_invalid_release_id_or_key(self):
        self.put(self.fixture)
        args = self.args()
        args.release_id = '../escape'
        with self.assertRaisesRegex(tool.Invalid, 'release ID'):
            tool.build(args)
        args.release_id = 'v1.0.0'
        args.signing_key.write_text('not a key')
        with self.assertRaisesRegex(tool.Invalid, 'signing key|private key'):
            tool.build(args)
        self.assertFalse(args.output.exists())


if __name__ == '__main__':
    unittest.main()
