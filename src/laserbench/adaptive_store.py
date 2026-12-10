"""Separate fresh-series database. Store only server-derived metric projections."""
from contextlib import contextmanager
from datetime import datetime, timezone
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

from .adaptive_validation import inspect_archive, compare_projections, MAX_ARCHIVE
from .comparison import require
from .leaderboard import checked_alias, safe_machine

APPLICATION_ID = 0x4C424152
DB_VERSION = 1
MAX_RECORDS = 1000
MAX_ALIASES = 200
DEFAULT_DB = Path("results/adaptive-ranking.sqlite3")


@dataclass(frozen=True)
class StoreContract:
    application_id: int
    board_kind: str
    expected: int
    inspect: object
    compare: object


ADAPTIVE = StoreContract(APPLICATION_ID, "adaptive-ranking", 25,
                         lambda *a, **kw: inspect_archive(*a, **kw),
                         lambda *a, **kw: compare_projections(*a, **kw))


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False)


def encoded(obj):
    raw = canonical(obj)
    return raw, sha256(raw.encode("utf-8")).hexdigest()


def decoded(raw, digest):
    require(sha256(raw.encode("utf-8")).hexdigest() == digest, "stored record digest mismatch")
    return json.loads(raw)


@contextmanager
def database(path, *, write=False, initialize=False, contract=ADAPTIVE):
    path = Path(path).resolve()
    if initialize:
        path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path.as_uri() + "?mode=" + (
        "rwc" if initialize else "rw" if write else "ro"), uri=True, timeout=10)
    try:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("BEGIN IMMEDIATE" if write or initialize else "BEGIN")
        app = db.execute("PRAGMA application_id").fetchone()[0]
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if initialize:
            require(app == version == 0 and not db.execute(
                "SELECT 1 FROM sqlite_master LIMIT 1").fetchone(), "database not empty")
            db.execute("CREATE TABLE configuration (id INTEGER PRIMARY KEY CHECK(id=1), data TEXT NOT NULL, digest TEXT NOT NULL)")
            db.execute("""CREATE TABLE submissions (
                id INTEGER PRIMARY KEY, archive_sha256 TEXT NOT NULL UNIQUE,
                alias TEXT NOT NULL COLLATE NOCASE, received_utc TEXT NOT NULL,
                data TEXT NOT NULL, digest TEXT NOT NULL)""")
            db.execute("CREATE INDEX submissions_alias ON submissions(alias,id)")
            db.execute(f"PRAGMA application_id={contract.application_id}")
            db.execute(f"PRAGMA user_version={DB_VERSION}")
        else:
            require(app == contract.application_id and version == DB_VERSION, "wrong ranking database contract")
        yield db
        db.commit()
    except BaseException:
        db.rollback()
        raise
    finally:
        db.close()


def config(db):
    row = db.execute("SELECT data,digest FROM configuration WHERE id=1").fetchone()
    require(row is not None, "missing series configuration")
    cfg = decoded(*row)
    require(cfg.get("revision") == 1, "unsupported series revision")
    return cfg


def read_raw(path):
    with Path(path).open("rb") as f:
        raw = f.read(MAX_ARCHIVE + 1)
    require(len(raw) <= MAX_ARCHIVE, "archive too large")
    return raw


def project(raw, commit, lock, *, contract=ADAPTIVE):
    p = contract.inspect(raw, approved_commit=commit, approved_lock=lock)
    # Do not pass arbitrary client-controlled scope fields to the board.
    p["machine"] = safe_machine(p["machine"])
    scope = p["cpu_scope"]
    p["cpu_scope"] = {"search_cpu_limit": scope["search_cpu_limit"]}
    return p


def initialize(path, raw, alias, *, commit, lock, expected_digest, contract=ADAPTIVE):
    alias = checked_alias(alias)
    require(sha256(raw).hexdigest() == expected_digest, "reference digest mismatch")
    p = project(raw, commit, lock, contract=contract)
    require(p["expected"] == p["valid"] == contract.expected, f"reference requires all {contract.expected} valid metrics")
    cfg = {"revision": 1, "commit": commit, "lock_sha256": lock,
           "reference_alias": alias, "reference": p}
    data, digest = encoded(cfg)
    with database(path, initialize=True, contract=contract) as db:
        db.execute("INSERT INTO configuration VALUES(1,?,?)", (data, digest))
    return {"series_sha256": digest, "reference_alias": alias,
            "reference_archive_sha256": expected_digest, "official": False}


def read_entry(row):
    alias, archive, received, raw, digest = row
    p = decoded(raw, digest)
    require(p["archive_sha256"] == archive, "stored submission digest mismatch")
    return alias, received, p


def check_submission(db, cfg, alias, p, *, contract=ADAPTIVE):
    require(alias.casefold() != cfg["reference_alias"].casefold(), "reference alias reserved")
    require(p["archive_sha256"] != cfg["reference"]["archive_sha256"], "reference archive reserved")
    require(p["valid"] > 0, "no valid metrics")
    compared = contract.compare(cfg["reference"], p)
    require(any(v is not None for v in compared["indices"].values()), "no comparable metrics")
    row = db.execute("SELECT alias,archive_sha256,received_utc,data,digest FROM submissions WHERE archive_sha256=?",
                     (p["archive_sha256"],)).fetchone()
    if row:
        existing_alias, _, _ = read_entry(row)
        require(existing_alias == alias, "archive already registered under another alias")
        return compared, True
    row = db.execute("SELECT alias,archive_sha256,received_utc,data,digest FROM submissions WHERE alias=? LIMIT 1",
                     (alias,)).fetchone()
    if row:
        existing_alias, _, previous = read_entry(row)
        require(existing_alias == alias and previous["machine"] == p["machine"],
                "alias spelling or machine configuration differs")
    else:
        require(db.execute("SELECT count(DISTINCT alias) FROM submissions").fetchone()[0] < MAX_ALIASES,
                "alias capacity reached")
    require(db.execute("SELECT count(*) FROM submissions").fetchone()[0] < MAX_RECORDS,
            "submission capacity reached")
    return compared, False


def preview(path, raw, alias, *, contract=ADAPTIVE):
    alias = checked_alias(alias)
    with database(path, contract=contract) as db:
        cfg = config(db)
        series = encoded(cfg)[1]
    # Numerical evidence is inspected outside the database transaction.
    p = project(raw, cfg["commit"], cfg["lock_sha256"], contract=contract)
    with database(path, contract=contract) as db:
        cfg = config(db)
        require(encoded(cfg)[1] == series, "series changed during preview")
        scores, duplicate = check_submission(db, cfg, alias, p, contract=contract)
    return {"alias": alias, "projection": p, "comparison": scores,
            "duplicate": duplicate, "series_sha256": series}


def confirm_checked(path, preview_result, *, contract=ADAPTIVE):
    """Internal only: consume a server-generated preview, never a client projection."""
    alias = checked_alias(preview_result["alias"])
    p = preview_result["projection"]
    with database(path, write=True, contract=contract) as db:
        cfg = config(db)
        require(encoded(cfg)[1] == preview_result["series_sha256"], "series changed since preview")
        _, duplicate = check_submission(db, cfg, alias, p, contract=contract)
        if not duplicate:
            data, digest = encoded(p)
            db.execute("INSERT INTO submissions(alias,archive_sha256,received_utc,data,digest) VALUES(?,?,?,?,?)",
                       (alias, p["archive_sha256"], datetime.now(timezone.utc).isoformat(), data, digest))
    return {"added": not duplicate, "alias": alias, "archive_sha256": p["archive_sha256"]}


def board(path, *, contract=ADAPTIVE):
    with database(path, contract=contract) as db:
        cfg = config(db)
        ref = cfg["reference"]
        entries = []
        def entry(alias, received, p, reference=False):
            c = contract.compare(ref, p)
            return {"alias": alias, "reference": reference, "received_utc": received,
                    "machine": p["machine"], "cpu_scope": p["cpu_scope"],
                    "archive_sha256": p["archive_sha256"], "valid": p["valid"],
                    "expected": p["expected"], "metrics": p["metrics"],
                    "indices": c["indices"], "groups": c["groups"]}
        entries.append(entry(cfg["reference_alias"], None, ref, True))
        seen = set()
        for row in db.execute("SELECT alias,archive_sha256,received_utc,data,digest FROM submissions ORDER BY id DESC"):
            alias, received, p = read_entry(row)
            if alias not in seen:
                seen.add(alias)
                entries.append(entry(alias, received, p))
        return {"kind": contract.board_kind, "revision": 1, "official": False,
                "series_sha256": encoded(cfg)[1], "commit": cfg["commit"],
                "lock_sha256": cfg["lock_sha256"], "reference_alias": cfg["reference_alias"],
                "reference_archive_sha256": ref["archive_sha256"],
                "selection": "latest_accepted_run_per_alias", "entries": entries,
                "submission_count": db.execute("SELECT count(*) FROM submissions").fetchone()[0],
                "limitations": ["Self-reported evidence; timing and participant identity are not authenticated.",
                                "Missing metrics are not zero. Group scores require complete coverage.",
                                "No cross-run best-of-metric selection or legacy results."]}
