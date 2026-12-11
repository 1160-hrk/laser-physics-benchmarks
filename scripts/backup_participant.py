"""Private, online participant database snapshot; never overwrite live state."""
import argparse
from datetime import datetime, timezone
from hashlib import file_digest
import json
import os
from pathlib import Path
import shutil
import sqlite3
from tempfile import mkdtemp
from contextlib import closing

from laserbench import participant_ranking_store as store
from laserbench.comparison import require


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream,"sha256").hexdigest()


def sync(path):
    # Windows _commit requires a writable file descriptor.
    with path.open("r+b") as stream:
        os.fsync(stream.fileno())


def sync_dir(path):
    if os.name=="posix":
        fd=os.open(path,os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def verified_board(path):
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)) as db:
        require(db.execute("PRAGMA integrity_check").fetchall()==[("ok",)],
                "snapshot integrity check failed")
    # Revalidate stored digests, series identity and comparisons through the
    # actual participant contract, not the legacy database API.
    return store.board(path)


def create(source,directory,*,series):
    source=Path(source).resolve()
    directory=Path(directory).resolve()
    require(source.is_file() and directory.is_dir(),"existing source and backup directory required")
    if os.name=="posix":
        require(directory.stat().st_mode & 0o077 == 0,"backup directory must be private")
    require(shutil.disk_usage(directory).free >= 2*source.stat().st_size+64*1024**2,
            "insufficient backup space")
    pending=Path(mkdtemp(prefix=".pending-",dir=directory))
    try:
        snapshot=pending/"participant.sqlite3"
        with closing(sqlite3.connect(source.as_uri()+"?mode=ro",uri=True,timeout=10)) as src:
            with closing(sqlite3.connect(snapshot,timeout=10)) as dest:
                src.backup(dest,pages=128,sleep=.05)
                dest.commit()
        board=verified_board(snapshot)
        require(board["series_sha256"]==series,"unexpected participant series")
        manifest={"kind":"participant-backup","revision":1,
                  "created_utc":datetime.now(timezone.utc).isoformat(),
                  "series_sha256":series,"submission_count":board["submission_count"],
                  "database_sha256":digest(snapshot)}
        (pending/"manifest.json").write_text(json.dumps(manifest,indent=2)+"\n",encoding="utf-8")
        for path in (snapshot,pending/"manifest.json"):
            if os.name=="posix":
                path.chmod(0o600)
            sync(path)
        sync_dir(pending)
        final=directory/("backup-"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S-%fZ")+"-"+pending.name.removeprefix(".pending-"))
        require(not final.exists(),"backup generation already exists")
        pending.rename(final)
        sync_dir(directory)
        return final
    finally:
        if pending.exists():
            shutil.rmtree(pending)


def verify(directory,*,series):
    directory=Path(directory)
    manifest=json.loads((directory/"manifest.json").read_text(encoding="utf-8"))
    snapshot=directory/"participant.sqlite3"
    require(manifest["kind"]=="participant-backup" and manifest["revision"]==1
            and manifest["series_sha256"]==series and digest(snapshot)==manifest["database_sha256"],
            "backup manifest mismatch")
    board=verified_board(snapshot)
    require(board["series_sha256"]==series and board["submission_count"]==manifest["submission_count"],
            "backup board mismatch")
    return manifest


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=("create","verify"))
    p.add_argument("--directory",type=Path,required=True)
    p.add_argument("--series",required=True)
    p.add_argument("--db",type=Path)
    a=p.parse_args()
    os.umask(0o077)
    if a.action=="create":
        require(a.db is not None,"source database required")
        path=create(a.db,a.directory,series=a.series)
        print("Verified backup:",path)
        print(json.dumps(verify(path,series=a.series),indent=2))
    else:
        print(json.dumps(verify(a.directory,series=a.series),indent=2))


if __name__=="__main__":
    main()
