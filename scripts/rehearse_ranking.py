"""Exercise ranking intake, loopback HTTP, authorization and recovery without rerunning measurements."""
import argparse
from contextlib import contextmanager
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from zipfile import ZipFile, ZIP_DEFLATED, ZIP_STORED, BadZipFile
import zlib

from laserbench import ranking_store as store, participant_store as members, rank_backup
from laserbench.comparison import require, parse_result
from laserbench.leaderboard import (FILES, REQUIRED, HASH, MAX_ZIP, MAX_MEMBER, MAX_EXPANDED,
                                    inspect_bundle_bytes, score)
from laserbench.managed_api import create_server
from laserbench.managed_client import Client

DIAGNOSTICS={"extended-NL02-r2.json","endurance-monitor-v2.json"}


def prepare(path,expected,allow_wrapper=False):
    """Pin source bytes; optional diagnostic wrapper conversion preserves member bytes exactly."""
    require(isinstance(expected,str) and HASH.fullmatch(expected),"pin full source SHA-256")
    with Path(path).open("rb") as f:
        raw=f.read(MAX_ZIP+1)
    require(0<len(raw)<=MAX_ZIP and sha256(raw).hexdigest()==expected,"source size or digest mismatch")
    with ZipFile(BytesIO(raw)) as source:
        infos=source.infolist()
        names=[i.filename for i in infos]
        require(len(names)==len(set(names)) and {"manifest.json"}|REQUIRED<=set(names),
                "missing or duplicate members")
        extras=set(names)-(FILES|{"manifest.json"})
        require(not extras or (allow_wrapper and extras<=DIAGNOSTICS),
                "unexpected wrapper members; use original benchmark.zip")
        require(all(not i.is_dir() and not i.flag_bits&1 and
                    i.compress_type in (ZIP_STORED,ZIP_DEFLATED) and 0<i.file_size<=MAX_MEMBER
                    for i in infos) and sum(i.file_size for i in infos)<=MAX_EXPANDED,
                "unsupported or oversized archive")
        if not extras:
            return raw,{"source_sha256":expected,"input_sha256":expected,"omitted_diagnostics":[]}
        selected={}
        for name in sorted(set(names)-extras):
            with source.open(name) as f:
                selected[name]=f.read(MAX_MEMBER+1)
            require(len(selected[name])==source.getinfo(name).file_size,"member size mismatch")
        manifest,_=parse_result(selected["manifest.json"])
        require(isinstance(manifest.get("files"),dict) and
                set(manifest["files"])==set(selected)-{"manifest.json"},"manifest file list mismatch")
        for name,digest in manifest["files"].items():
            require(sha256(selected[name]).hexdigest()==digest,"manifest digest mismatch")
        # Fixed ZIP metadata makes the derivative digest reproducible with the same ZIP implementation.
        from zipfile import ZipInfo
        out=BytesIO()
        with ZipFile(out,"w",compression=ZIP_STORED) as z:
            for name,data in selected.items():
                z.writestr(ZipInfo(name),data)
        raw=out.getvalue()
    require(len(raw)<=MAX_ZIP,"derived ZIP exceeds limit")
    return raw,{"source_sha256":expected,"input_sha256":sha256(raw).hexdigest(),
                "omitted_diagnostics":sorted(extras)}


@contextmanager
def running(db):
    with create_server(db,0) as server:
        thread=Thread(target=server.serve_forever,kwargs={"poll_interval":0.05},daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            thread.join(timeout=5)
            require(not thread.is_alive(),"test listener did not stop")


def rejects(operation):
    try:
        operation()
    except ValueError:
        return
    raise ValueError("expected operation rejection")


def rehearse(reference,reference_sha256,candidate,candidate_sha256,allow_wrapper=False):
    ref_raw,ref_source=prepare(reference,reference_sha256,allow_wrapper)
    raw,source=prepare(candidate,candidate_sha256,allow_wrapper)
    ref=inspect_bundle_bytes(ref_raw,"Reference")
    item=inspect_bundle_bytes(raw,"Candidate")
    expected=score(ref,item)
    require(ref["bundle_sha256"]!=item["bundle_sha256"],"use distinct measurement bundles")
    # Always disposable data; never use a live database or existing participant credentials.
    with TemporaryDirectory(prefix="laserbench-rehearsal-") as d:
        root=Path(d)
        ref_path=root/"reference.zip"
        ref_path.write_bytes(ref_raw)
        db=root/"rank.sqlite3"
        store.initialize(db,ref_path,ref["bundle_sha256"],"Reference")
        members.enable(db)
        a,b=members.issue(db),members.issue(db)
        members.assign(db,a["participant_id"],"Candidate")
        members.assign(db,b["participant_id"],"Unrelated")
        with running(db) as base:
            ca,cb=Client(base,a["credential"]),Client(base,b["credential"])
            require(ca.aliases()=={"aliases":["Candidate"]},"alias mismatch")
            rejects(lambda:cb.preview(raw,"Candidate"))
            p=ca.preview(raw,"Candidate")
            require(p["projection"]==item and p["core_index"]==expected["core_index"]
                    and p["auto_index"]==expected["auto_index"],"preview mismatch")
            require(ca.board()["submission_count"]==0,"preview wrote a record")
            rejects(lambda:cb.confirm(p["ticket"]))
            require(ca.confirm(p["ticket"])["added"],"registration failed")
            rejects(lambda:ca.confirm(p["ticket"]))
            rejects(lambda:cb.remove(item["bundle_sha256"]))
            rejects(lambda:cb.history("Candidate"))
            board=ca.board()
            require(board==store.board(db) and board==cb.board(),"board mismatch")
            require(board["submission_count"]==1 and not board["official"],"unexpected board")
            row=next(r for r in board["entries"] if r["alias"]=="Candidate")
            require(all(row[k]==expected[k] for k in ("core_index","auto_index","category_indices","case_indices")),
                    "registered score mismatch")
            require(len(ca.history("Candidate")["history"])==1,"history mismatch")
            snapshot=root/"snapshot.sqlite3"
            restored=root/"restored.sqlite3"
            backup=rank_backup.backup(db,snapshot)
            rank_backup.restore(snapshot,restored,backup["sha256"])
            require(store.board(restored)==board,"restored board differs")
            require(members.aliases(restored,a["credential"])==["Candidate"],"restored ownership differs")
            require(ca.remove(item["bundle_sha256"])["removed"],"owned deletion failed")
            require(ca.board()["submission_count"]==0 and store.board(restored)["submission_count"]==1,
                    "restore isolation failed")
            p=ca.preview(raw,"Candidate")
            members.revoke(db,a["participant_id"])
            rejects(lambda:ca.confirm(p["ticket"]))
            require(store.board(db)["submission_count"]==0,"revoked commit wrote a record")
    return {"kind":"ranking-integration-rehearsal","schema_version":1,"official":False,
            "reference":ref_source,"candidate":source,"measurement_commit":ref["commit"],
            "lock_sha256":ref["lock_sha256"],"core_index":expected["core_index"],
            "category_indices":expected["category_indices"],"auto_index":expected["auto_index"],
            "checks_passed":["intake","loopback_preview","no_write_before_confirmation","ownership",
                             "registration","replay_rejection","ranking","history","snapshot_restore",
                             "owned_deletion","restore_isolation","revocation"],
            "limitations":["Existing recorded results only; no scientific calculations rerun.",
                           "Disposable local HTTP test; not a TLS or production deployment test."]}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--reference",type=Path,required=True)
    p.add_argument("--reference-sha256",required=True)
    p.add_argument("--candidate",type=Path,required=True)
    p.add_argument("--candidate-sha256",required=True)
    p.add_argument("--allow-diagnostic-wrapper",action="store_true")
    args=p.parse_args(argv)
    try:
        report=rehearse(args.reference,args.reference_sha256,args.candidate,args.candidate_sha256,
                        args.allow_diagnostic_wrapper)
        print(json.dumps(report,indent=2,allow_nan=False))
        return 0
    except (ValueError,OSError,KeyError,TypeError,AttributeError,OverflowError,
            BadZipFile,RuntimeError,EOFError,zlib.error) as exc:
        p.error(str(exc))


if __name__=="__main__":
    raise SystemExit(main())
