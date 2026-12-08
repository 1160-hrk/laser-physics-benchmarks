"""Local, opt-in archive of original calibration result bytes; not a server."""
from contextlib import contextmanager
from datetime import datetime,timezone
import hashlib
from pathlib import Path
import re
import sqlite3

from .comparison import (MAX_BYTES,parse_result,validate_header,index_cases,
                         index_configs,single_metric,parallel_metric,compare)

APPLICATION_ID=0x4C42434F
DB_VERSION=1
DEFAULT_DB=Path("results/collection.sqlite3")
ALIAS=re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._-]{0,63}")
DIGEST=re.compile(r"[a-f0-9]{64}")


@contextmanager
def database(path,create=False):
    path=Path(path).resolve()
    if create:
        path.parent.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(path.as_uri()+("?mode=rwc" if create else "?mode=ro"),uri=True,timeout=10)
    try:
        db.execute("PRAGMA trusted_schema=OFF")
        if create:
            db.execute("BEGIN IMMEDIATE")
        app=db.execute("PRAGMA application_id").fetchone()[0]
        version=db.execute("PRAGMA user_version").fetchone()[0]
        if create and app==version==0 and not db.execute(
                "SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
            db.execute("""CREATE TABLE records(
                digest TEXT PRIMARY KEY, alias TEXT NOT NULL,
                imported_utc TEXT NOT NULL, kind TEXT NOT NULL,
                size_bytes INTEGER NOT NULL, raw BLOB NOT NULL)""")
            db.execute(f"PRAGMA application_id={APPLICATION_ID}")
            db.execute(f"PRAGMA user_version={DB_VERSION}")
        elif app!=APPLICATION_ID or version!=DB_VERSION:
            raise ValueError("not a supported LaserBench collection database")
        yield db
        if create:
            db.commit()
    except BaseException:
        if create:
            db.rollback()
        raise
    finally:
        db.close()


def checked(raw):
    obj,digest=parse_result(raw)
    kind=validate_header(obj)
    if kind=="single":
        rows=index_cases(obj)
        if not rows:
            raise ValueError("no case records")
        for row in rows.values():
            if row.get("status") not in ("passed","invalid","skipped","timeout","error"):
                raise ValueError("unknown case status")
            single_metric(row)
    elif kind=="parallel":
        rows=index_configs(obj)
        if not rows:
            raise ValueError("no parallel configurations")
        for row in rows.values():
            parallel_metric(obj,row)
    else:
        raise ValueError("collection accepts raw single and parallel results only")
    return obj,digest,kind


def add(path,alias,db_path=DEFAULT_DB):
    if not isinstance(alias,str) or not ALIAS.fullmatch(alias) or alias!=alias.strip():
        raise ValueError("alias must be 1..64 ASCII letters, digits, spaces, periods, underscores or hyphens")
    with Path(path).open("rb") as f:
        raw=f.read(MAX_BYTES+1)
    _,digest,kind=checked(raw)
    with database(db_path,create=True) as db:
        old=db.execute("SELECT alias,kind,size_bytes,raw FROM records WHERE digest=?",(digest,)).fetchone()
        if old is not None:
            if old[0]!=alias:
                raise ValueError("these exact bytes are already registered under a different alias")
            if old[1:]!=(kind,len(raw),raw):
                raise ValueError("stored record integrity mismatch")
            return {"sha256":digest,"alias":alias,"kind":kind,"added":False}
        db.execute("INSERT INTO records VALUES(?,?,?,?,?,?)",
                   (digest,alias,datetime.now(timezone.utc).isoformat(),kind,len(raw),raw))
    return {"sha256":digest,"alias":alias,"kind":kind,"added":True}


def list_records(db_path=DEFAULT_DB,alias=None):
    with database(db_path) as db:
        sql="SELECT digest,alias,imported_utc,kind,size_bytes FROM records"
        params=()
        if alias is not None:
            sql+=" WHERE alias=?"
            params=(alias,)
        rows=db.execute(sql+" ORDER BY imported_utc,digest",params)
        return [dict(zip(("sha256","alias","imported_utc","kind","size_bytes"),row)) for row in rows]


def load(db,digest):
    if not isinstance(digest,str) or not DIGEST.fullmatch(digest):
        raise ValueError("specify the full lowercase SHA-256")
    row=db.execute("SELECT alias,kind,size_bytes,length(raw) FROM records WHERE digest=?",(digest,)).fetchone()
    if row is None:
        raise ValueError("unknown collection record")
    alias,kind,size,actual=row
    if size!=actual or not 0<size<=MAX_BYTES:
        raise ValueError("stored size mismatch or exceeds limit")
    raw=db.execute("SELECT raw FROM records WHERE digest=?",(digest,)).fetchone()[0]
    if hashlib.sha256(raw).hexdigest()!=digest:
        raise ValueError("stored digest mismatch")
    obj,_,actual_kind=checked(raw)
    if kind!=actual_kind:
        raise ValueError("stored kind mismatch")
    return obj,alias,raw


def compare_records(reference,candidate,db_path=DEFAULT_DB):
    with database(db_path) as db:
        a,alias_a,_=load(db,reference)
        b,alias_b,_=load(db,candidate)
    return {**compare(a,b,reference,candidate),
            "collection_aliases":{"reference":alias_a,"candidate":alias_b}}


def export_record(digest,output,db_path=DEFAULT_DB):
    with database(db_path) as db:
        _,_,raw=load(db,digest)
    output=Path(output)
    output.parent.mkdir(parents=True,exist_ok=True)
    # Exclusive creation prevents accidentally replacing original measurements.
    with output.open("xb") as f:
        f.write(raw)
