import argparse
import os
from pathlib import Path

from sqlcipher3 import dbapi2 as sqlite3


ROOT = Path(__file__).resolve().parent
DEFAULT_SOURCE = ROOT / "casino_demo.sqlite3"
DEFAULT_TARGET = ROOT / "casino_demo_encrypted.sqlite3"


def encryption_key():
    key = os.environ.get("DB_ENCRYPTION_KEY", "")
    if len(key) != 64 or any(char not in "0123456789abcdefABCDEF" for char in key):
        raise RuntimeError(
            "Definí DB_ENCRYPTION_KEY como una clave hexadecimal de 64 caracteres."
        )
    return key


def quote_sql(value):
    return "'" + str(value).replace("'", "''") + "'"


def migrate(source, target, key):
    source = source.resolve()
    target = target.resolve()
    temporary = target.with_name(target.name + ".migration-tmp")

    if not source.is_file():
        raise FileNotFoundError("No existe la base de origen: {}".format(source))
    if source == target or target.exists() or temporary.exists():
        raise FileExistsError(
            "El destino o el temporal ya existe; no se sobrescribió ningún archivo."
        )

    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(source)
    try:
        check = conn.execute("PRAGMA quick_check").fetchone()
        if not check or check[0] != "ok":
            raise RuntimeError("La base de origen no pasó la verificación de integridad.")
        tables = {
            row[0] for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        if "users" not in tables:
            raise RuntimeError("La base de origen no contiene la tabla de usuarios.")

        conn.execute(
            'ATTACH DATABASE {} AS encrypted KEY "x\'{}\'"'.format(
                quote_sql(temporary), key
            )
        )
        conn.execute("SELECT sqlcipher_export('encrypted')").fetchone()
        conn.execute("DETACH DATABASE encrypted")
        conn.close()
        conn = None

        encrypted = sqlite3.connect(temporary)
        encrypted.execute('PRAGMA key = "x\'{}\'"'.format(key))
        verification = encrypted.execute("PRAGMA cipher_integrity_check").fetchall()
        quick_check = encrypted.execute("PRAGMA quick_check").fetchone()
        encrypted.execute("SELECT COUNT(*) FROM users").fetchone()
        encrypted.close()
        if verification or not quick_check or quick_check[0] != "ok":
            raise RuntimeError("La base cifrada no pasó la verificación de integridad.")

        os.rename(temporary, target)
    except Exception:
        if conn is not None:
            conn.close()
        if temporary.exists():
            temporary.unlink()
        raise


def main():
    parser = argparse.ArgumentParser(
        description="Copia una base SQLite sin cifrar a un archivo SQLCipher sin alterar el original."
    )
    parser.add_argument("source", nargs="?", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("target", nargs="?", type=Path, default=DEFAULT_TARGET)
    args = parser.parse_args()
    migrate(args.source, args.target, encryption_key())
    print("Migración verificada. El archivo original no fue modificado.")


if __name__ == "__main__":
    main()
