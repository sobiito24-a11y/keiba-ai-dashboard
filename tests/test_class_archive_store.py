import json
import sqlite3
import pytest
from core.class_archive_store import append, configuration, owner_export, TABLE

def env(path):
    return {"KEIBA_CLASS_ARCHIVE_OWNER_MODE":"1","KEIBA_CLASS_ARCHIVE_SQLITE":str(path)}

def test_restart_retry_and_existing_db_unchanged(tmp_path):
    p=tmp_path/"class_index.sqlite3"
    with sqlite3.connect(p) as conn:
        conn.execute("CREATE TABLE observations (id TEXT PRIMARY KEY)")
        conn.execute("INSERT INTO observations VALUES ('old')")
    book={"key1":{"horse_name":"馬A","observed_at":"2026-12-03T13:00:00+09:00","time_index":90}}
    assert append(book,env(p))==1
    assert append(book,env(p))==0
    assert append({"key2":dict(book["key1"],time_index=91)},env(p))==1
    out=json.loads(owner_export(env(p)))
    assert out["schema"]=="keiba-class-observation-journal-v1"
    assert len(out["observations"])==2
    with sqlite3.connect(p) as conn:
        assert conn.execute("SELECT id FROM observations").fetchall()==[("old",)]
        assert conn.execute(f"SELECT count(*) FROM {TABLE}").fetchone()[0]==2

def test_disabled_by_default(tmp_path):
    p=tmp_path/"class_index.sqlite3"
    assert append({"x":{}},{"KEIBA_CLASS_ARCHIVE_SQLITE":str(p)}) is None
    assert not p.exists()

def test_no_silent_fallback(tmp_path):
    with pytest.raises(ValueError):
        configuration({"KEIBA_CLASS_ARCHIVE_OWNER_MODE":"1"})
    with pytest.raises(ValueError):
        configuration(dict(env(tmp_path/"db"),KEIBA_CLASS_ARCHIVE_POSTGRES_DSN="secret"))
    with pytest.raises(ValueError):
        configuration(env("relative.sqlite3"))
