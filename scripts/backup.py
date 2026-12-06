import base64
import os
import subprocess
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes


MAGIC = b"CASINO-PG-BACKUP-V1\n"
NONCE_SIZE = 12
TAG_SIZE = 16
CHUNK_SIZE = 1024 * 1024


def _encryption_key():
    encoded = os.environ.get("BACKUP_ENCRYPTION_KEY", "")
    if not encoded or encoded.startswith("REEMPLAZAR_"):
        raise RuntimeError("BACKUP_ENCRYPTION_KEY no está configurada con una clave privada.")
    try:
        key = base64.urlsafe_b64decode(encoded.encode("ascii"))
    except (ValueError, UnicodeEncodeError) as exc:
        raise RuntimeError("BACKUP_ENCRYPTION_KEY no tiene formato Fernet válido.") from exc
    if len(key) != 32:
        raise RuntimeError("BACKUP_ENCRYPTION_KEY debe codificar exactamente 32 bytes.")
    return key


def _database_environment():
    env = os.environ.copy()
    env["PGHOST"] = env.get("DB_HOST", "db")
    env["PGPORT"] = env.get("DB_PORT", "5432")
    env["PGDATABASE"] = env.get("POSTGRES_DB", "casino")
    env["PGUSER"] = env.get("POSTGRES_USER", "casino_app")
    env["PGPASSWORD"] = env.get("POSTGRES_PASSWORD", "")
    return env


def backup_once():
    key = _encryption_key()
    retention_days = int(os.environ.get("BACKUP_RETENTION_DAYS", "30"))
    if retention_days < 1:
        raise ValueError("BACKUP_RETENTION_DAYS debe ser al menos 1.")
    backup_dir = Path(os.environ.get("BACKUP_DIR", "/backups"))
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    destination = backup_dir / f"casino-{stamp}.dump.enc"
    temporary = backup_dir / f".{destination.name}.tmp"
    nonce = os.urandom(NONCE_SIZE)
    header = MAGIC + nonce
    encryptor = Cipher(algorithms.AES(key), modes.GCM(nonce)).encryptor()
    encryptor.authenticate_additional_data(header)

    stderr_file = tempfile.TemporaryFile()
    try:
        process = subprocess.Popen(
            ["pg_dump", "--format=custom", "--no-owner", "--no-acl"],
            stdout=subprocess.PIPE,
            stderr=stderr_file,
            env=_database_environment(),
        )
    except Exception:
        stderr_file.close()
        temporary.unlink(missing_ok=True)
        raise
    try:
        with temporary.open("xb") as encrypted:
            encrypted.write(header)
            assert process.stdout is not None
            while True:
                chunk = process.stdout.read(CHUNK_SIZE)
                if not chunk:
                    break
                encrypted.write(encryptor.update(chunk))
            process.stdout.close()
            return_code = process.wait()
            stderr_file.seek(0)
            error = stderr_file.read().decode("utf-8", errors="replace").strip()
            if return_code:
                raise RuntimeError(f"pg_dump terminó con código {return_code}: {error}")
            encrypted.write(encryptor.finalize())
            encrypted.write(encryptor.tag)
            encrypted.flush()
            os.fsync(encrypted.fileno())
        os.replace(temporary, destination)
    except Exception:
        if process.poll() is None:
            process.kill()
            process.wait()
        if process.stdout is not None and not process.stdout.closed:
            process.stdout.close()
        temporary.unlink(missing_ok=True)
        raise
    finally:
        stderr_file.close()

    _remove_expired_backups(backup_dir, retention_days)
    return destination


def _remove_expired_backups(backup_dir, retention_days):
    cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)
    for candidate in backup_dir.glob("casino-*.dump.enc"):
        modified = datetime.fromtimestamp(candidate.stat().st_mtime, timezone.utc)
        if modified < cutoff:
            candidate.unlink()

