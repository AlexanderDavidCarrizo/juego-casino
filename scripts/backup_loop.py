import logging
import os
import time

from backup import backup_once


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
interval = int(os.environ.get("BACKUP_INTERVAL_SECONDS", "86400"))
if interval < 60:
    raise ValueError("BACKUP_INTERVAL_SECONDS debe ser al menos 60 segundos.")

while True:
    try:
        path = backup_once()
        logging.info("Backup PostgreSQL cifrado creado: %s", path)
    except Exception:
        logging.exception("Falló el backup PostgreSQL; se reintentará en %s segundos", interval)
    time.sleep(interval)

