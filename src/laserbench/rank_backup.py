"""Trusted administrator-only SQLite snapshot and recovery operations.

Never replace a live database. Backup files contain private participant metadata
and credential hashes; they are not public ranking exports.
"""
from contextlib import closing
from hashlib import sha256
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from time import monotonic

from . import ranking_store as store, participant_store as members
from .comparison import require
from .leaderboard import HASH, checked_alias, score

MAX_BYTES=64*1024*1024


def file_hash(path):
    h=sha256()
    total=0
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b""):
            total+=len(chunk)
            require(total<=MAX_BYTES,"snapshot exceeds size limit")
            h.update(chunk)
    return h.hexdigest()


def verify(path):
    """Verify a trusted standalone snapshot against the current ranking contract."""
    path=Path(path)
    require(path.is_file() and 0<path.stat().st_size<=MAX_BYTES,"invalid snapshot size")
    require(not any(Path(str(path)+suffix).exists() for suffix in ("-wal","-shm","-journal")),
            "snapshot must be standalone; unexpected SQLite sidecar")
    with store.database(path) as db:
        require(db.execute("PRAGMA integrity_check").fetchall()==[("ok",)],
                "SQLite integrity check failed")
        require(not db.execute("PRAGMA foreign_key_check").fetchall(),"foreign key check failed")
        cfg=store.configuration(db)
        ref=cfg["reference"]
        score(ref,ref,store.approved(cfg))
        rows=store.scored_history(db,cfg)
        require(len(rows)<=store.MAX_RECORDS,"submission capacity exceeded")
        managed=store.is_managed(db)
        count=owners=0
        if managed:
            accounts=db.execute("SELECT participant_id,credential_sha256,active FROM participants").fetchall()
            count=len(accounts)
            require(count<=members.MAX_ACCOUNTS,"participant capacity exceeded")
            for ident,digest,active in accounts:
                members.account_id(ident)
                require(isinstance(digest,str) and HASH.fullmatch(digest) and active in (0,1),
                        "invalid participant record")
            ownership=db.execute("SELECT alias,participant_id FROM machine_owners").fetchall()
            owners=len(ownership)
            require(owners<=members.MAX_ALIASES,"alias capacity exceeded")
            owner_aliases=set()
            for alias,ident in ownership:
                checked_alias(alias)
                require(alias.casefold()!=ref["alias"].casefold(),"reserved alias assigned")
                members.account_id(ident)
                owner_aliases.add(alias)
            require(all(row["alias"] in owner_aliases for _,row in rows),"unowned submission")
            require(db.execute("SELECT 1 FROM sqlite_master WHERE type='trigger' AND name='require_owned_submission'").fetchone() is not None,
                    "missing ownership trigger")
        return {"managed":managed,"submissions":len(rows),"participants":count,
                "assigned_aliases":owners,"reference_bundle_sha256":ref["bundle_sha256"],
                "series_sha256":cfg["series_sha256"],"contract_sha256":cfg["contract_sha256"]}


def destination(path):
    # Parent must be an existing private directory. Do not follow a destination
    # symlink or silently replace a file.
    path=Path(path).absolute()
    require(path.parent.is_dir(),"destination directory must already exist")
    require(not os.path.lexists(path),"destination already exists")
    require(not any(os.path.lexists(str(path)+s) for s in ("-wal","-shm","-journal")),
            "destination has SQLite sidecars")
    return path


def publish(temp,target):
    # Hard-link only after full verification; same-filesystem, atomic no-clobber.
    # Unsupported filesystems fail rather than using an overwrite fallback.
    with temp.open("r+b") as stream:
        os.fsync(stream.fileno())
    os.link(temp,target)


def backup(source,target):
    target=destination(target)
    source=Path(source).resolve()
    require(source.is_file(),"source database does not exist")
    with TemporaryDirectory(prefix=".ranking-backup-",dir=target.parent) as directory:
        temp=Path(directory)/"snapshot.sqlite3"
        fd=os.open(temp,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
        os.close(fd)
        with closing(sqlite3.connect(source.as_uri()+"?mode=ro",uri=True,timeout=5)) as src, closing(sqlite3.connect(temp,timeout=5)) as dst:
            src.execute("PRAGMA trusted_schema=OFF")
            page_size=src.execute("PRAGMA page_size").fetchone()[0]
            deadline=monotonic()+30
            def progress(status,remaining,total):
                require(monotonic()<=deadline,"backup deadline exceeded")
                require(total*page_size<=MAX_BYTES,
                        "database exceeds snapshot size limit")
            src.backup(dst,pages=128,progress=progress,sleep=0.05)
            dst.execute("PRAGMA journal_mode=DELETE")
        summary=verify(temp)
        digest=file_hash(temp)
        publish(temp,target)
    return {**summary,"sha256":digest}


def restore(snapshot,target,expected_sha256):
    require(isinstance(expected_sha256,str) and HASH.fullmatch(expected_sha256),
            "pin the full trusted snapshot SHA-256")
    target=destination(target)
    snapshot=Path(snapshot)
    require(snapshot.is_file() and not any(Path(str(snapshot)+s).exists()
                    for s in ("-wal","-shm","-journal")),"expected standalone backup")
    with TemporaryDirectory(prefix=".ranking-restore-",dir=target.parent) as directory:
        temp=Path(directory)/"snapshot.sqlite3"
        fd=os.open(temp,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
        total=0
        h=sha256()
        with os.fdopen(fd,"wb") as out,snapshot.open("rb") as inp:
            for chunk in iter(lambda:inp.read(1024*1024),b""):
                total+=len(chunk)
                require(total<=MAX_BYTES,"snapshot exceeds size limit")
                h.update(chunk)
                out.write(chunk)
            out.flush()
            os.fsync(out.fileno())
        require(h.hexdigest()==expected_sha256,"snapshot digest mismatch")
        summary=verify(temp)
        require(file_hash(temp)==expected_sha256,"verified snapshot bytes changed")
        publish(temp,target)
    return {**summary,"sha256":expected_sha256}
