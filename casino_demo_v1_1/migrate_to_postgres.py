import argparse
import os
import sqlite3
from pathlib import Path


ROOT = Path(__file__).resolve().parent
DEFAULT_SOURCE = ROOT / "casino_demo.sqlite3"
TABLE_COLUMNS = {
    "users": (
        "id, public_id, username, display_name, password_hash, role, balance, "
        "active, created_at, last_name_change, last_password_change"
    ),
    "ledger": "id, user_id, actor_id, amount, reason, created_at",
    "game_rounds": (
        "id, user_id, game, bet, choice, number, color, payout, net_change, created_at"
    ),
}


def migrate(source_path):
    if not os.environ.get("DATABASE_URL") and not os.environ.get("POSTGRES_URL"):
        raise RuntimeError("Definí DATABASE_URL o POSTGRES_URL para conectar con PostgreSQL.")

    import app as casino_app

    source_path = source_path.resolve()
    if not source_path.is_file():
        raise FileNotFoundError("No existe la base SQLite: {}".format(source_path))

    source = sqlite3.connect(source_path)
    source.row_factory = sqlite3.Row
    target = None
    try:
        target = casino_app.connect_db()
        integrity = source.execute("PRAGMA quick_check").fetchone()
        if not integrity or integrity[0] != "ok":
            raise RuntimeError("La base SQLite de origen no pasó la verificación.")
        source_tables = {
            row[0] for row in source.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        missing = set(TABLE_COLUMNS) - source_tables
        if missing:
            raise RuntimeError("Faltan tablas en la base SQLite: {}".format(", ".join(sorted(missing))))

        if target.execute("SELECT COUNT(*) AS total FROM users").fetchone()["total"]:
            raise RuntimeError(
                "La base PostgreSQL ya contiene usuarios; se detuvo para no mezclar ni sobrescribir datos."
            )

        casino_app.begin_balance_transaction(target)
        counts = {}
        for table, columns in TABLE_COLUMNS.items():
            column_names = [name.strip() for name in columns.split(",")]
            placeholders = ",".join("?" for _ in column_names)
            insert = "INSERT INTO {} ({}) VALUES ({})".format(table, columns, placeholders)
            rows = source.execute(
                "SELECT {} FROM {} ORDER BY id".format(columns, table)
            )
            count = 0
            for row in rows:
                target.execute(insert, tuple(row))
                count += 1
            counts[table] = count

        for table in TABLE_COLUMNS:
            target.execute(
                "SELECT setval(pg_get_serial_sequence(?, 'id'), "
                "COALESCE(MAX(id), 1), MAX(id) IS NOT NULL) FROM {}".format(table),
                (table,),
            )
        target.commit()
        return counts
    except Exception:
        if target is not None and target.in_transaction:
            target.rollback()
        raise
    finally:
        source.close()
        if target is not None:
            target.close()


def main():
    parser = argparse.ArgumentParser(
        description="Copia los perfiles y el historial de SQLite a PostgreSQL sin alterar el original."
    )
    parser.add_argument("source", nargs="?", type=Path, default=DEFAULT_SOURCE)
    args = parser.parse_args()
    counts = migrate(args.source)
    print(
        "Migración completada: {} usuarios, {} movimientos y {} partidas.".format(
            counts["users"], counts["ledger"], counts["game_rounds"]
        )
    )


if __name__ == "__main__":
    main()
