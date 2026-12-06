import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from backup import MAGIC, NONCE_SIZE, backup_once
from restore import decrypt_backup
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes


class BackupRestoreTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tempdir.cleanup)
        self.directory = Path(self.tempdir.name)
        self.key = b"MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA="

    def test_backup_is_encrypted_and_can_be_restored(self):
        dump = b"sample PostgreSQL custom-format dump"

        class FakePgDump:
            stdout = io.BytesIO(dump)

            def wait(self):
                return 0

            def poll(self):
                return 0

        with patch.dict(
            os.environ,
            {
                "BACKUP_DIR": str(self.directory),
                "BACKUP_ENCRYPTION_KEY": self.key.decode("ascii"),
                "BACKUP_RETENTION_DAYS": "30",
            },
        ), patch("backup.subprocess.Popen", return_value=FakePgDump()):
            encrypted_path = backup_once()
            self.assertNotIn(dump, encrypted_path.read_bytes())
            restored_path = self.directory / "restored.dump"
            decrypt_backup(encrypted_path, restored_path)
            self.assertEqual(restored_path.read_bytes(), dump)

    def test_tampered_backup_is_rejected(self):
        backup_path = self.directory / "damaged.dump.enc"
        restored_path = self.directory / "restored.dump"
        nonce = os.urandom(NONCE_SIZE)
        header = MAGIC + nonce
        encryptor = Cipher(algorithms.AES(bytes(32)), modes.GCM(nonce)).encryptor()
        encryptor.authenticate_additional_data(header)
        ciphertext = encryptor.update(b"dump data") + encryptor.finalize()
        backup_path.write_bytes(header + ciphertext + encryptor.tag[:-1] + b"x")

        with patch.dict(os.environ, {"BACKUP_ENCRYPTION_KEY": self.key.decode("ascii")}):
            with self.assertRaisesRegex(ValueError, "clave no corresponde|alterado"):
                decrypt_backup(backup_path, restored_path)

        self.assertFalse(restored_path.exists())


if __name__ == "__main__":
    unittest.main()
