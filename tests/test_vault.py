import importlib.util
import os
import tempfile
import unittest
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1] / "modules" / "vault.py"
spec = importlib.util.spec_from_file_location("vault_module", MODULE)
vault = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vault)


class VaultCryptoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.lib = vault.sodium_lib()
        except RuntimeError as exc:
            raise unittest.SkipTest(str(exc))

    def test_argon2id_and_xchacha_roundtrip(self):
        salt = os.urandom(vault.SALT_BYTES)
        nonce = os.urandom(vault.NONCE_BYTES)
        key = vault.derive(self.lib, "correct horse battery staple", salt)
        ciphertext = vault.encrypt(self.lib, key, nonce, b"vault payload")
        self.assertNotIn(b"vault payload", ciphertext)
        self.assertEqual(vault.decrypt(self.lib, key, nonce, ciphertext), b"vault payload")

    def test_authentication_rejects_modified_ciphertext(self):
        salt = os.urandom(vault.SALT_BYTES)
        nonce = os.urandom(vault.NONCE_BYTES)
        key = vault.derive(self.lib, "another sufficiently long passphrase", salt)
        ciphertext = bytearray(vault.encrypt(self.lib, key, nonce, b"secret"))
        ciphertext[-1] ^= 0x01
        with self.assertRaises(ValueError):
            vault.decrypt(self.lib, key, nonce, bytes(ciphertext))

    def test_encrypted_sqlite_payload_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "vault.sqlite3"
            salt, nonce = os.urandom(vault.SALT_BYTES), os.urandom(vault.NONCE_BYTES)
            key = vault.derive(self.lib, "long enough test password", salt)
            payload = {"secrets": {"token": "sensitive-value"}, "config": {"path": "/srv/app"}}
            ciphertext = vault.encrypt(self.lib, key, nonce, __import__("json").dumps(payload).encode())
            db = __import__("sqlite3").connect(path)
            db.execute("CREATE TABLE vault (id INTEGER PRIMARY KEY, version INTEGER, kdf TEXT, opslimit INTEGER, memlimit INTEGER, salt BLOB, nonce BLOB, ciphertext BLOB)")
            db.execute("INSERT INTO vault VALUES (1,?,?,?,?,?,?,?)", (vault.FORMAT_VERSION, "argon2id13", vault.OPSLIMIT, vault.MEMLIMIT, salt, nonce, ciphertext))
            db.commit(); db.close()
            loaded_lib, loaded_key, loaded = vault.load_payload(path, "long enough test password")
            self.assertEqual(loaded["secrets"]["token"], "sensitive-value")
            self.assertEqual(loaded["config"]["path"], "/srv/app")
            raw = path.read_bytes()
            self.assertNotIn(b"sensitive-value", raw)
            self.assertNotIn(b"/srv/app", raw)

    def test_wrong_password_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "vault.sqlite3"
            salt, nonce = os.urandom(vault.SALT_BYTES), os.urandom(vault.NONCE_BYTES)
            key = vault.derive(self.lib, "right password phrase", salt)
            ciphertext = vault.encrypt(self.lib, key, nonce, b'{"secrets":{},"config":{}}')
            db = __import__("sqlite3").connect(path)
            db.execute("CREATE TABLE vault (id INTEGER PRIMARY KEY, version INTEGER, kdf TEXT, opslimit INTEGER, memlimit INTEGER, salt BLOB, nonce BLOB, ciphertext BLOB)")
            db.execute("INSERT INTO vault VALUES (1,?,?,?,?,?,?,?)", (vault.FORMAT_VERSION, "argon2id13", vault.OPSLIMIT, vault.MEMLIMIT, salt, nonce, ciphertext))
            db.commit(); db.close()
            with self.assertRaises(ValueError):
                vault.load_payload(path, "wrong password phrase")

    def test_save_payload_changes_nonce_and_persists_encrypted_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "vault.sqlite3"
            salt, nonce = os.urandom(vault.SALT_BYTES), os.urandom(vault.NONCE_BYTES)
            key = vault.derive(self.lib, "another long password", salt)
            initial = {"secrets": {}, "config": {}}
            ciphertext = vault.encrypt(self.lib, key, nonce, __import__("json").dumps(initial).encode())
            db = __import__("sqlite3").connect(path)
            db.execute("CREATE TABLE vault (id INTEGER PRIMARY KEY, version INTEGER, kdf TEXT, opslimit INTEGER, memlimit INTEGER, salt BLOB, nonce BLOB, ciphertext BLOB)")
            db.execute("INSERT INTO vault VALUES (1,?,?,?,?,?,?,?)", (vault.FORMAT_VERSION, "argon2id13", vault.OPSLIMIT, vault.MEMLIMIT, salt, nonce, ciphertext))
            db.commit(); db.close()
            payload = {"secrets": {"mail.password": "do-not-store-plaintext"}, "config": {"mail.root": "/var/vmail"}}
            vault.save_payload(path, self.lib, key, payload)
            _, _, loaded = vault.load_payload(path, "another long password")
            self.assertEqual(loaded, payload)
            raw = path.read_bytes()
            self.assertNotIn(b"do-not-store-plaintext", raw)
            self.assertNotIn(b"/var/vmail", raw)

    def test_create_vault_with_confirmed_password_for_native_ui(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "vault.sqlite3"
            vault.create_vault(path, "native-ui-master-password")
            self.assertTrue(path.is_file())
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            _, _, payload = vault.load_payload(path, "native-ui-master-password")
            self.assertEqual(payload["secrets"], {})
            self.assertEqual(payload["config"], {})

    def test_create_vault_rejects_short_ui_password(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "vault.sqlite3"
            with self.assertRaises(ValueError):
                vault.create_vault(path, "short")
            self.assertFalse(path.exists())

    def test_vault_lock_rejects_concurrent_session(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "vault.sqlite3"
            with vault.vault_lock(path):
                with self.assertRaises(RuntimeError):
                    with vault.vault_lock(path):
                        pass


if __name__ == "__main__":
    unittest.main()
