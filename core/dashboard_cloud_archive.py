"""Owner-only archive store. Raw prediction snapshots are immutable.

Each race may have a latest reference-update overlay. The original uploaded
.keiba bytes are never rewritten or exposed to unauthenticated users.
No shared Streamlit data cache is used for payloads or credentials.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
import gzip
import hashlib
import hmac
import io
import json
import os
from pathlib import Path
import re
import sqlite3
import secrets
import time
from typing import Any

from .prediction_snapshot import load_keiba, keiba_bytes, validate_event_snapshot

SCHEMA = "keiba_owner_archive_v1"
MAX_ARCHIVE = 50 * 1024 * 1024
MAX_RACE_JSON = 24 * 1024 * 1024
MAX_LIST = 1000
MODE = "クラウド保管（管理者）"
DEVICE_LOGIN_DAYS = 30
DEVICE_LOGIN_SECONDS = DEVICE_LOGIN_DAYS * 24 * 60 * 60


class ArchiveError(ValueError):
    pass


class ArchiveConflict(ArchiveError):
    pass


class DeviceLoginExpired(ArchiveError):
    pass


@dataclass(frozen=True)
class Config:
    backend: str
    location: str = field(repr=False)
    admin_hash: str = field(repr=False)


def config(env=None):
    env = os.environ if env is None else env
    dsn = str(env.get("KEIBA_ARCHIVE_POSTGRES_DSN") or "").strip()
    local = str(env.get("KEIBA_ARCHIVE_LOCAL_SQLITE") or "").strip()
    admin = str(env.get("KEIBA_ARCHIVE_ADMIN_SHA256") or "").strip().lower()
    if not dsn and not local and not admin:
        return None
    if bool(dsn) == bool(local) or not re.fullmatch(r"[0-9a-f]{64}", admin):
        raise ArchiveError("クラウド保管の接続・管理者設定が未完了です。")
    if local:
        path = Path(local).expanduser()
        if env.get("KEIBA_ARCHIVE_LOCAL_TEST") != "1" or not path.is_absolute() or not path.parent.is_dir():
            raise ArchiveError("ローカルDBは明示した開発環境でのみ利用できます。")
        return Config("sqlite", str(path), admin)
    return Config("postgres", dsn, admin)


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def key_matches(key, expected):
    # This is a generated, high-entropy access key, not a reusable password.
    return (isinstance(key, str) and 32 <= len(key) <= 256
            and hmac.compare_digest(sha(key.encode("utf-8")), expected))


def authorized(state, cfg):
    expiry=state.get("_cloud_archive_device_expires")
    return ((expiry is None or (type(expiry) is int and expiry>time.time()))
            and isinstance(state.get("_cloud_archive_authorized"), str)
            and hmac.compare_digest(state["_cloud_archive_authorized"], cfg.admin_hash))


def now_text():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _json(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _frozen(race):
    """Guard the original prediction and roster; allow reference overlays only.

    Existing archive update code may add diagnostics to debug_info and
    mobile_snapshot. The prediction tables, marks, race identity and original
    prestart evidence remain the original stored source.
    """
    prediction = race.get("prediction_result") or {}
    return sha(_json({
        "identity": {k:race.get(k) for k in ("race_id","race_mode","date","venue","race_number")},
        "horses": race.get("horses"),
        "prediction": {k:v for k,v in prediction.items() if k != "debug_info"},
        "mobile": {k:(race.get("mobile_snapshot") or {}).get(k)
                   for k in ("horses","prediction","independent_ai_v3","logic_version")},
        "independent": (prediction.get("debug_info") or {}).get("independent_ai_v3"),
    }))


PROTECTED = ("model_b_prediction", "jra_win_probability_calibration", "nar_winprob_calibration",
             "unified_ai_score_v1", "unified_race_decision_v1", "unified_marks_v1",
             "unified_marks_v3_research_v1", "unified_marks_partner_v1",
             "unified_marks_v2_baseline_v1", "five_way_prestart_v1",
             "axis_layer_reference_v1", "win_evidence_shadow_v1", "win_evidence_display_v1",
             "primary_mark_review_v1")


def _index(event):
    return {str(r["race_id"]): {
                "frozen": _frozen(r), "digest": sha(_json(r)),
                "protected": {key:sha(_json(r[key])) for key in PROTECTED if key in r},
            } for r in event["races"]}


def _matches_original(race, entry):
    return (_frozen(race)==entry["frozen"] and
            all(key in race and sha(_json(race[key]))==digest
                for key,digest in entry["protected"].items()))


def _safe_filename(name):
    name = re.split(r"[/\\]", str(name or ""))[-1].strip()
    if not name.lower().endswith(".keiba") or len(name)>255 or any(ord(c)<32 for c in name):
        raise ArchiveError(".keibaファイルを選択してください。")
    return name


def _race_bytes(race):
    raw = _json(race)
    if len(raw)>MAX_RACE_JSON:
        raise ArchiveError("更新レースのサイズが上限を超えました。元ファイルは保持されています。")
    return sha(raw), gzip.compress(raw, compresslevel=6, mtime=0)


def _unpack(payload, digest):
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(bytes(payload))) as f:
            raw=f.read(MAX_RACE_JSON+1)
        if len(raw)>MAX_RACE_JSON or not hmac.compare_digest(sha(raw), digest):
            raise ArchiveError("保存済み更新データの整合性が不正です。")
        value=json.loads(raw)
    except (OSError, EOFError, UnicodeError, json.JSONDecodeError) as exc:
        raise ArchiveError("保存済み更新データを読み込めません。") from exc
    if not isinstance(value, dict):
        raise ArchiveError("保存済み更新データの形式が不正です。")
    return value


def postgres_tls_options(settings):
    """Use the provider's documented trust anchor for its database hosts."""
    host=str(settings.get("host") or "").lower().rstrip(".")
    ca=settings.get("sslrootcert")
    if not ca and (host.endswith(".pooler.supabase.com") or host.endswith(".supabase.co")):
        ca=str(Path(__file__).with_name("certificates") / "supabase-prod-ca-2021.crt")
    return {"sslmode":"verify-full","sslrootcert":ca or "system"}


def safe_connection_issue(exc):
    """Short administrator diagnostic, never include DSNs, secrets or raw errors."""
    message=str(exc).lower()
    if isinstance(exc, ImportError):
        return "PostgreSQL接続ライブラリ未取得"
    if any(x in message for x in ("certificate","ssl","tls","root cert")):
        return "SSL証明書の照合に失敗"
    if any(x in message for x in ("password authentication","authentication credentials","invalid password","tenant or user not found")):
        return "データベース認証に失敗"
    if any(x in message for x in ("timeout","timed out","connection refused","network is unreachable","could not translate host","connection failed","no route to host")):
        return "データベース通信に失敗"
    if "permission denied" in message or "insufficient privilege" in message:
        return "データベース権限不足"
    if "unsupported startup parameter" in message:
        return "プーラーの接続設定が未対応"
    state=getattr(exc,"sqlstate",None)
    return "DB処理エラー"+("（SQLSTATE "+state+"）" if isinstance(state,str) and re.fullmatch(r"[0-9A-Z]{5}",state) else "")


class Store:
    def __init__(self, cfg: Config, *, connect=None):
        self.cfg=cfg
        self._connect_override=connect
        self.a = "archives" if cfg.backend=="sqlite" else SCHEMA+".archives"
        self.r = "race_updates" if cfg.backend=="sqlite" else SCHEMA+".race_updates"
        self.t = "device_logins" if cfg.backend=="sqlite" else SCHEMA+".device_logins"

    def sql(self, query):
        return query if self.cfg.backend=="sqlite" else query.replace("?", "%s")

    @contextmanager
    def db(self):
        if self.cfg.backend=="sqlite":
            conn=sqlite3.connect(self.cfg.location, timeout=10)
        else:
            if self._connect_override:
                conn=self._connect_override(self.cfg.location)
            else:
                import psycopg
                from psycopg.conninfo import conninfo_to_dict
                # TLS certificate verification is mandatory; DSN can provide
                # the database service's CA explicitly.
                settings=conninfo_to_dict(self.cfg.location)
                conn=psycopg.connect(self.cfg.location, connect_timeout=10,
                    **postgres_tls_options(settings))
        try:
            with conn.cursor() if self.cfg.backend=="postgres" else _sqlite_cursor(conn) as cur:
                if self.cfg.backend=="sqlite":
                    cur.execute("PRAGMA foreign_keys=ON")
                    cur.execute("BEGIN IMMEDIATE")
                    binary="BLOB"
                else:
                    # Set timeouts after connection, rather than sending a
                    # startup options string some managed poolers reject.
                    cur.execute("SET LOCAL statement_timeout = '15000ms'")
                    cur.execute("SET LOCAL lock_timeout = '5000ms'")
                    cur.execute(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}")
                    cur.execute(f"REVOKE ALL ON SCHEMA {SCHEMA} FROM PUBLIC")
                    binary="BYTEA"
                cur.execute(f"""CREATE TABLE IF NOT EXISTS {self.a} (
                    id TEXT PRIMARY KEY, filename TEXT NOT NULL, first_day TEXT NOT NULL,
                    last_day TEXT NOT NULL, race_count INTEGER NOT NULL, registered_at TEXT NOT NULL,
                    payload {binary} NOT NULL, race_index TEXT NOT NULL)""")
                cur.execute(f"""CREATE TABLE IF NOT EXISTS {self.r} (
                    archive_id TEXT NOT NULL REFERENCES {self.a}(id),
                    race_id TEXT NOT NULL, revision INTEGER NOT NULL,
                    updated_at TEXT NOT NULL, digest TEXT NOT NULL, payload {binary} NOT NULL,
                    PRIMARY KEY(archive_id, race_id))""")
                if self.cfg.backend=="postgres":
                    # Private schema + no public privileges, with no visitor policy.
                    cur.execute(f"REVOKE ALL ON TABLE {self.a}, {self.r} FROM PUBLIC")
                    cur.execute(f"ALTER TABLE {self.a} ENABLE ROW LEVEL SECURITY")
                    cur.execute(f"ALTER TABLE {self.r} ENABLE ROW LEVEL SECURITY")
                yield cur
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _device_digest(self, token):
        # Opaque 256-bit random credentials are not admin keys. A keyed digest
        # in the DB also invalidates every remembered device on key rotation.
        if not isinstance(token,str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}",token):
            return None
        return hmac.new(bytes.fromhex(self.cfg.admin_hash),token.encode("ascii"),hashlib.sha256).hexdigest()

    def _device_table(self,c):
        c.execute(f"""CREATE TABLE IF NOT EXISTS {self.t} (
            digest TEXT PRIMARY KEY, expires_at BIGINT NOT NULL)""")
        if self.cfg.backend=="postgres":
            c.execute(f"REVOKE ALL ON TABLE {self.t} FROM PUBLIC")
            c.execute(f"ALTER TABLE {self.t} ENABLE ROW LEVEL SECURITY")

    def _device_expiry(self,c,digest):
        if not isinstance(digest,str) or not re.fullmatch(r"[0-9a-f]{64}",digest):
            return None
        c.execute(self.sql(f"SELECT expires_at FROM {self.t} WHERE digest=?"),(digest,))
        row=c.fetchone()
        return int(row[0]) if row and type(row[0]) is int and row[0]>time.time() else None

    def _require_device(self,c,digest):
        if digest is not None and self._device_expiry(c,digest) is None:
            raise DeviceLoginExpired("この端末のログイン期限が切れました。管理者キーで再ログインしてください。")

    def issue_device_token(self):
        """Called only after a verified explicit management key login."""
        token=secrets.token_urlsafe(32)
        digest=self._device_digest(token)
        expiry=int(time.time())+DEVICE_LOGIN_SECONDS
        with self.db() as c:
            self._device_table(c)
            c.execute(self.sql(f"DELETE FROM {self.t} WHERE expires_at<=?"),(int(time.time()),))
            c.execute(self.sql(f"INSERT INTO {self.t} (digest,expires_at) VALUES (?,?)"),(digest,expiry))
        return token,digest,expiry

    def restore_device_token(self,token):
        digest=self._device_digest(token)
        if digest is None:return None
        with self.db() as c:
            self._device_table(c)
            expiry=self._device_expiry(c,digest)
        return (digest,expiry) if expiry is not None else None

    def revoke_device(self,digest):
        if not isinstance(digest,str) or not re.fullmatch(r"[0-9a-f]{64}",digest):
            return
        with self.db() as c:
            self._device_table(c)
            c.execute(self.sql(f"DELETE FROM {self.t} WHERE digest=?"),(digest,))

    def revoke_browser_token(self,token):
        digest=self._device_digest(token)
        if digest:self.revoke_device(digest)

    def register(self, filename, payload, *, remember_digest=None):
        name=_safe_filename(filename)
        if not isinstance(payload, bytes) or not 0<len(payload)<=MAX_ARCHIVE:
            raise ArchiveError("登録は50MB以下の.keibaに対応します。")
        event=load_keiba(payload)
        aid=sha(payload)
        dates=sorted(str(r.get("date") or "") for r in event["races"])
        index=_index(event)
        with self.db() as c:
            self._require_device(c,remember_digest)
            c.execute(self.sql(f"""INSERT INTO {self.a}
                (id,filename,first_day,last_day,race_count,registered_at,payload,race_index)
                VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(id) DO NOTHING"""),
                (aid,name,dates[0],dates[-1],len(dates),now_text(),payload,_json(index).decode()))
            created=c.rowcount==1
        return aid,created

    def list_archives(self, *, remember_digest=None):
        with self.db() as c:
            self._require_device(c,remember_digest)
            c.execute(f"""SELECT a.id,a.filename,a.first_day,a.last_day,a.race_count,
                a.registered_at,MAX(r.updated_at) FROM {self.a} a
                LEFT JOIN {self.r} r ON r.archive_id=a.id
                GROUP BY a.id,a.filename,a.first_day,a.last_day,a.race_count,a.registered_at
                ORDER BY a.last_day DESC,a.registered_at DESC,a.id DESC LIMIT {MAX_LIST}""")
            return [dict(zip(("id","filename","first_day","last_day","race_count","registered_at","updated_at"), row)) for row in c.fetchall()]

    def open(self, aid, *, remember_digest=None):
        with self.db() as c:
            self._require_device(c,remember_digest)
            c.execute(self.sql(f"SELECT filename,payload,race_index FROM {self.a} WHERE id=?"),(aid,))
            base=c.fetchone()
            if not base:
                raise ArchiveError("登録済みファイルが見つかりません。")
            c.execute(self.sql(f"SELECT race_id,revision,digest,payload FROM {self.r} WHERE archive_id=?"),(aid,))
            updates=c.fetchall()
        name, raw, index_json=base
        raw=bytes(raw)
        if not hmac.compare_digest(sha(raw), aid):
            raise ArchiveError("元ファイルの整合性が不正です。")
        event=load_keiba(raw)
        index=json.loads(index_json)
        if index!=_index(event):
            raise ArchiveError("元ファイルのレース管理情報が一致しません。")
        revisions={}
        if updates:
            by_id={str(r["race_id"]):r for r in event["races"]}
            for rid,revision,digest,payload in updates:
                r=_unpack(payload,digest)
                if (rid not in index or str(r.get("race_id"))!=rid or
                        not _matches_original(r,index[rid])):
                    raise ArchiveError("更新レースが元の予想・馬情報に一致しません。")
                by_id[rid]=r
                revisions[rid]=int(revision)
            event=dict(event,races=[by_id[str(r["race_id"])] for r in event["races"]])
            validate_event_snapshot(event)
            raw=keiba_bytes(event)
        return name,raw,revisions

    def save_race(self, aid, race, expected_revision=0, *, remember_digest=None):
        rid=str(race.get("race_id") or "")
        digest,packed=_race_bytes(race)
        with self.db() as c:
            self._require_device(c,remember_digest)
            c.execute(self.sql(f"SELECT race_index FROM {self.a} WHERE id=?"),(aid,))
            base=c.fetchone()
            if not base:
                raise ArchiveError("元ファイルが見つかりません。")
            entry=json.loads(base[0]).get(rid)
            if not entry or not _matches_original(race,entry):
                raise ArchiveError("元のAI予想・出走馬と一致しないため保存しません。")
            c.execute(self.sql(f"SELECT revision,digest FROM {self.r} WHERE archive_id=? AND race_id=?"),(aid,rid))
            prev=c.fetchone()
            if prev and prev[1]==digest:
                return int(prev[0]),False
            if (prev is None and expected_revision!=0) or (prev is not None and int(prev[0])!=expected_revision):
                raise ArchiveConflict("別端末で更新済みです。保管データを開き直してください。")
            if prev is None and digest==entry["digest"]:
                return 0,False
            revision=expected_revision+1
            if prev is None:
                c.execute(self.sql(f"""INSERT INTO {self.r} (archive_id,race_id,revision,updated_at,digest,payload)
                    VALUES (?,?,?,?,?,?) ON CONFLICT(archive_id,race_id) DO NOTHING"""),
                    (aid,rid,revision,now_text(),digest,packed))
            else:
                c.execute(self.sql(f"""UPDATE {self.r} SET revision=?,updated_at=?,digest=?,payload=?
                    WHERE archive_id=? AND race_id=? AND revision=?"""),
                    (revision,now_text(),digest,packed,aid,rid,expected_revision))
            if c.rowcount!=1:
                raise ArchiveConflict("別端末で更新済みです。保管データを開き直してください。")
        return revision,True


@contextmanager
def _sqlite_cursor(conn):
    cur=conn.cursor()
    try:
        yield cur
    finally:
        cur.close()
