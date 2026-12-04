"""Owner-configured persistent condition evidence journal, separate from class DB."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3
from .class_archive_store import configuration, _encoded, _pg_connect

TABLE="keiba_condition_evidence_journal"
CREATE=f"CREATE TABLE IF NOT EXISTS {TABLE} (observation_id TEXT PRIMARY KEY, payload TEXT NOT NULL)"


def append(journal,env=None):
    config=configuration(env)
    if config is None:
        return None
    rows=_encoded(journal)
    if config[0]=="sqlite":
        with closing(sqlite3.connect(config[1],timeout=2)) as conn:
            with conn:
                conn.execute(CREATE)
                return conn.executemany(f"INSERT OR IGNORE INTO {TABLE} VALUES (?,?)",rows).rowcount
    with _pg_connect(config[1]) as conn:
        with conn.cursor() as cur:
            cur.execute(CREATE)
            cur.executemany(f"INSERT INTO {TABLE} VALUES (%s,%s) ON CONFLICT (observation_id) DO NOTHING",rows)
            return cur.rowcount


def owner_export(env=None):
    from .condition_evidence_capture import export
    config=configuration(env)
    if config is None:
        raise ValueError("durable storage is not enabled")
    if config[0]=="sqlite":
        with closing(sqlite3.connect(config[1],timeout=2)) as conn:
            rows=conn.execute(f"SELECT observation_id,payload FROM {TABLE} ORDER BY observation_id").fetchall()
    else:
        with _pg_connect(config[1]) as conn:
            rows=conn.execute(f"SELECT observation_id,payload FROM {TABLE} ORDER BY observation_id").fetchall()
    return export({k:json.loads(v) for k,v in rows})


def main():
    parser=argparse.ArgumentParser(description="Owner-only export of condition evidence journal")
    parser.add_argument("--export",type=Path,required=True)
    args=parser.parse_args()
    with args.export.open("xb") as f:
        f.write(owner_export())


if __name__=="__main__":
    main()
