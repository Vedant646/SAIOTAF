"""Build a new SQLite snapshot while both source files are held against writes."""
from contextlib import ExitStack, closing
from pathlib import Path
from tempfile import TemporaryDirectory
import os
import sqlite3


def identifier(name):
    return '"' + name.replace('"', '""') + '"'


def consolidate(directory):
    destination = directory / "saiotaf.sqlite3"
    if destination.exists():
        raise FileExistsError(destination)
    with ExitStack() as stack:
        for name in ("db.sqlite3", "stufac_persistent.db"):
            path = directory / name
            if not path.is_file():
                raise FileNotFoundError(path)
            lock = stack.enter_context(closing(sqlite3.connect(path, timeout=1)))
            lock.execute("BEGIN IMMEDIATE")
        temp = Path(stack.enter_context(TemporaryDirectory(dir=directory))) / "combined.db"
        with closing(sqlite3.connect(temp)) as db:
            with closing(sqlite3.connect(directory / "db.sqlite3")) as orm:
                orm.backup(db)
            db.execute("ATTACH DATABASE ? AS legacy", (str(directory / "stufac_persistent.db"),))
            objects = db.execute("SELECT type, name, sql FROM legacy.sqlite_master WHERE sql IS NOT NULL AND name NOT LIKE 'sqlite_%' ORDER BY type DESC").fetchall()
            for kind, name, ddl in objects:
                if kind != "table":
                    raise ValueError(f"Review legacy {kind} {name} before consolidation")
                target = "legacy_opportunities" if name == "opportunities" else name
                if name == "opportunities":
                    import re
                    ddl = re.sub(r'(?i)(CREATE TABLE\s+)"?opportunities"?', r'\1legacy_opportunities', ddl, count=1)
                db.execute(ddl)
                src, dest = f"legacy.{identifier(name)}", f"main.{identifier(target)}"
                db.execute(f"INSERT INTO {dest} SELECT * FROM {src}")
                if db.execute(f"SELECT * FROM {src} EXCEPT SELECT * FROM {dest} LIMIT 1").fetchone():
                    raise ValueError(f"Row verification failed for {name}")
                if db.execute(f"SELECT (SELECT COUNT(*) FROM {src}) = (SELECT COUNT(*) FROM {dest})").fetchone() != (1,):
                    raise ValueError(f"Row count mismatch for {name}")
            for name, seq in db.execute("SELECT name, seq FROM legacy.sqlite_sequence"):
                db.execute("UPDATE main.sqlite_sequence SET seq = MAX(seq, ?) WHERE name = ?", (seq, name))
            if db.execute("PRAGMA integrity_check").fetchone() != ("ok",) or db.execute("PRAGMA foreign_key_check").fetchone():
                raise ValueError("Combined database did not pass integrity checks")
            db.commit()
        if os.name == "nt":
            temp.rename(destination)
        else:
            os.link(temp, destination)
    return destination


if __name__ == "__main__":
    print(consolidate(Path(__file__).resolve().parent))

