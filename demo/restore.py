"""Restore an authenticated snapshot once, without overwriting existing data."""
import io
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from cryptography.fernet import Fernet, InvalidToken


ROOT = Path(__file__).resolve().parents[1]
KEY = "Swappi-demo-20261215.key"


def restore():
    destination = ROOT / ".demo-data"
    if destination.exists():
        if not (destination / "db.sqlite3").is_file() or not (destination / "media").is_dir():
            raise SystemExit("Incomplete .demo-data folder. Extract a fresh project copy to another folder.")
        print("Using your existing demo data.")
        return
    locations = [ROOT / KEY, Path.home() / "Downloads" / KEY, ROOT.parent / KEY]
    key = next((p for p in locations if p.is_file()), None)
    if not key:
        raise SystemExit(f"Copy {KEY} to Downloads or beside Start-Swappi.bat, then run again.")
    try:
        content = Fernet(key.read_bytes().strip()).decrypt((ROOT / "demo" / "snapshot.fernet").read_bytes())
    except (ValueError, InvalidToken):
        raise SystemExit("Wrong key or damaged snapshot. Check the original files and retry.") from None
    with TemporaryDirectory(dir=ROOT, prefix=".demo-stage-") as temp:
        stage = Path(temp) / "data"
        with ZipFile(io.BytesIO(content)) as archive:
            for member in archive.namelist():
                path = (stage / member).resolve()
                if path != stage / "db.sqlite3" and not path.is_relative_to(stage / "media"):
                    raise SystemExit("Unexpected snapshot entry.")
            archive.extractall(stage)
        db = sqlite3.connect((stage / "db.sqlite3").as_uri() + "?mode=ro", uri=True)
        try:
            if db.execute("PRAGMA integrity_check").fetchone() != ("ok",) or db.execute("PRAGMA foreign_key_check").fetchone():
                raise SystemExit("Database verification failed.")
            count = db.execute("SELECT count(*) FROM listings_listing").fetchone()[0]
        finally:
            db.close()
        stage.rename(destination)
        print(f"Restored {count} listings and {len(archive.namelist()) - 1} media files.")


if __name__ == "__main__":
    restore()
