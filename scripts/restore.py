import argparse
import os
import subprocess
import tempfile
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from backup import CHUNK_SIZE, MAGIC, NONCE_SIZE, TAG_SIZE, _encryption_key, _database_environment


def decrypt_backup(source, destination):
    key = _encryption_key()
    source = Path(source)
    total_size = source.stat().st_size
    header_size = len(MAGIC) + NONCE_SIZE
    ciphertext_size = total_size - header_size - TAG_SIZE
    if ciphertext_size < 0:
        raise ValueError("El archivo no tiene el formato de backup esperado.")

    with source.open("rb") as encrypted:
        header = encrypted.read(header_size)
        if len(header) != header_size or not header.startswith(MAGIC):
            raise ValueError("El archivo no tiene el formato de backup de esta aplicación.")
        nonce = header[len(MAGIC):]
        encrypted.seek(total_size - TAG_SIZE)
        tag = encrypted.read(TAG_SIZE)
        encrypted.seek(header_size)
        decryptor = Cipher(algorithms.AES(key), modes.GCM(nonce, tag)).decryptor()
        decryptor.authenticate_additional_data(header)
        remaining = ciphertext_size
        try:
            with destination.open("wb") as plain:
                while remaining:
                    chunk = encrypted.read(min(CHUNK_SIZE, remaining))
                    if not chunk:
                        raise ValueError("El backup está truncado.")
                    remaining -= len(chunk)
                    plain.write(decryptor.update(chunk))
                plain.write(decryptor.finalize())
                plain.flush()
                os.fsync(plain.fileno())
        except InvalidTag as exc:
            destination.unlink(missing_ok=True)
            raise ValueError("La clave no corresponde al backup o el archivo fue alterado.") from exc


def main():
    parser = argparse.ArgumentParser(description="Restaura un backup PostgreSQL cifrado.")
    parser.add_argument("backup", help="Ruta del archivo casino-*.dump.enc")
    parser.add_argument("--target-database", required=True, help="Base de datos destino")
    parser.add_argument(
        "--confirm-target",
        required=True,
        help="Repetí exactamente el nombre destino para confirmar la restauración destructiva",
    )
    args = parser.parse_args()
    if args.confirm_target != args.target_database:
        parser.error("--confirm-target debe coincidir exactamente con --target-database")

    with tempfile.TemporaryDirectory(prefix="casino-restore-") as directory:
        dump_path = Path(directory) / "database.dump"
        decrypt_backup(args.backup, dump_path)
        env = _database_environment()
        env["PGDATABASE"] = args.target_database
        subprocess.run(
            [
                "pg_restore",
                "--clean",
                "--if-exists",
                "--exit-on-error",
                "--no-owner",
                "--no-privileges",
                f"--dbname={args.target_database}",
                str(dump_path),
            ],
            env=env,
            check=True,
        )
    print(f"Restauración finalizada en la base {args.target_database!r}.")


if __name__ == "__main__":
    main()

