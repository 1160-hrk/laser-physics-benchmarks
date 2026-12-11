"""Offline consistency audit of fresh participant calibration evidence (no extraction)."""
import argparse
from hashlib import sha256
from pathlib import Path
import re
from zipfile import BadZipFile, ZipFile, ZIP_STORED, ZIP_DEFLATED

from calibrate_participant import (KEYS, PROTOCOL, BUDGET, summarize,
                                   review_repeatability, compare_projection)
from laserbench.adaptive_validation import (COMMIT, HASH, MAX_ARCHIVE, MAX_MEMBER,
    MAX_EXPANDED, MAX_MEMBERS, parse_json, read_archive)
from laserbench.comparison import positive, require
from laserbench.participant_validation import NAME, inspect

# Three runs, each with a bounded inner archive plus raw and HTML evidence.
OUTER_LIMIT=3*(MAX_ARCHIVE+MAX_EXPANDED+8*MAX_MEMBER)
OUTER_MEMBERS=3*(MAX_MEMBERS+8)+1
PREFIX=re.compile(r"run-0[123]/(.+)")


def digest_file(path):
    h=sha256()
    total=0
    with Path(path).open("rb") as f:
        while chunk:=f.read(1024*1024):
            total+=len(chunk)
            require(total<=OUTER_LIMIT,"calibration archive exceeds compressed limit")
            h.update(chunk)
    return h.hexdigest()


def allowed(name):
    if name=="calibration.json":
        return True
    match=PREFIX.fullmatch(name)
    if not match:
        return False
    item=match.group(1)
    return item in ("participant-pilot.json","participant-projection.json",
                    "participant-submission.zip","startup.json","results.html") or (
                        item!="manifest.json" and NAME.fullmatch(item) is not None)


def audit(path, *, commit, lock, digest):
    require(isinstance(commit,str) and COMMIT.fullmatch(commit)
            and isinstance(lock,str) and HASH.fullmatch(lock)
            and isinstance(digest,str) and HASH.fullmatch(digest),"explicit approved digests required")
    require(digest_file(path)==digest,"calibration archive digest mismatch")
    with ZipFile(path) as z:
        infos=z.infolist()
        names=[i.filename for i in infos]
        require(1<=len(names)<=OUTER_MEMBERS and len(names)==len(set(names))
                and "calibration.json" in names and all(allowed(n) for n in names),
                "invalid calibration member list")
        require(all(not i.is_dir() and not i.flag_bits&1
                    and i.compress_type in (ZIP_STORED,ZIP_DEFLATED)
                    and 0<i.file_size<=(MAX_ARCHIVE if i.filename.endswith(".zip") else MAX_MEMBER)
                    for i in infos)
                and sum(i.file_size for i in infos)<=OUTER_LIMIT,"calibration expanded/member limit")
        def read(name):
            info=z.getinfo(name)
            with z.open(info) as f:
                raw=f.read(info.file_size+1)
            require(len(raw)==info.file_size,"calibration member size mismatch")
            return raw
        c=parse_json(read("calibration.json"))
        require(c.get("kind")=="participant-hardware-calibration" and c.get("revision")==3
                and c.get("protocol")==PROTOCOL and c.get("scored") is False
                and c.get("reference_selected") is False
                and c.get("commit")==commit and c.get("lock_sha256")==lock
                and c.get("target_wall_s")==BUDGET
                and c.get("state") in ("complete","partial","interrupted"),"calibration contract mismatch")
        count=c["requested_runs"]
        runs=c["runs"]
        require(type(count) is int and 1<=count<=3 and isinstance(runs,list)
                and 1<=len(runs)<=count and (c["state"]=="interrupted" or len(runs)==count),
                "calibration repetition count")
        reports=[]
        audited=[]
        for index,entry in enumerate(runs,1):
            name=f"run-{index:02d}"
            prefix=name+"/"
            require(entry["run"]==index and entry["directory"]==name,"run identity mismatch")
            local=parse_json(read(prefix+"participant-pilot.json"))
            require(local.get("protocol")==PROTOCOL and local.get("expected")==len(KEYS)
                    and entry.get("state")==local.get("state")
                    and entry.get("valid")==local.get("valid")
                    and entry.get("expected")==len(KEYS)
                    and entry.get("reported_wall_s")==local.get("wall_s")
                    and positive(entry.get("wall_s"))
                    and entry.get("within_target") is (entry["wall_s"]<=BUDGET)
                    and entry.get("environment_unchanged") is (local.get("environment_unchanged") is True),
                    "run summary mismatch")
            status=entry.get("replay_state")
            require(status in ("verified","rejected","unavailable"),"unknown replay status")
            if status=="verified":
                raw=read(prefix+"participant-submission.zip")
                projection=inspect(raw,approved_commit=commit,approved_lock=lock)
                manifest,_=read_archive(raw,name_pattern=NAME)
                hashes=manifest.pop("files")
                require(manifest==local,"inner and outer pilot manifests differ")
                for member,h in hashes.items():
                    require(sha256(read(prefix+member)).hexdigest()==h,"inner and outer raw trial differs")
                require(projection["archive_sha256"]==entry.get("archive_sha256")
                        and projection==parse_json(read(prefix+"participant-projection.json")),
                        "saved projection or archive digest mismatch")
                compare_projection(local,projection)
                reports.append(local)
            else:
                reports.append({**local,"state":"replay_unverified"})
            audited.append({"run":index,"replay_state":status,"wall_s":entry["wall_s"],
                            "valid":entry["valid"] if status=="verified" else 0})
        require(all(n=="calibration.json" or int(n[4:6])<=len(runs) for n in names),
                "unlisted run evidence")
        metrics=summarize(reports)
        review=review_repeatability(metrics,count)
        require(c.get("metrics")==metrics and c.get("repeatability_review")==review,
                "stored calibration summary differs from replay")
        complete=len(runs)==count and all(e["state"]=="complete" and e["within_target"]
                    and e["valid"]==e["expected"] and e["environment_unchanged"]
                    and e["replay_state"]=="verified" for e in runs)
        require(c["state"]=="interrupted" or (c["state"]=="complete")==complete,
                "calibration completion mismatch")
    return {"kind":"participant-calibration-offline-audit","revision":1,"protocol":PROTOCOL,
            "commit":commit,"lock_sha256":lock,"calibration_sha256":digest,
            "runs":audited,"metrics":metrics,"repeatability_review":review,
            "complete":complete and c["state"]=="complete","release_approved":False,
            "reference_selected":False}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive",type=Path)
    p.add_argument("--commit",required=True)
    p.add_argument("--lock-sha256",required=True)
    p.add_argument("--sha256",required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args(argv)
    try:
        result=audit(a.archive,commit=a.commit,lock=a.lock_sha256,digest=a.sha256)
        import json
        with a.output.open("x",encoding="utf-8") as f:
            json.dump(result,f,indent=2,allow_nan=False)
            f.write("\n")
    except (OSError,ValueError,KeyError,TypeError,IndexError,BadZipFile) as exc:
        p.error(str(exc))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
