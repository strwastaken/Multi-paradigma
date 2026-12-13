import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from sqlalchemy import create_engine, insert, select, text
from backend.database import Base, Product


class BackupError(Exception):
    pass


def checksum(rows: list[dict]) -> str:
    return hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()


def read_rows(url: str) -> list[dict]:
    engine = create_engine(url)
    with engine.connect() as db:
        return [dict(r) for r in db.execute(select(Product.__table__).order_by(Product.id)).mappings()]


def save_backup(url: str, source_id: str, folder: str = "backups") -> str:
    rows = read_rows(url)
    now = datetime.now(timezone.utc)
    Path(folder).mkdir(exist_ok=True)
    path = Path(folder) / f"backup-{now:%Y%m%d-%H%M%S}.json"
    data = {"created_at": now.isoformat(), "source_id": source_id, "checksum": checksum(rows), "rows": rows}
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return str(path)


def load_backup(path: str) -> dict:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if checksum(data["rows"]) != data["checksum"]:
            raise BackupError("Sérült mentés")
        return data
    except (OSError, ValueError, KeyError) as error:
        raise BackupError(f"Hiányzó vagy hibás mentés: {path}") from error


def restore(url: str, rows: list[dict]) -> None:
    """Üres adatbázisba visszaállít, majd ellenőriz. Újrafuttatva nem duplikál."""
    engine = create_engine(url)
    Base.metadata.create_all(engine)
    current = read_rows(url)
    if not current and rows:
        with engine.begin() as db:
            db.execute(insert(Product.__table__), rows)
            if engine.dialect.name == "postgresql":
                db.execute(text("SELECT setval(pg_get_serial_sequence('products','id'), "
                                "(SELECT max(id) FROM products))"))
    elif current != rows:
        raise BackupError("A céladatbázis nem üres és eltér a mentéstől")
    if read_rows(url) != rows:
        raise BackupError("A visszaállított adatok eltérnek")
