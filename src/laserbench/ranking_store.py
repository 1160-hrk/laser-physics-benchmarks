"""Persistent ranking series; local administrator mode or managed participant mode.

Store only the validated, whitelisted projection of each submitted bundle.
The original ZIP remains with its owner for independent re-audit.
"""
from contextlib import contextmanager
from datetime import datetime,timezone
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

from .comparison import identity, require
from .leaderboard import (HASH, assemble, checked_alias, inspect_bundle, inspect_bundle_bytes,
                          read_series, score)
from .registry import cases, get_case

APPLICATION_ID=0x4C425253
DB_VERSION=1
MANAGED_DB_VERSION=2
RANK_CONTRACT_VERSION=1
MAX_RECORDS=1000
DEFAULT_DB=Path("results/ranking.sqlite3")


def canonical(obj):
    return json.dumps(obj,sort_keys=True,separators=(",",":"),allow_nan=False)


def digest(text):
    return sha256(text.encode("utf-8")).hexdigest()


def contract_sha256():
    """Fail closed if the registry or explicit ranking contract changes."""
    core=sorted(identity(c.metadata()) for c in cases()
                if c.profile=="standard" and
                c.category not in ("quantum-chemistry","infrastructure"))
    return digest(canonical({"version":RANK_CONTRACT_VERSION,"core":core,
                             "parallel_case":identity(get_case("QD02","quick").metadata()),
                             "parallel_protocol":"PS02-quick-32-auto-v1",
                             "serial_policy":"one-thread-warmup-three-repetitions",
                             "selection":"best-core-same-run-auto-v1"}))


@contextmanager
def database(path,*,write=False,initialize=False):
    path=Path(path).resolve()
    if initialize:
        path.parent.mkdir(parents=True,exist_ok=True)
    mode="rwc" if initialize else "rw" if write else "ro"
    db=sqlite3.connect(path.as_uri()+"?mode="+mode,uri=True,timeout=10)
    try:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA foreign_keys=ON")
        if write or initialize:
            db.execute("PRAGMA secure_delete=ON")
            db.execute("BEGIN IMMEDIATE")
        else:
            db.execute("BEGIN")
        app=db.execute("PRAGMA application_id").fetchone()[0]
        version=db.execute("PRAGMA user_version").fetchone()[0]
        if initialize:
            require(app==version==0 and not db.execute(
                "SELECT 1 FROM sqlite_master LIMIT 1").fetchone(),
                "database already initialized or not empty")
            db.execute("""CREATE TABLE configuration(
                singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                data TEXT NOT NULL, checksum TEXT NOT NULL)""")
            db.execute("""CREATE TABLE submissions(
                id INTEGER PRIMARY KEY,
                bundle_sha256 TEXT NOT NULL UNIQUE,
                alias TEXT NOT NULL COLLATE NOCASE,
                imported_utc TEXT NOT NULL,
                data TEXT NOT NULL, checksum TEXT NOT NULL)""")
            db.execute("CREATE INDEX submissions_alias ON submissions(alias,id)")
            db.execute(f"PRAGMA application_id={APPLICATION_ID}")
            db.execute(f"PRAGMA user_version={DB_VERSION}")
        else:
            require(app==APPLICATION_ID and version in (DB_VERSION,MANAGED_DB_VERSION),
                    "not a supported ranking database")
        yield db
        db.commit()
    except BaseException:
        db.rollback()
        raise
    finally:
        db.close()


def is_managed(db):
    return db.execute("PRAGMA user_version").fetchone()[0]==MANAGED_DB_VERSION


def require_local(db):
    require(not is_managed(db),"managed ranking database requires participant authorization")


def checked_json(raw,checksum):
    require(isinstance(raw,str) and digest(raw)==checksum,"stored record checksum mismatch")
    return json.loads(raw)


def configuration(db):
    row=db.execute("SELECT data,checksum FROM configuration WHERE singleton=1").fetchone()
    require(row is not None,"missing ranking configuration")
    cfg=checked_json(*row)
    require(cfg["contract_sha256"]==contract_sha256(),
            "ranking contract changed; use reviewed migration or a new database")
    return cfg


def initialize(path,reference_path,reference_sha256,alias,*,series_path=None,series_sha256=None):
    ref=inspect_bundle(reference_path,alias)
    require(ref["bundle_sha256"]==reference_sha256,"reference digest mismatch")
    require((series_path is None)==(series_sha256 is None),"provide series and digest together")
    policy=None
    if series_path is not None:
        policy,_=read_series(series_path,series_sha256)
        require(policy["reference_bundle_sha256"]==reference_sha256 and
                policy["lock_sha256"]==ref["lock_sha256"] and
                ref["commit"] in policy["approved_commits"],
                "series reference, lock or commit mismatch")
    cfg={"reference":ref,"policy":policy,"series_sha256":series_sha256,
         "contract_sha256":contract_sha256()}
    data=canonical(cfg)
    with database(path,initialize=True) as db:
        db.execute("INSERT INTO configuration VALUES(1,?,?)",(data,digest(data)))
    return {"reference_alias":ref["alias"],"reference_bundle_sha256":reference_sha256,
            "series_id":policy["series_id"] if policy else None,"official":False}


def approved(cfg):
    return set(cfg["policy"]["approved_commits"]) if cfg["policy"] else None


def decode(row):
    ident,sha,alias,imported,data,checksum=row
    item=checked_json(data,checksum)
    require(item["bundle_sha256"]==sha and item["alias"]==alias,
            "stored submission identity mismatch")
    return ident,imported,item


def check_add(db,cfg,item):
    """Identical eligibility checks for preview and transactional insertion."""
    ref=cfg["reference"]
    alias=item["alias"]
    require(alias.casefold()!=ref["alias"].casefold(),"reference alias is reserved")
    require(item["bundle_sha256"]!=ref["bundle_sha256"],"reference bundle is already registered")
    result=score(ref,item,approved(cfg))
    old=db.execute("SELECT id,bundle_sha256,alias,imported_utc,data,checksum FROM submissions WHERE bundle_sha256=?",
                   (item["bundle_sha256"],)).fetchone()
    if old is not None:
        _,_,existing=decode(old)
        require(existing["alias"]==alias,"bundle already registered under another alias")
        return result,True
    previous=db.execute("SELECT id,bundle_sha256,alias,imported_utc,data,checksum FROM submissions WHERE alias=? LIMIT 1",
                        (alias,)).fetchone()
    if previous is not None:
        _,_,existing=decode(previous)
        require(existing["alias"]==alias and existing["machine"]==item["machine"],
                "alias already assigned to a different spelling or machine configuration")
    require(db.execute("SELECT count(*) FROM submissions").fetchone()[0]<MAX_RECORDS,
            "ranking database capacity reached")
    return result,False


def preview_bytes(path,raw,alias):
    item=inspect_bundle_bytes(raw,alias)
    with database(path) as db:
        require_local(db)
        return preview_checked(db,configuration(db),item)


def preview_checked(db,cfg,item):
    result,duplicate=check_add(db,cfg,item)
    return {"projection":item,"duplicate":duplicate,
            "core_index":result["core_index"],"auto_index":result["auto_index"],
            "reference_bundle_sha256":cfg["reference"]["bundle_sha256"],
            "series_sha256":cfg["series_sha256"]}


def add_bytes(path,raw,alias,expected_digest,expected_reference,expected_series):
    item=inspect_bundle_bytes(raw,alias)
    require(item["bundle_sha256"]==expected_digest,"preview bundle changed")
    return _add(path,item,expected=(expected_reference,expected_series))


def add(path,bundle_path,alias):
    return _add(path,inspect_bundle(bundle_path,alias))


def _add(path,item,expected=None):
    with database(path,write=True) as db:
        require_local(db)
        return insert_checked(db,configuration(db),item,expected)


def insert_checked(db,cfg,item,expected=None):
    """Internal transaction helper; caller must enforce authorization first."""
    alias=item["alias"]
    if expected is not None:
        require(expected==(cfg["reference"]["bundle_sha256"],cfg["series_sha256"]),
                "ranking configuration changed since preview")
    result,duplicate=check_add(db,cfg,item)
    if duplicate:
        return {"added":False,"alias":alias,"bundle_sha256":item["bundle_sha256"]}
    data=canonical(item)
    db.execute("INSERT INTO submissions(bundle_sha256,alias,imported_utc,data,checksum) VALUES(?,?,?,?,?)",
               (item["bundle_sha256"],alias,datetime.now(timezone.utc).isoformat(),data,digest(data)))
    return {"added":True,"alias":alias,"bundle_sha256":item["bundle_sha256"],
            "core_index":result["core_index"],"auto_index":result["auto_index"]}


def scored_history(db,cfg,alias=None):
    sql="SELECT id,bundle_sha256,alias,imported_utc,data,checksum FROM submissions"
    params=()
    if alias is not None:
        sql+=" WHERE alias=?"
        params=(checked_alias(alias),)
    rows=[]
    for raw in db.execute(sql+" ORDER BY id DESC",params):
        ident,imported,item=decode(raw)
        rows.append((ident,{**score(cfg["reference"],item,approved(cfg)),"imported_utc":imported}))
    return rows


def history(path,alias=None):
    with database(path) as db:
        cfg=configuration(db)
        return [r for _,r in scored_history(db,cfg,alias)]


def board(path):
    with database(path) as db:
        cfg=configuration(db)
        ref=cfg["reference"]
        best={}
        # Descending insertion order makes a newer run win exact ties.
        for _,row in scored_history(db,cfg):
            key=row["alias"]
            if key not in best or row["core_index"]>best[key]["core_index"]:
                best[key]=row
        rows=[score(ref,ref,approved(cfg)),*best.values()]
        result=assemble(ref,rows,[],cfg["policy"],cfg["series_sha256"])
        result["selection"]="best_core_per_alias_same_run_auto"
        result["contract_sha256"]=cfg["contract_sha256"]
        result["submission_count"]=db.execute("SELECT count(*) FROM submissions").fetchone()[0]
        result["limitations"].append("Best core run per alias; Auto and category indices are from that same run, not independent best runs.")
        result["limitations"].append("Stored projection only; original ZIP must be retained separately for numerical re-audit.")
        return result


def remove(path,bundle_sha256):
    require(isinstance(bundle_sha256,str) and HASH.fullmatch(bundle_sha256),
            "specify full lowercase bundle SHA-256")
    with database(path,write=True) as db:
        require_local(db)
        cfg=configuration(db)
        require(bundle_sha256!=cfg["reference"]["bundle_sha256"],"cannot remove pinned reference")
        cur=db.execute("DELETE FROM submissions WHERE bundle_sha256=?",(bundle_sha256,))
        require(cur.rowcount==1,"unknown submission digest")
    return {"removed":True,"bundle_sha256":bundle_sha256}
