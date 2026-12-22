#!/usr/bin/env python3
"""Create consistent, permission-restricted SQLite and environment backups."""

from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import shutil
import sqlite3


ROOT = Path("/opt/scan-prod")
DATABASE = ROOT / "instance" / "scan_pret.db"
ENV_FILE = ROOT / ".env"
BACKUP_DIR = ROOT / "backup"
RETENTION = timedelta(days=7)


def main():
    BACKUP_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(BACKUP_DIR, 0o700)
    now = datetime.now(timezone.utc)
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    db_backup = BACKUP_DIR / f"scan_pret-{stamp}.db"
    env_backup = BACKUP_DIR / f"scan-prod-env-{stamp}"

    source = sqlite3.connect(f"file:{DATABASE}?mode=ro", uri=True, timeout=30)
    destination = sqlite3.connect(db_backup)
    try:
        source.backup(destination)
        result = destination.execute("PRAGMA integrity_check").fetchone()[0]
        if result != "ok":
            raise RuntimeError(f"SQLite backup integrity check failed: {result}")
    except Exception:
        destination.close()
        source.close()
        db_backup.unlink(missing_ok=True)
        raise
    destination.close()
    source.close()
    os.chmod(db_backup, 0o600)

    shutil.copyfile(ENV_FILE, env_backup)
    os.chmod(env_backup, 0o600)

    cutoff = now - RETENTION
    for candidate in BACKUP_DIR.iterdir():
        if candidate == db_backup or candidate == env_backup or not candidate.is_file():
            continue
        if not (candidate.name.startswith("scan_pret-") or candidate.name.startswith("scan-prod-env-")):
            continue
        modified = datetime.fromtimestamp(candidate.stat().st_mtime, timezone.utc)
        if modified < cutoff:
            candidate.unlink()

    print(f"Backup created and verified: {db_backup.name}")


if __name__ == "__main__":
    main()
