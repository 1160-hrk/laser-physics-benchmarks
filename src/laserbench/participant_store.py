"""Managed participant credentials and alias ownership.

Administrator operations are local-only; callers must restrict database filesystem
access. This module has no HTTP listener and makes no network requests.
"""
from datetime import datetime,timezone
from hashlib import sha256
import re
from secrets import token_urlsafe
from uuid import uuid4

from . import ranking_store as store
from .comparison import require
from .leaderboard import HASH, checked_alias, inspect_bundle_bytes

ACCOUNT_ID=re.compile(r"[0-9a-f]{32}")
TOKEN=re.compile(r"[A-Za-z0-9_-]{43}")
MAX_ACCOUNTS=200
MAX_ALIASES=500


def now():
    return datetime.now(timezone.utc).isoformat()


def account_id(value):
    require(isinstance(value,str) and ACCOUNT_ID.fullmatch(value),"invalid participant ID")
    return value


def managed(db):
    require(store.is_managed(db),"not a managed ranking database")
    return store.configuration(db)


def enable(path):
    """One-way conversion of a fresh, empty local ranking store."""
    with store.database(path,write=True) as db:
        store.require_local(db)
        store.configuration(db)
        require(db.execute("SELECT count(*) FROM submissions").fetchone()[0]==0,
                "managed mode requires an empty submission history")
        db.execute("""CREATE TABLE participants(
            participant_id TEXT PRIMARY KEY,
            credential_sha256 TEXT NOT NULL UNIQUE,
            active INTEGER NOT NULL CHECK(active IN (0,1)),
            created_utc TEXT NOT NULL)""")
        db.execute("""CREATE TABLE machine_owners(
            alias TEXT PRIMARY KEY COLLATE NOCASE,
            participant_id TEXT NOT NULL REFERENCES participants(participant_id))""")
        # Enforce ownership existence even if another code path inserts a run.
        db.execute("""CREATE TRIGGER require_owned_submission BEFORE INSERT ON submissions
            WHEN NOT EXISTS (SELECT 1 FROM machine_owners
                WHERE alias=NEW.alias COLLATE BINARY)
            BEGIN SELECT RAISE(ABORT,'unassigned machine alias'); END""")
        db.execute(f"PRAGMA user_version={store.MANAGED_DB_VERSION}")
    return {"managed":True}


def token_hash(token):
    require(isinstance(token,str) and TOKEN.fullmatch(token),"invalid credential")
    return sha256(token.encode("ascii")).hexdigest()


def issue(path):
    """Create an opaque participant ID and one high-entropy bearer credential."""
    token=token_urlsafe(32)
    ident=uuid4().hex
    with store.database(path,write=True) as db:
        managed(db)
        require(db.execute("SELECT count(*) FROM participants").fetchone()[0]<MAX_ACCOUNTS,
                "participant capacity reached")
        db.execute("INSERT INTO participants VALUES(?,?,1,?)",(ident,token_hash(token),now()))
    # Plaintext is returned only upon issue or rotation, never persisted.
    return {"participant_id":ident,"credential":token}


def rotate(path,ident):
    ident=account_id(ident)
    token=token_urlsafe(32)
    with store.database(path,write=True) as db:
        managed(db)
        cur=db.execute("UPDATE participants SET credential_sha256=? WHERE participant_id=? AND active=1",
                       (token_hash(token),ident))
        require(cur.rowcount==1,"unknown or revoked participant")
    return {"participant_id":ident,"credential":token}


def revoke(path,ident):
    ident=account_id(ident)
    with store.database(path,write=True) as db:
        managed(db)
        cur=db.execute("UPDATE participants SET active=0 WHERE participant_id=? AND active=1",(ident,))
        require(cur.rowcount==1,"unknown or revoked participant")
    return {"revoked":True,"participant_id":ident}


def assign(path,ident,alias):
    ident=account_id(ident)
    alias=checked_alias(alias)
    with store.database(path,write=True) as db:
        cfg=managed(db)
        require(alias.casefold()!=cfg["reference"]["alias"].casefold(),"reference alias is reserved")
        require(db.execute("SELECT 1 FROM participants WHERE participant_id=? AND active=1",
                           (ident,)).fetchone() is not None,"unknown or revoked participant")
        old=db.execute("SELECT alias,participant_id FROM machine_owners WHERE alias=?",(alias,)).fetchone()
        if old is not None:
            require(old==(alias,ident),"machine alias already assigned")
            return {"assigned":False,"alias":alias}
        require(db.execute("SELECT count(*) FROM machine_owners").fetchone()[0]<MAX_ALIASES,
                "machine alias capacity reached")
        db.execute("INSERT INTO machine_owners VALUES(?,?)",(alias,ident))
    return {"assigned":True,"alias":alias}


def accounts(path):
    """Administrator-only listing. Never include credential hashes."""
    with store.database(path) as db:
        managed(db)
        return [{"participant_id":ident,"active":bool(active),"created_utc":created,
                 "aliases":[r[0] for r in db.execute(
                     "SELECT alias FROM machine_owners WHERE participant_id=? ORDER BY alias",(ident,))]}
                for ident,active,created in db.execute(
                    "SELECT participant_id,active,created_utc FROM participants ORDER BY created_utc,participant_id")]


def authenticate(db,credential):
    hashed=token_hash(credential)
    row=db.execute("SELECT participant_id FROM participants WHERE credential_sha256=? AND active=1",
                   (hashed,)).fetchone()
    require(row is not None,"invalid credential")
    return row[0]


def owned(db,ident,alias):
    alias=checked_alias(alias)
    row=db.execute("SELECT alias,participant_id FROM machine_owners WHERE alias=?",(alias,)).fetchone()
    require(row==(alias,ident),"machine alias is not assigned to this participant")
    return alias


def aliases(path,credential):
    with store.database(path) as db:
        managed(db)
        ident=authenticate(db,credential)
        return [r[0] for r in db.execute(
            "SELECT alias FROM machine_owners WHERE participant_id=? ORDER BY alias",(ident,))]


def preview(path,credential,raw,alias):
    # Authentication precedes archive inspection. No database writes.
    with store.database(path) as db:
        cfg=managed(db)
        ident=authenticate(db,credential)
        owned(db,ident,alias)
        item=inspect_bundle_bytes(raw,alias)
        return store.preview_checked(db,cfg,item)


def submit(path,credential,raw,alias,*,expected_digest,expected_reference,expected_series,consent):
    require(consent is True,"explicit consent required")
    # Bound expensive parsing to an authenticated alias; recheck in write transaction.
    with store.database(path) as db:
        managed(db)
        ident=authenticate(db,credential)
        owned(db,ident,alias)
    item=inspect_bundle_bytes(raw,alias)
    require(item["bundle_sha256"]==expected_digest,"preview bundle changed")
    with store.database(path,write=True) as db:
        cfg=managed(db)
        ident=authenticate(db,credential)
        owned(db,ident,alias)
        return store.insert_checked(db,cfg,item,(expected_reference,expected_series))


def history(path,credential,alias):
    with store.database(path) as db:
        cfg=managed(db)
        ident=authenticate(db,credential)
        owned(db,ident,alias)
        return [r for _,r in store.scored_history(db,cfg,alias)]


def remove(path,credential,bundle_sha256):
    require(isinstance(bundle_sha256,str) and HASH.fullmatch(bundle_sha256),
            "specify full lowercase bundle SHA-256")
    with store.database(path,write=True) as db:
        managed(db)
        ident=authenticate(db,credential)
        # Do not distinguish another participant's digest from an unknown one.
        cur=db.execute("""DELETE FROM submissions WHERE bundle_sha256=? AND alias IN
            (SELECT alias FROM machine_owners WHERE participant_id=?)""",(bundle_sha256,ident))
        require(cur.rowcount==1,"submission not found or not owned")
    return {"removed":True,"bundle_sha256":bundle_sha256}


def admin_remove(path,bundle_sha256):
    """Trusted local administrator may remove a submission even after revocation."""
    require(isinstance(bundle_sha256,str) and HASH.fullmatch(bundle_sha256),
            "specify full lowercase bundle SHA-256")
    with store.database(path,write=True) as db:
        managed(db)
        cur=db.execute("DELETE FROM submissions WHERE bundle_sha256=?",(bundle_sha256,))
        require(cur.rowcount==1,"unknown submission digest")
    return {"removed":True,"bundle_sha256":bundle_sha256}
