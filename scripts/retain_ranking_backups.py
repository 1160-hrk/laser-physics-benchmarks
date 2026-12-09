"""Private, verified retained backup generations for Linux staging.

No automatic deletion, restoration, upload or service installation.
"""
import argparse
from contextlib import contextmanager
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys
from tempfile import TemporaryDirectory
from uuid import uuid4

from check_staging import private_dir,owned_file,MIN_FREE
from laserbench import rank_backup
from laserbench.comparison import require
from laserbench.leaderboard import HASH

GEN=re.compile(r"snapshot-[0-9]{8}T[0-9]{12}Z-[0-9a-f]{16}")
MAX_GENERATIONS=32
DEFAULT_KEEP=14
MAX_MANIFEST=8192


def sync_dir(path):
    fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


@contextmanager
def locked(root,uid):
    import fcntl
    require(uid!=0,"unprivileged staging account required")
    private_dir(root,uid)
    lock=root/".generation.lock"
    fd=os.open(lock,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    try:
        s=os.fstat(fd)
        require(stat.S_ISREG(s.st_mode) and s.st_uid==uid and s.st_nlink==1
                and not s.st_mode&0o077,"unsafe generation lock")
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


def inventory(root,uid,keep):
    require(type(keep) is int and 1<=keep<=MAX_GENERATIONS,"invalid retention target")
    rows=[]
    paths=sorted(root.iterdir(),key=lambda p:p.name)
    require(len(paths)<=MAX_GENERATIONS+1,"generation count limit or unexpected files")
    for p in paths:
        if p.name==".generation.lock":
            continue
        require(GEN.fullmatch(p.name) is not None,"unexpected generation entry")
        private_dir(p,uid)
        require({q.name for q in p.iterdir()}=={"snapshot.sqlite3","manifest.json"},
                "incomplete generation or unexpected files")
        db,manifest=p/"snapshot.sqlite3",p/"manifest.json"
        owned_file(db,uid)
        info=owned_file(manifest,uid)
        require(info.st_size<=MAX_MANIFEST,"oversized manifest")
        data=json.loads(manifest.read_text(encoding="utf-8"))
        require(isinstance(data,dict) and set(data)=={"schema_version","generation","sha256","summary"}
                and type(data["schema_version"]) is int and data["schema_version"]==1
                and data["generation"]==p.name and isinstance(data["sha256"],str)
                and HASH.fullmatch(data["sha256"]),"invalid generation manifest")
        require(rank_backup.file_hash(db)==data["sha256"],"snapshot digest mismatch")
        summary=rank_backup.verify(db)
        require(summary==data["summary"] and summary["managed"] is True,
                "snapshot summary mismatch")
        rows.append({"generation":p.name,"sha256":data["sha256"],"bytes":db.stat().st_size,
                     "summary":summary})
    # No mixing of different reference/series contracts in one collection.
    require(len({(r["summary"]["reference_bundle_sha256"],r["summary"]["series_sha256"],
                  r["summary"]["contract_sha256"]) for r in rows})<=1,
            "mixed ranking contracts in generation directory")
    return {"schema_version":1,"kind":"retained-ranking-backups",
            "generations":rows,"count":len(rows),"keep_target":keep,
            "older_than_keep_target":[r["generation"] for r in rows[:-keep]],
            "total_snapshot_bytes":sum(r["bytes"] for r in rows),
            "capacity_remaining":MAX_GENERATIONS-len(rows),"automatically_deleted":0,
            "official":False}


def create(source,root,uid,keep=DEFAULT_KEEP):
    private_dir(source.parent,uid)
    owned_file(source,uid)
    require(source.parent!=root and root not in source.parents,
            "live database must be outside the generation directory")
    with locked(root,uid):
        before=inventory(root,uid,keep)
        require(before["count"]<MAX_GENERATIONS,"generation limit reached; review retention")
        require(shutil.disk_usage(root).free>=MIN_FREE+rank_backup.MAX_BYTES,
                "insufficient backup filesystem free space")
        name="snapshot-"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")+"-"+uuid4().hex[:16]
        target=root/name
        require(not os.path.lexists(target),"generation already exists")
        with TemporaryDirectory(prefix=".pending-",dir=root) as d:
            pending=Path(d)
            result=rank_backup.backup(source,pending/"snapshot.sqlite3")
            require(result["managed"] is True,"managed database required")
            digest=result.pop("sha256")
            if before["generations"]:
                prev=before["generations"][-1]["summary"]
                require(all(result[k]==prev[k] for k in ("reference_bundle_sha256","series_sha256",
                                                         "contract_sha256")),"ranking contract changed")
            manifest={"schema_version":1,"generation":name,"sha256":digest,"summary":result}
            fd=os.open(pending/"manifest.json",os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
            with os.fdopen(fd,"w",encoding="utf-8") as stream:
                json.dump(manifest,stream,indent=2,allow_nan=False)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            sync_dir(pending)
            # Only cooperating writers under the private directory lock.
            # A complete generation becomes visible in one rename.
            os.rename(pending,target)
            sync_dir(root)
        report=inventory(root,uid,keep)
        return {**report,"created_generation":name}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("operation",choices=("create","inventory"))
    p.add_argument("--directory",type=Path,required=True)
    p.add_argument("--keep-target",type=int,default=DEFAULT_KEEP)
    args=p.parse_args()
    if sys.platform!="linux":
        print("Linux staging account required",file=sys.stderr)
        return 2
    try:
        uid=os.geteuid()
        if args.operation=="create":
            report=create(Path(os.environ["LASERBENCH_RANKING_DB"]),args.directory,uid,args.keep_target)
        else:
            with locked(args.directory,uid):
                report=inventory(args.directory,uid,args.keep_target)
        # The manifest and inventory contain only generation IDs, hashes and
        # counts, not paths, account IDs, secrets or raw benchmark records.
        print(json.dumps(report,indent=2,allow_nan=False))
        return 0
    except Exception:
        print("Backup generation check failed; inspect private files locally. No automatic deletion.",
              file=sys.stderr)
        return 2


if __name__=="__main__":
    raise SystemExit(main())
