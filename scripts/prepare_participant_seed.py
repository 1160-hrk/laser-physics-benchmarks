"""Prepare an isolated participant reference DB from a trusted private seed ZIP.

No network, service startup, automatic registration, or legacy DB migration.
The operator must verify the seed digest independently before invocation.
"""
import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from zipfile import BadZipFile, ZipFile, ZIP_DEFLATED, ZIP_STORED

from laserbench.adaptive_validation import COMMIT, HASH, MAX_ARCHIVE, parse_json
from laserbench.comparison import require
from laserbench import participant_ranking_store as store

FILES=("reference.zip","windows-candidate.zip","seed.json")
MAX_SEED=2*MAX_ARCHIVE+65536


def read_seed(path, digest):
    require(isinstance(digest,str) and HASH.fullmatch(digest),"trusted seed digest required")
    with Path(path).open("rb") as f:
        raw=f.read(MAX_SEED+1)
    require(0<len(raw)<=MAX_SEED and sha256(raw).hexdigest()==digest,"seed digest or size mismatch")
    with ZipFile(BytesIO(raw)) as z:
        infos=z.infolist()
        require(len(infos)==len(FILES) and {i.filename for i in infos}==set(FILES),
                "unexpected seed members")
        require(all(not i.is_dir() and not i.flag_bits&1
                    and i.compress_type in (ZIP_DEFLATED,ZIP_STORED)
                    and 0<i.file_size<=(65536 if i.filename=="seed.json" else MAX_ARCHIVE)
                    for i in infos),"seed member limit")
        data={i.filename:z.read(i) for i in infos}
    m=parse_json(data.pop("seed.json"))
    require(m.get("kind")=="private-participant-v3-seed" and m.get("revision")==1
            and m.get("reference_initialized") is False
            and isinstance(m.get("measurement_commit"),str) and COMMIT.fullmatch(m["measurement_commit"])
            and isinstance(m.get("lock_sha256"),str) and HASH.fullmatch(m["lock_sha256"]),
            "seed identity mismatch")
    rows=m["archives"]
    require(isinstance(rows,list) and len(rows)==2 and
            [row["file"] for row in rows]==list(FILES[:2]),"seed archive list")
    for row in rows:
        require(sha256(data[row["file"]]).hexdigest()==row["sha256"]
                and row["metric_count"]==12,"seed archive digest or coverage mismatch")
    require(rows[0]["sha256"]!=rows[1]["sha256"],"reference and candidate must differ")
    return m,data


def prepare(seed, digest, output, *, commit, lock,
            reference_alias="Reference", candidate_alias="Windows desktop"):
    m,data=read_seed(seed,digest)
    require(m["measurement_commit"]==commit and m["lock_sha256"]==lock,
            "seed differs from approved measurement identity")
    projected={}
    for row in m["archives"]:
        name=row["file"]
        p=store.project(data[name],commit,lock)
        require(p["archive_sha256"]==row["sha256"] and p["valid"]==p["expected"]==12,
                "seed archive fails full independent replay")
        require(p["machine"]["system"]==row["platform"],"seed platform mismatch")
        projected[name]=p
    # A new private directory is mandatory. Never open or overwrite an existing DB.
    output=Path(output)
    output.mkdir(mode=0o700,parents=False,exist_ok=False)
    for name,raw in data.items():
        with (output/name).open("xb") as f:
            f.write(raw)
    db=output/"participant.sqlite3"
    series=store.initialize(db,data["reference.zip"],reference_alias,commit=commit,
                            lock=lock,expected_digest=projected["reference.zip"]["archive_sha256"])
    preview=store.preview(db,data["windows-candidate.zip"],candidate_alias)
    require(preview["projection"]==projected["windows-candidate.zip"],"candidate replay mismatch")
    board=store.board(db)
    require(board["submission_count"]==0 and len(board["entries"])==1
            and board["series_sha256"]==series["series_sha256"],"unexpected initialized board")
    report={"kind":"private-participant-seed-preparation","revision":1,
            "seed_sha256":digest,"measurement_commit":commit,"lock_sha256":lock,
            "series":series,"reference_initialized":True,"candidate_registered":False,
            "candidate_comparison":preview["comparison"],"candidate_alias":candidate_alias,
            "candidate_archive_sha256":projected["windows-candidate.zip"]["archive_sha256"],
            "official":False}
    for name,obj in (("preparation.json",report),("board.json",board)):
        with (output/name).open("x",encoding="utf-8") as f:
            json.dump(obj,f,indent=2,allow_nan=False)
            f.write("\n")
    return report


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("seed",type=Path)
    p.add_argument("--sha256",required=True)
    p.add_argument("--commit",required=True)
    p.add_argument("--lock-sha256",required=True)
    p.add_argument("--output-dir",type=Path,required=True)
    p.add_argument("--reference-alias",default="Reference")
    p.add_argument("--candidate-alias",default="Windows desktop")
    a=p.parse_args(argv)
    try:
        result=prepare(a.seed,a.sha256,a.output_dir,commit=a.commit,lock=a.lock_sha256,
                       reference_alias=a.reference_alias,candidate_alias=a.candidate_alias)
    except (OSError,ValueError,TypeError,KeyError,IndexError,BadZipFile) as exc:
        p.error(str(exc))
    print("Prepared isolated reference database; candidate not registered.")
    print("Series SHA-256:",result["series"]["series_sha256"])
    return 0


if __name__=="__main__":
    raise SystemExit(main())
