"""Crypto tests.

The cipher is pinned to published vectors rather than to a round-trip, because a
cipher that encrypts and decrypts with itself can still be wrong in a way no
round-trip test would notice. The end-to-end test then checks the property the
feature actually promises: geometry is byte-identical locked or unlocked, and
everything that describes the repository is unreadable without the passphrase.
"""

from __future__ import annotations

import base64
import glob
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import tempfile
import unittest

from support import ROOT, TempRepoCase, make_repo, read_bytes, read_json, read_text

from vendor.aes_gcm import AES256, gcm_decrypt, gcm_encrypt
from analyzer import crypto as zion_crypto


class CipherVectorTests(unittest.TestCase):
    def test_fips_197_aes_256_block(self):
        key = bytes.fromhex("000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f")
        plain = bytes.fromhex("00112233445566778899aabbccddeeff")
        self.assertEqual(
            AES256(key).encrypt_block(plain).hex(),
            "8ea2b7ca516745bfeafc49904b496089",
        )

    def test_nist_gcm_case_13_empty(self):
        ciphertext, tag = gcm_encrypt(bytes(32), bytes(12), b"")
        self.assertEqual(ciphertext, b"")
        self.assertEqual(tag.hex(), "530f8afbc74536b9a963b4f1c4cb738b")

    def test_nist_gcm_case_14_one_zero_block(self):
        ciphertext, tag = gcm_encrypt(bytes(32), bytes(12), bytes(16))
        self.assertEqual(ciphertext.hex(), "cea7403d4d606b6e074ec5d3baf39d18")
        self.assertEqual(tag.hex(), "d0d1c8a799996bf0265b98b5d48ab919")

    def test_nist_gcm_case_16_64_bytes(self):
        key = bytes.fromhex("feffe9928665731c6d6a8f9467308308feffe9928665731c6d6a8f9467308308")
        iv = bytes.fromhex("cafebabefacedbaddecaf888")
        plain = bytes.fromhex(
            "d9313225f88406e5a55909c5aff5269a86a7a9531534f7da2e4c303d8a318a72"
            "1c3c0c95956809532fcf0e2449a6b525b16aedf5aa0de657ba637b391aafd255"
        )
        ciphertext, tag = gcm_encrypt(key, iv, plain)
        self.assertEqual(
            ciphertext.hex(),
            "522dc1f099567d07f47f37a32a84427d643a8cdcbfe5c0c97598a2bd2555d1aa"
            "8cb08e48590dbb3da7b08b1056828838c5f61e6393ba7a0abcc9f662898015ad",
        )
        self.assertEqual(tag.hex(), "b094dac5d93471bdec1a502270e3cc6c")
        self.assertEqual(gcm_decrypt(key, iv, ciphertext, tag), plain)

    def test_tampered_ciphertext_is_rejected(self):
        key = bytes(32)
        iv = bytes(12)
        ciphertext, tag = gcm_encrypt(key, iv, b"authentic payload")
        broken = bytearray(ciphertext)
        broken[0] ^= 0x01
        with self.assertRaises(ValueError):
            gcm_decrypt(key, iv, bytes(broken), tag)

    def test_tampered_tag_is_rejected(self):
        key = bytes(32)
        iv = bytes(12)
        ciphertext, tag = gcm_encrypt(key, iv, b"authentic payload")
        with self.assertRaises(ValueError):
            gcm_decrypt(key, iv, ciphertext, bytes(len(tag)))

    def test_aad_is_authenticated(self):
        key = bytes(32)
        iv = bytes(12)
        ciphertext, tag = gcm_encrypt(key, iv, b"payload", b"record-a")
        self.assertEqual(gcm_decrypt(key, iv, ciphertext, tag, b"record-a"), b"payload")
        with self.assertRaises(ValueError):
            gcm_decrypt(key, iv, ciphertext, tag, b"record-b")


class KeyDerivationTests(unittest.TestCase):
    def test_pbkdf2_matches_hashlib_reference(self):
        salt = bytes(range(16))
        key = zion_crypto.derive_key("passphrase", salt, 1000)
        self.assertEqual(key, hashlib.pbkdf2_hmac("sha256", b"passphrase", salt, 1000, 32))

    def test_default_iterations_are_the_declared_310k(self):
        self.assertEqual(zion_crypto.ITERATIONS, 310_000)

    def test_frame_layout_is_what_webcrypto_expects(self):
        meta, encryptor = zion_crypto.prepare("passphrase", workers=1)
        frame = encryptor.encrypt(b"hello", "f/1.json")
        self.assertEqual(frame[:8], b"ZIONENC1")
        self.assertEqual(len(frame[8:20]), 12)  # iv
        self.assertGreaterEqual(len(frame[20:]), 16)  # ciphertext + tag
        self.assertEqual(meta["cipher"], "AES-256-GCM")
        self.assertEqual(meta["kdf"], "PBKDF2-HMAC-SHA256")
        self.assertEqual(len(base64.b64decode(meta["salt"])), 16)


class EncryptedBuildTests(TempRepoCase):
    """The property the feature promises: same geometry, unreadable labels."""

    def _build(self, encrypt: bool, out_name: str):
        repo = make_repo(self.scratch())
        return self.build_city(
            repo,
            out_dir=os.path.join(self._tmp, out_name),
            encrypt=encrypt,
            passphrase="correct horse battery staple" if encrypt else None,
        )

    def test_geometry_is_byte_identical_and_payloads_are_not(self):
        _, _, plain = self._build(False, "plain")
        _, _, locked = self._build(True, "locked")

        for rel in ("city.json",):
            # The manifest legitimately differs: it carries the salt and the
            # encrypted flag.
            self.assertNotEqual(read_bytes(plain.out_dir + "/" + rel), read_bytes(locked.out_dir + "/" + rel))

        # Every district chunk is pure geometry, so it must be identical.
        for name in sorted(os.listdir(os.path.join(plain.out_dir, "d"))):
            self.assertEqual(
                read_bytes(os.path.join(plain.out_dir, "d", name)),
                read_bytes(os.path.join(locked.out_dir, "d", name)),
                f"district chunk {name} changed when encrypted",
            )

        # Everything with a label or a source body must be encrypted.
        for rel in ("strings.bin", "f/0.json", "f/0.src"):
            locked_bytes = read_bytes(os.path.join(locked.out_dir, rel))
            self.assertNotEqual(locked_bytes, read_bytes(os.path.join(plain.out_dir, rel)))
            self.assertEqual(locked_bytes[:8], b"ZIONENC1", rel)

    def test_locked_manifest_leaks_no_labels(self):
        _, _, locked = self._build(True, "locked")
        manifest = read_bytes(os.path.join(locked.out_dir, "city.json"))
        for probe in (b"macroharness", b"test_pipeline", b"Denim", b"pipeline.py"):
            self.assertNotIn(probe, manifest)

        chunks = b"".join(
            read_bytes(os.path.join(locked.out_dir, "d", name))
            for name in sorted(os.listdir(os.path.join(locked.out_dir, "d")))
        )
        for probe in (b"macroharness", b"pipeline.py", b"README"):
            self.assertNotIn(probe, chunks)

    def test_legend_stays_readable_because_it_is_schema_not_data(self):
        _, _, locked = self._build(True, "locked")
        manifest = read_json(os.path.join(locked.out_dir, "city.json"))
        labels = [entry["label"] for entry in manifest["legend"]]
        self.assertTrue(all(isinstance(label, str) and label for label in labels))
        self.assertIn("Logical source lines -> building height", labels)

    def test_python_can_decrypt_what_it_wrote(self):
        """The format must be self-describing enough to read without the viewer."""
        _, _, locked = self._build(True, "locked")
        manifest = read_json(os.path.join(locked.out_dir, "city.json"))
        meta = manifest["crypto"]
        key = zion_crypto.derive_key(
            "correct horse battery staple",
            base64.b64decode(meta["salt"]),
            meta["iterations"],
        )

        frame = read_bytes(os.path.join(locked.out_dir, "strings.bin"))
        self.assertEqual(frame[:8], b"ZIONENC1")
        iv = frame[8:20]
        body = frame[20:]
        plain = gcm_decrypt(key, iv, body[:-16], body[-16:], b"strings.bin")

        self.assertEqual(plain[:8], b"ZIONSTR1")
        count = struct.unpack("<I", plain[8:12])[0]
        self.assertGreater(count, 0)

        # The wrong passphrase must fail loudly rather than yield nonsense.
        wrong = zion_crypto.derive_key(
            "not the passphrase", base64.b64decode(meta["salt"]), meta["iterations"]
        )
        with self.assertRaises(ValueError):
            gcm_decrypt(wrong, iv, body[:-16], body[-16:], b"strings.bin")

    def test_records_are_bound_to_their_own_id(self):
        """A record cannot be moved to another building: the id is the AAD."""
        _, _, locked = self._build(True, "locked")
        manifest = read_json(os.path.join(locked.out_dir, "city.json"))
        meta = manifest["crypto"]
        key = zion_crypto.derive_key(
            "correct horse battery staple",
            base64.b64decode(meta["salt"]),
            meta["iterations"],
        )
        frame = read_bytes(os.path.join(locked.out_dir, "f/0.json"))
        iv, body = frame[8:20], frame[20:]
        with self.assertRaises(ValueError):
            gcm_decrypt(key, iv, body[:-16], body[-16:], b"f/999.json")

    def test_encryption_requires_a_passphrase(self):
        repo = make_repo(self.scratch())
        with self.assertRaises(ValueError):
            self.build_city(
                repo, out_dir=os.path.join(self._tmp, "nopass"), encrypt=True, passphrase=None
            )


def _node_binary() -> str | None:
    """The `node` binary, when this machine has one (mirrors the loader pin)."""
    found = shutil.which("node")
    if found is None:
        for pattern in (
            "~/.nvm/versions/node/*/bin/node",
            "/opt/homebrew/bin/node",
            "/usr/local/bin/node",
        ):
            matches = sorted(glob.glob(os.path.expanduser(pattern)))
            if matches:
                found = matches[-1]
                break
    return found


class VaultParamGuardTests(unittest.TestCase):
    """#135: file-supplied KDF parameters are bounded before `deriveKey`.

    `city.json` is plaintext even under `--encrypt`, so `manifest.crypto`
    is attacker-controlled the moment a locked city changes hands.
    `vault.js::unlock()` used to feed `iterations`/`keyBits`/salt straight
    into WebCrypto PBKDF2: a tampered `iterations=2147483647` cost the
    reader an ~18-minute tab hang (measured ~1.9M iter/s on the dev host)
    before any error could be announced. The fix mirrors
    `loader.js::decodeStrings`: refuse by name, before allocating.

    Pinned twice, like the loader guard: source-level (bounds present,
    derived from the emitter's published constants, validation textually
    before `importKey`/`deriveKey`) and by *running* the real module in
    node with `crypto.subtle` stubbed to record calls -- which is what
    proves no `deriveKey` runs on refusal and exactly one runs, at
    310000, on the emitter-valid path. Tabs hang on real PBKDF2, so the
    stub returns a fake key immediately; the real 310k round-trip is
    already covered by `EncryptedBuildTests` + the `vault-*` self-test.
    """

    def setUp(self) -> None:
        self.vault_js = read_text(os.path.join(ROOT, "viewer", "js", "vault.js"))

    def _const(self, name: str) -> int | None:
        match = re.search(r"^const %s = ([\d_]+);" % name, self.vault_js, re.MULTILINE)
        return int(match.group(1).replace("_", "")) if match else None

    def test_bounds_are_declared_and_derived_from_the_emitter(self):
        ceiling = self._const("MAX_ITERATIONS")
        self.assertIsNotNone(ceiling, "vault.js declares no `const MAX_ITERATIONS = <integer>;`")
        # ~an order of magnitude of headroom over 310k, and no more: a
        # ceiling at 2^31 is not a bound, and one at 310k exactly would
        # refuse the next legitimate OWASP raise.
        self.assertGreaterEqual(ceiling, 5 * zion_crypto.ITERATIONS)
        self.assertLessEqual(ceiling, 10 * zion_crypto.ITERATIONS + 10 * zion_crypto.ITERATIONS // 2)
        self.assertEqual(
            self._const("EXPECTED_KEY_BITS"), zion_crypto.KEY_BYTES * 8,
            "the keyBits expectation must be the emitter's AES-256 key length",
        )
        self.assertEqual(
            self._const("MIN_SALT_BYTES"), zion_crypto.SALT_BYTES // 2,
            "the salt floor must be half the emitter's 16 bytes",
        )
        self.assertEqual(
            self._const("MAX_SALT_BYTES"), 4 * zion_crypto.SALT_BYTES,
            "the salt ceiling must be 4x the emitter's 16 bytes",
        )

    def test_validation_precedes_any_webcrypto_work(self):
        unlock = self.vault_js.index("async unlock(")
        validate = self.vault_js.index("validateVaultParams(this.crypto)", unlock)
        self.assertLess(
            validate, self.vault_js.index("crypto.subtle.importKey", unlock),
            "importKey runs before validation: a refusal must precede any WebCrypto work",
        )
        self.assertLess(
            validate, self.vault_js.index("crypto.subtle.deriveKey", unlock),
            "deriveKey runs before validation: the hang is still reachable",
        )
        self.assertIn(
            "decodedSalt()", self.vault_js[unlock:],
            "unlock must validate the salt through decodedSalt()",
        )
        # The falsy-default path is gone: no `keyBits || 256` anywhere.
        self.assertNotIn(
            "|| 256", self.vault_js,
            "a falsy keyBits must be refused by name, not silently defaulted",
        )
        # Refusals are named Errors in loader.js's shape, not bare TypeErrors.
        self.assertIn("manifest.crypto.iterations is", self.vault_js)
        self.assertIn("The manifest is truncated or corrupt.", self.vault_js)
        self.assertRegex(
            self.vault_js, r"manifest\.crypto\.keyBits is[\s\S]{0,120}supports only",
            "the keyBits refusal must state what unlock supports",
        )

    _PROBE = r"""
globalThis.document = {
  getElementById: () => null,
  createElement: () => ({ className: '', textContent: '', append() {}, appendChild() {} }),
  createTextNode: (t) => ({ textContent: t }),
  querySelectorAll: () => [],
};
const realSubtle = crypto.subtle;
const calls = { importKey: 0, deriveKey: [] };
Object.defineProperty(crypto, 'subtle', { configurable: true, value: {
  importKey: async () => { calls.importKey++; return { __material: true }; },
  deriveKey: async (params, _m, derived) => {
    calls.deriveKey.push({ iterations: params.iterations, length: derived.length,
      saltLen: params.salt.byteLength });
    return { __fakeKey: true };
  },
  sign: realSubtle.sign.bind(realSubtle),
  decrypt: realSubtle.decrypt.bind(realSubtle),
}});
const { Vault } = await import('./vault.js');
const VALID_SALT = btoa(String.fromCharCode(...new Uint8Array(16).map((_, i) => i)));
const cases = [
  ['valid', {}, true],
  ['iterations-2^31-1', { iterations: 2147483647 }, false],
  ['iterations-0', { iterations: 0 }, false],
  ['iterations-neg', { iterations: -5 }, false],
  ['iterations-float', { iterations: 310000.5 }, false],
  ['iterations-string', { iterations: '310000' }, false],
  ['iterations-2M+1', { iterations: 2000001 }, false],
  ['keyBits-512', { keyBits: 512 }, false],
  ['keyBits-0', { keyBits: 0 }, false],
  ['keyBits-null', { keyBits: null }, false],
  ['keyBits-missing', { keyBits: undefined }, true],
  ['salt-empty', { salt: '' }, false],
  ['salt-huge', { salt: btoa('A'.repeat(65536)) }, false],
  ['salt-missing', { salt: undefined }, false],
  ['salt-256B', { salt: btoa('x'.repeat(256)) }, false],
];
const results = {};
for (const [name, overrides, ] of cases) {
  calls.importKey = 0; calls.deriveKey = [];
  const cryptoMeta = { cipher: 'AES-256-GCM', kdf: 'PBKDF2-HMAC-SHA256',
    iterations: 310000, keyBits: 256, salt: VALID_SALT, saltBytes: 16,
    ivBytes: 12, tagBytes: 16, scope: [], backend: 'probe', aad: 'record-id', ...overrides };
  const started = Date.now();
  let vault = null, threw = null, constructThrew = null;
  try { vault = new Vault({ crypto: cryptoMeta }); }
  catch (e) { constructThrew = e.message; }
  if (vault) {
    try { await vault.unlock('probe-pass'); } catch (e) { threw = e.message; }
  }
  results[name] = { threw, constructThrew, locked: vault ? vault.locked : null,
    importKey: calls.importKey, deriveKey: calls.deriveKey, ms: Date.now() - started };
}
console.log(JSON.stringify(results));
"""

    def test_the_real_module_refuses_tampered_params_without_deriving(self):
        node = _node_binary()
        if node is None:
            self.skipTest("node is not available on this machine")
        work = tempfile.mkdtemp(prefix="zion-vault-probe-")
        self.addCleanup(shutil.rmtree, work, ignore_errors=True)
        shutil.copyfile(
            os.path.join(ROOT, "viewer", "js", "vault.js"), os.path.join(work, "vault.js")
        )
        with open(os.path.join(work, "package.json"), "w", encoding="utf-8") as fh:
            fh.write('{"type":"module"}')
        with open(os.path.join(work, "probe.mjs"), "w", encoding="utf-8") as fh:
            fh.write(self._PROBE)
        try:
            proc = subprocess.run(
                [node, os.path.join(work, "probe.mjs")],
                capture_output=True, text=True, timeout=60,
            )
        except subprocess.TimeoutExpired:
            self.fail("the vault probe did not return within 60s: a refusal hung")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        results = json.loads(proc.stdout)
        # Emitter-valid: exactly one deriveKey, at the emitter's own numbers.
        valid = results["valid"]
        self.assertIsNone(valid["threw"], valid)
        self.assertIsNone(valid["constructThrew"], valid)
        self.assertEqual(valid["importKey"], 1, valid)
        self.assertEqual(
            valid["deriveKey"],
            [{"iterations": zion_crypto.ITERATIONS, "length": 256, "saltLen": 16}],
            valid,
        )
        self.assertFalse(valid["locked"], valid)
        # A *missing* keyBits is the tolerated absence older manifests carry.
        missing = results["keyBits-missing"]
        self.assertIsNone(missing["threw"], missing)
        self.assertEqual(missing["importKey"], 1, missing)
        self.assertEqual(len(missing["deriveKey"]), 1, missing)
        # Everything tampered: named refusal, city still locked, no work done.
        for name, outcome in results.items():
            if name in ("valid", "keyBits-missing"):
                continue
            self.assertIsNone(
                outcome["constructThrew"],
                "%s threw in the constructor instead of refusing in unlock(): %s"
                % (name, outcome["constructThrew"]),
            )
            self.assertIsNotNone(outcome["threw"], "%s was accepted" % name)
            self.assertTrue(outcome["locked"], "%s left the city unlocked" % name)
            self.assertEqual(outcome["importKey"], 0, "%s called importKey" % name)
            self.assertEqual(outcome["deriveKey"], [], "%s called deriveKey" % name)
            self.assertLess(outcome["ms"], 1000, "%s took %dms: it derived instead of refusing" % (name, outcome["ms"]))
        for needle in ("iterations", "keyBits", "salt"):
            self.assertTrue(
                any(needle in (o["threw"] or "") for o in results.values()),
                "no refusal names %s" % needle,
            )
        self.assertIn("truncated or corrupt", results["iterations-2^31-1"]["threw"])


if __name__ == "__main__":
    unittest.main()
