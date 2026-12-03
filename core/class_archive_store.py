"""Owner-configured durable class observation journal; no model writes.

SQLite uses an explicitly configured persistent disk path (can be the existing
class_index.sqlite3). PostgreSQL is for a private/access-controlled deployment.
Never expose database rows to public browser sessions. No credentials in UI.
"""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3

TABLE = "keiba_class_archive_journal"
CREATE = f"CREATE TABLE IF NOT EXISTS {TABLE} (observation_id TEXT PRIMARY KEY, payload TEXT NOT NULL)"


def configuration(env=None):
    env = os.environ if env is None else env
    if env.get("KEIBA_CLASS_ARCHIVE_OWNER_MODE") != "1":
        return None
    sqlite_path = env.get("KEIBA_CLASS_ARCHIVE_SQLITE", "").strip()
    postgres_dsn = env.get("KEIBA_CLASS_ARCHIVE_POSTGRES_DSN", "").strip()
    if bool(sqlite_path) == bool(postgres_dsn):
        raise ValueError("configure exactly one archive storage backend")
    if sqlite_path:
        path = Path(sqlite_path).expanduser()
        if not path.is_absolute() or not path.parent.is_dir():
            raise ValueError("archive requires an absolute path on an existing persistent directory")
        return "sqlite", str(path)
    return "postgres", postgres_dsn


def _encoded(journal):
    return [(str(k), json.dumps(v,ensure_ascii=False,sort_keys=True,
                                 separators=(",",":"),allow_nan=False))
            for k,v in journal.items()]


def append_sqlite(path, journal):
    rows = _encoded(journal)
    with closing(sqlite3.connect(path,timeout=10)) as conn:
        with conn:
            conn.execute(CREATE)
            cur = conn.executemany(f"INSERT OR IGNORE INTO {TABLE} VALUES (?,?)",rows)
            return cur.rowcount


def _pg_connect(dsn):
    import psycopg
    # A remote production store must verify the server identity.
    return psycopg.connect(dsn,connect_timeout=5,sslmode="verify-full",
                           options="-c statement_timeout=10000 -c lock_timeout=5000")


def append_postgres(dsn, journal, *, connect=None):
    rows = _encoded(journal)
    with (connect or _pg_connect)(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute(CREATE)
            cur.executemany(f"INSERT INTO {TABLE} VALUES (%s,%s) ON CONFLICT (observation_id) DO NOTHING",rows)
            return cur.rowcount


def append(journal, env=None):
    """None=not configured; integer=committed inserts, including zero on retry."""
    config = configuration(env)
    if config is None:
        return None
    if config[0] == "sqlite":
        return append_sqlite(config[1],journal)
    return append_postgres(config[1],journal)


def owner_export(env=None):
    """Only an administrator running the local CLI may read the entire journal."""
    from .class_archive_capture import export
    config = configuration(env)
    if not config:
        raise ValueError("durable storage is not enabled")
    if config[0] == "sqlite":
        with closing(sqlite3.connect(config[1],timeout=10)) as conn:
            rows = conn.execute(f"SELECT observation_id,payload FROM {TABLE} ORDER BY observation_id").fetchall()
    else:
        with _pg_connect(config[1]) as conn:
            rows = conn.execute(f"SELECT observation_id,payload FROM {TABLE} ORDER BY observation_id").fetchall()
    return export({k:json.loads(v) for k,v in rows})


def main():
    parser=argparse.ArgumentParser(description="Owner-only export of durable class journal")
    parser.add_argument("--export",type=Path,required=True)
    args=parser.parse_args()
    data=owner_export()
    # Do not overwrite an existing export silently.
    with args.export.open("xb") as out:
        out.write(data)


if __name__=="__main__":
    main()
