"""Command line interface for the infrastructure preview."""
import argparse
import json
import math
from datetime import datetime, timezone
from pathlib import Path

from . import __version__
from .environment import metadata
from .registry import cases, get_case
from .parallel import run_parallel, worker_options, PROFILE_JOBS
from .runner import run, save_json
from .comparison import read_result, compare
from .reporting import render, save_report


def positive_int(text):
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return value


def main(argv=None):
    p = argparse.ArgumentParser(prog="laserbench")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("list")
    sub.add_parser("info")
    b = sub.add_parser("benchmark",help="run the local benchmark suite (default: Standard)")
    b.add_argument("--profile",choices=("quick","standard","extended"),default="standard")
    b.add_argument("--chemistry",action="store_true",help="include optional PySCF cases")
    b.add_argument("--output-dir",type=Path)
    b.add_argument("--timeout",type=positive_int,default=1800)
    b.add_argument("--ac",choices=("yes","no","unknown"),default="unknown")
    b.add_argument("--power-mode",choices=("normal","performance","power-saving","unknown"),default="unknown")
    capacity = sub.add_parser("capacity", help="candidate adaptive CPU throughput measurement")
    capacity.add_argument("--output-dir", type=Path, required=True)
    capacity.add_argument("--timeout", type=positive_int, default=300)
    hybrid = sub.add_parser("hybrid-capacity", help="unscored mixed process/native thread throughput diagnostic")
    hybrid.add_argument("--output-dir",type=Path,required=True)
    hybrid.add_argument("--timeout",type=int,default=1800)
    native = sub.add_parser("native-capacity", help="candidate workload-specific native thread optimization")
    native.add_argument("--profile", choices=("standard", "extended"), default="standard")
    native.add_argument("--output-dir", type=Path, required=True)
    native.add_argument("--timeout", type=positive_int, default=300)
    hierarchy = sub.add_parser("memory-hierarchy", help="unscored memory latency and working-set diagnostics")
    hierarchy.add_argument("--output-dir",type=Path,required=True)
    hierarchy.add_argument("--compiler",choices=("auto","cc","clang","gcc","cl"),default="auto")
    memory = sub.add_parser("memory-capacity", help="candidate aggregate logical memory bandwidth")
    memory.add_argument("--profile", choices=("standard", "extended"), default="standard")
    memory.add_argument("--output-dir", type=Path, required=True)
    sub.add_parser("cpu-scope", help="report observed CPU coverage limits")
    pilot = sub.add_parser("participant-pilot",help="short local participant calibration (not ranked)")
    pilot.add_argument("--output-dir",type=Path,required=True)
    pp = sub.add_parser("participant-pack",help="package short pilot raw evidence")
    pp.add_argument("directory",type=Path)
    pp.add_argument("--output",type=Path,required=True)
    pi = sub.add_parser("participant-inspect",help="replay short pilot raw evidence")
    pi.add_argument("archive",type=Path)
    pi.add_argument("--commit",required=True)
    pi.add_argument("--lock-sha256",required=True)
    pi.add_argument("--output",type=Path,required=True)
    adaptive = sub.add_parser("adaptive-benchmark", help="integrated fresh-series CPU candidate")
    adaptive.add_argument("--output-dir", type=Path, required=True)
    adaptive.add_argument("--timeout", type=positive_int, default=1800)
    pack = sub.add_parser("adaptive-pack", help="package finalized adaptive raw JSON")
    pack.add_argument("directory", type=Path)
    pack.add_argument("--output", type=Path, required=True)
    inspect = sub.add_parser("adaptive-inspect", help="independently validate a fresh-series archive")
    inspect.add_argument("archive", type=Path)
    inspect.add_argument("--commit", required=True)
    inspect.add_argument("--lock-sha256", required=True)
    inspect.add_argument("--output", type=Path, required=True)
    tdse = sub.add_parser("tdse-methods",help="local unscored equal-accuracy TDSE method comparison")
    tdse.add_argument("--n",type=int,required=True)
    tdse.add_argument("--bandwidth",type=float,default=60.)
    tdse.add_argument("--duration",type=float,default=40.)
    tdse.add_argument("--model",choices=("driven-open-chain-v1","noncommuting-chain-v1"),default="driven-open-chain-v1")
    tdse.add_argument("--coupling",type=float,default=1.)
    tdse.add_argument("--threads",type=int,default=1)
    tdse.add_argument("--timeout",type=int,default=300)
    tdse.add_argument("--methods",nargs="+",choices=("dop853-csr","dop853-dense","dop853-stencil","radau-csc","radau-dense"))
    tdse.add_argument("--output-dir",type=Path,required=True)
    tb = sub.add_parser("tdse-batch",help="budget-aware finite-job TDSE method/process/thread tuning")
    tb.add_argument("--n",type=int,required=True)
    tb.add_argument("--bandwidth",type=float,default=60.)
    tb.add_argument("--duration",type=float,default=40.)
    tb.add_argument("--model",choices=("driven-open-chain-v1","noncommuting-chain-v1"),default="noncommuting-chain-v1")
    tb.add_argument("--coupling",type=float,default=1.)
    tb.add_argument("--jobs",type=int,required=True)
    tb.add_argument("--budget",type=int,default=600)
    tb.add_argument("--timeout",type=int,default=120)
    tb.add_argument("--methods",nargs="+",choices=("dop853-csr","dop853-dense","dop853-stencil","radau-csc","radau-dense"))
    tb.add_argument("--output-dir",type=Path,required=True)
    joint = sub.add_parser("tdse-tune",help="budget-aware joint TDSE method/thread tuning")
    joint.add_argument("--n",type=int,required=True)
    joint.add_argument("--bandwidth",type=float,default=60.)
    joint.add_argument("--duration",type=float,default=40.)
    joint.add_argument("--model",choices=("driven-open-chain-v1","noncommuting-chain-v1"),default="noncommuting-chain-v1")
    joint.add_argument("--coupling",type=float,default=1.)
    joint.add_argument("--objective",choices=("compute_s","setup_plus_compute_s"),default="compute_s")
    joint.add_argument("--budget",type=int,default=600)
    joint.add_argument("--timeout",type=int,default=120)
    joint.add_argument("--methods",nargs="+",choices=("dop853-csr","dop853-dense","dop853-stencil","radau-csc","radau-dense"))
    joint.add_argument("--output-dir",type=Path,required=True)
    forecast = sub.add_parser("custom-forecast",help="local unscored homogeneous batch completion forecast")
    forecast.add_argument("--case",choices=("NM01","NM02","NM04"),required=True)
    forecast.add_argument("--n",type=int,required=True)
    forecast.add_argument("--side",type=int)
    forecast.add_argument("--jobs",type=int,required=True)
    forecast.add_argument("--timeout",type=int,default=1800)
    forecast.add_argument("--output-dir",type=Path,required=True)
    batch = sub.add_parser("custom-batch",help="local unscored finite-job mixed parallel tuning")
    batch.add_argument("--case",choices=("NM01","NM02","NM04"),required=True)
    batch.add_argument("--n",type=int,required=True)
    batch.add_argument("--side",type=int)
    batch.add_argument("--jobs",type=int,required=True)
    batch.add_argument("--timeout",type=int,default=1800)
    batch.add_argument("--output-dir",type=Path,required=True)
    tune = sub.add_parser("custom-tune",help="local unscored size-specific native latency tuning")
    tune.add_argument("--case",choices=("NM01","NM02","NM04"),required=True)
    tune.add_argument("--n",type=int,required=True)
    tune.add_argument("--side",type=int)
    tune.add_argument("--timeout",type=int,default=1800)
    tune.add_argument("--output-dir",type=Path,required=True)
    advise = sub.add_parser("adaptive-guidance", help="derive local compute recommendations from a verified archive")
    advise.add_argument("archive", type=Path)
    advise.add_argument("--commit", required=True)
    advise.add_argument("--lock-sha256", required=True)
    advise.add_argument("--output", type=Path, required=True)
    fresh = sub.add_parser("adaptive-rank", help="administer a separate fresh-series ranking")
    from .adaptive_store import DEFAULT_DB as ADAPTIVE_DB
    fresh.add_argument("--db", type=Path, default=ADAPTIVE_DB)
    fresh_sub = fresh.add_subparsers(dest="fresh_operation", required=True)
    init_fresh = fresh_sub.add_parser("init")
    init_fresh.add_argument("reference", type=Path)
    init_fresh.add_argument("--alias", required=True)
    init_fresh.add_argument("--commit", required=True)
    init_fresh.add_argument("--lock-sha256", required=True)
    init_fresh.add_argument("--reference-sha256", required=True)
    fresh_board = fresh_sub.add_parser("board")
    fresh_board.add_argument("--output", type=Path, required=True)
    participant_rank = sub.add_parser("participant-rank",help="administer the separate short participant series")
    from .participant_ranking_store import DEFAULT_DB as PARTICIPANT_DB
    participant_rank.add_argument("--db",type=Path,default=PARTICIPANT_DB)
    participant_sub=participant_rank.add_subparsers(dest="fresh_operation",required=True)
    participant_init=participant_sub.add_parser("init")
    participant_init.add_argument("reference",type=Path)
    participant_init.add_argument("--alias",required=True)
    participant_init.add_argument("--commit",required=True)
    participant_init.add_argument("--lock-sha256",required=True)
    participant_init.add_argument("--reference-sha256",required=True)
    participant_board=participant_sub.add_parser("board")
    participant_board.add_argument("--output",type=Path,required=True)
    r = sub.add_parser("run")
    r.add_argument("--profile", default="smoke",
                   choices=("smoke", "quick", "standard", "extended"))
    r.add_argument("--category")
    r.add_argument("--case")
    r.add_argument("--threads", type=positive_int, default=1)
    r.add_argument("--repeats", type=positive_int, default=3)
    r.add_argument("--timeout", type=positive_int, default=300)
    r.add_argument("--no-warmup", action="store_true")
    r.add_argument("--output", type=Path)
    for command in ("sweep","endurance"):
        q = sub.add_parser(command)
        q.add_argument("--benchmark",default="QD01")
        q.add_argument("--profile",default="standard",choices=tuple(PROFILE_JOBS))
        q.add_argument("--workers",default="1,2,4,8,auto" if command=="sweep" else "auto")
        q.add_argument("--timeout",type=positive_int,default=300)
        q.add_argument("--output",type=Path)
        q.add_argument("--resume",action="store_true")
        if command=="endurance":
            q.add_argument("--hours",type=float,default=8.)
        q.add_argument("--engine",choices=("cold","warm"),default="cold")
    d = sub.add_parser("diagnose-chemistry")
    d.add_argument("--profile",choices=("smoke","quick","standard"),default="standard")
    d.add_argument("--threads",type=positive_int,default=1)
    d.add_argument("--repeats",type=positive_int,default=3)
    d.add_argument("--timeout",type=positive_int,default=1800)
    d.add_argument("--output",type=Path)
    m = sub.add_parser("diagnose-memory")
    from .chemistry_memory import MEMORY_MB
    m.add_argument("--profile",choices=("smoke","quick","standard"),default="standard")
    m.add_argument("--case",choices=("CH01","CH02"),action="append")
    m.add_argument("--memory-mb",type=int,nargs="+",choices=MEMORY_MB,default=[1024,2048,4096])
    m.add_argument("--threads",type=positive_int,default=1)
    m.add_argument("--repeats",type=positive_int,default=3)
    m.add_argument("--timeout",type=positive_int,default=1800)
    m.add_argument("--output",type=Path)
    catalog_parser=sub.add_parser("catalog")
    catalog_parser.add_argument("--output",type=Path)
    audit_parser=sub.add_parser("audit")
    audit_parser.add_argument("input",type=Path)
    audit_parser.add_argument("--profile",choices=("quick","standard","extended"))
    audit_parser.add_argument("--output",type=Path)
    collection_parser=sub.add_parser("collection")
    from .collection import DEFAULT_DB
    collection_parser.add_argument("--db",type=Path,default=DEFAULT_DB)
    collection_sub=collection_parser.add_subparsers(dest="operation",required=True)
    add_parser=collection_sub.add_parser("add")
    add_parser.add_argument("input",type=Path)
    add_parser.add_argument("--alias",required=True)
    list_parser=collection_sub.add_parser("list")
    list_parser.add_argument("--alias")
    compare_parser=collection_sub.add_parser("compare")
    compare_parser.add_argument("reference")
    compare_parser.add_argument("candidate")
    compare_parser.add_argument("--output",type=Path,required=True)
    export_parser=collection_sub.add_parser("export")
    export_parser.add_argument("digest")
    export_parser.add_argument("--output",type=Path,required=True)
    lb=sub.add_parser("leaderboard",help="build an offline provisional Standard leaderboard")
    lb.add_argument("--reference",type=Path,required=True)
    lb.add_argument("--reference-sha256",required=True)
    lb.add_argument("--reference-alias",required=True)
    lb.add_argument("--series",type=Path,help="administrator-reviewed compatibility policy")
    lb.add_argument("--series-sha256",help="pin the exact series policy bytes")
    lb.add_argument("--entry",nargs=2,action="append",default=[],metavar=("ALIAS","ZIP"))
    lb.add_argument("--format",choices=("html","json"),default="html")
    lb.add_argument("--output",type=Path,required=True)
    rs=sub.add_parser("rank-store",help="manage a local persistent ranking series")
    from .ranking_store import DEFAULT_DB as RANK_DB
    rs.add_argument("--db",type=Path,default=RANK_DB)
    web=sub.add_parser("rank-web",help="serve a read-only loopback ranking dashboard")
    web.add_argument("--db",type=Path,default=RANK_DB)
    web.add_argument("--port",type=int,default=8765)
    web.add_argument("--allow-local-import",action="store_true",help="enable explicit local ZIP import; never expose to a network")
    api=sub.add_parser("rank-api",help="serve authenticated loopback API prototype")
    api.add_argument("--db",type=Path,default=RANK_DB)
    api.add_argument("--port",type=int,default=8766)
    client=sub.add_parser("rank-client",help="explicitly access managed ranking API")
    client.add_argument("--server",required=True)
    client.add_argument("--anonymous",action="store_true",help="use opt-in open lab HTTPS mode without credentials")
    co=client.add_subparsers(dest="client_operation",required=True)
    for name in ("aliases","board"):
        co.add_parser(name)
    ch=co.add_parser("history")
    ch.add_argument("--alias",required=True)
    cs=co.add_parser("submit")
    cs.add_argument("input",type=Path)
    cs.add_argument("--alias",required=True)
    cr=co.add_parser("remove")
    cr.add_argument("digest")
    backup=sub.add_parser("rank-backup",help="trusted local administrator snapshot and recovery")
    bo=backup.add_subparsers(dest="backup_operation",required=True)
    bs=bo.add_parser("create")
    bs.add_argument("source",type=Path)
    bs.add_argument("destination",type=Path)
    br=bo.add_parser("restore")
    br.add_argument("source",type=Path)
    br.add_argument("destination",type=Path)
    br.add_argument("--sha256",required=True)
    admin=sub.add_parser("rank-admin",help="local administrator operations for a managed ranking database")
    admin.add_argument("--db",type=Path,default=RANK_DB)
    ops=admin.add_subparsers(dest="admin_operation",required=True)
    for name in ("enable","issue","accounts"):
        ops.add_parser(name)
    for name in ("rotate","revoke","assign"):
        op=ops.add_parser(name)
        op.add_argument("participant_id")
        if name=="assign":
            op.add_argument("--alias",required=True)
    ar=ops.add_parser("remove")
    ar.add_argument("digest")
    member=sub.add_parser("rank-member",help="exercise managed participant operations locally")
    member.add_argument("--db",type=Path,default=RANK_DB)
    mo=member.add_subparsers(dest="member_operation",required=True)
    mo.add_parser("aliases")
    mh=mo.add_parser("history")
    mh.add_argument("--alias",required=True)
    ms=mo.add_parser("submit")
    ms.add_argument("input",type=Path)
    ms.add_argument("--alias",required=True)
    mr=mo.add_parser("remove")
    mr.add_argument("digest")
    operations=rs.add_subparsers(dest="rank_operation",required=True)
    init=operations.add_parser("init")
    init.add_argument("--reference",type=Path,required=True)
    init.add_argument("--reference-sha256",required=True)
    init.add_argument("--reference-alias",required=True)
    init.add_argument("--series",type=Path)
    init.add_argument("--series-sha256")
    add_rank=operations.add_parser("add")
    add_rank.add_argument("input",type=Path)
    add_rank.add_argument("--alias",required=True)
    hist=operations.add_parser("history")
    hist.add_argument("--alias")
    show=operations.add_parser("board")
    show.add_argument("--format",choices=("html","json"),default="html")
    show.add_argument("--output",type=Path,required=True)
    remove_rank=operations.add_parser("remove")
    remove_rank.add_argument("digest")
    c = sub.add_parser("compare")
    c.add_argument("reference",type=Path)
    c.add_argument("candidate",type=Path)
    c.add_argument("--output",type=Path)
    q = sub.add_parser("report")
    q.add_argument("input",type=Path)
    q.add_argument("--format",choices=("html","csv","md"),default="html")
    q.add_argument("--output",type=Path)
    args = p.parse_args(argv)
    if args.command=="rank-backup":
        import sqlite3
        from . import rank_backup
        try:
            if args.backup_operation=="create":
                result=rank_backup.backup(args.source,args.destination)
            else:
                result=rank_backup.restore(args.source,args.destination,args.sha256)
            print(json.dumps(result,indent=2,allow_nan=False))
            return 0
        except (ValueError,OSError,KeyError,TypeError,AttributeError,OverflowError,
                RecursionError,sqlite3.Error):
            p.error("ranking snapshot operation failed; check trusted source, digest, current contract and unused destination")
    if args.command=="rank-api":
        import sqlite3
        from .managed_api import serve
        try:
            return serve(args.db,args.port)
        except (ValueError,OSError,KeyError,TypeError,sqlite3.Error):
            p.error("cannot start managed loopback API; check database and port")
    if args.command=="rank-client":
        from getpass import getpass,GetPassWarning
        import warnings
        from http.client import HTTPException
        from zipfile import BadZipFile
        import zlib
        from .managed_client import Client,submit_interactive
        try:
            credential=None
            if not args.anonymous:
                with warnings.catch_warnings():
                    warnings.simplefilter("error",GetPassWarning)
                    credential=getpass("Participant credential: ")
            client=Client(args.server,credential)
            op=args.client_operation
            if op=="aliases":
                result=client.aliases()
            elif op=="board":
                result=client.board()
            elif op=="history":
                result=client.history(args.alias)
            elif op=="remove":
                if args.anonymous:
                    p.error("open lab deletion requires a local administrator")
                if input("Type REMOVE to confirm deletion: ")!="REMOVE":
                    return 1
                result=client.remove(args.digest)
            else:
                result=submit_interactive(client,args.input,args.alias)
                if result is None:
                    return 1
            print(json.dumps(result,indent=2,allow_nan=False))
            return 0
        except (ValueError,OSError,TypeError,KeyError,AttributeError,OverflowError,
                HTTPException,BadZipFile,RuntimeError,RecursionError,EOFError,zlib.error,Warning):
            p.error("managed API operation failed; check server, credential and input; verify history before retrying")
    if args.command in ("rank-admin","rank-member"):
        import sqlite3
        import zlib
        from zipfile import BadZipFile
        from . import participant_store as participants
        try:
            if args.command=="rank-admin":
                op=args.admin_operation
                if op=="enable":
                    result=participants.enable(args.db)
                elif op=="issue":
                    result=participants.issue(args.db)
                elif op=="accounts":
                    result=participants.accounts(args.db)
                elif op=="assign":
                    result=participants.assign(args.db,args.participant_id,args.alias)
                elif op=="rotate":
                    result=participants.rotate(args.db,args.participant_id)
                elif op=="revoke":
                    result=participants.revoke(args.db,args.participant_id)
                else:
                    result=participants.admin_remove(args.db,args.digest)
            else:
                from getpass import getpass,GetPassWarning
                import warnings
                from .leaderboard import MAX_ZIP
                # No command-line secret and no echo fallback.
                with warnings.catch_warnings():
                    warnings.simplefilter("error",GetPassWarning)
                    credential=getpass("Participant credential: ")
                op=args.member_operation
                if op=="aliases":
                    result=participants.aliases(args.db,credential)
                elif op=="history":
                    result=participants.history(args.db,credential,args.alias)
                elif op=="remove":
                    if input("Type REMOVE to confirm deletion: ")!="REMOVE":
                        return 1
                    result=participants.remove(args.db,credential,args.digest)
                else:
                    with args.input.open("rb") as stream:
                        raw=stream.read(MAX_ZIP+1)
                    preview=participants.preview(args.db,credential,raw,args.alias)
                    print(json.dumps(preview,indent=2,allow_nan=False))
                    if input("Type REGISTER to store this measurement locally: ")!="REGISTER":
                        return 1
                    result=participants.submit(args.db,credential,raw,args.alias,
                        expected_digest=preview["projection"]["bundle_sha256"],
                        expected_reference=preview["reference_bundle_sha256"],
                        expected_series=preview["series_sha256"],consent=True)
            print(json.dumps(result,indent=2,allow_nan=False))
            return 0
        except (ValueError,OSError,TypeError,KeyError,AttributeError,OverflowError,
                sqlite3.Error,BadZipFile,RuntimeError,RecursionError,EOFError,zlib.error,Warning):
            p.error("managed ranking operation failed; check local database, permissions and input")
    if args.command=="rank-web":
        import sqlite3
        from .local_web import serve
        try:
            return serve(args.db,args.port,allow_import=args.allow_local_import)
        except (ValueError,OSError,KeyError,TypeError,sqlite3.Error) as exc:
            p.error(str(exc))
    if args.command=="rank-store":
        import sqlite3
        import zlib
        from zipfile import BadZipFile
        from . import ranking_store as store
        from .leaderboard import write_preview
        try:
            op=args.rank_operation
            if op=="init":
                result=store.initialize(args.db,args.reference,args.reference_sha256,
                    args.reference_alias,series_path=args.series,series_sha256=args.series_sha256)
            elif op=="add":
                result=store.add(args.db,args.input,args.alias)
            elif op=="history":
                result=store.history(args.db,args.alias)
            elif op=="remove":
                result=store.remove(args.db,args.digest)
            else:
                write_preview(store.board(args.db),args.output,args.format)
                print(f"Local ranking: {args.output}")
                return 0
            print(json.dumps(result,indent=2,allow_nan=False))
            return 0
        except (ValueError,OSError,TypeError,KeyError,AttributeError,OverflowError,sqlite3.Error,
                BadZipFile,RuntimeError,RecursionError,EOFError,zlib.error) as exc:
            p.error(str(exc))
    if args.command=="leaderboard":
        from zipfile import BadZipFile
        import zlib
        from .leaderboard import build,write_preview
        try:
            board=build(args.reference,args.reference_sha256,args.reference_alias,args.entry,
                        series_path=args.series,series_sha256=args.series_sha256)
            write_preview(board,args.output,args.format)
            print(f"Provisional local leaderboard: {args.output} ({len(board['entries'])} included, {len(board['excluded'])} excluded)")
            return 0 if not board["excluded"] else 2
        except (ValueError,OSError,TypeError,KeyError,AttributeError,OverflowError,BadZipFile,RuntimeError,RecursionError,EOFError,zlib.error) as exc:
            p.error(str(exc))
    if args.command in ("adaptive-rank","participant-rank"):
        if args.command=="participant-rank":
            from . import participant_ranking_store as fresh_store
        else:
            from . import adaptive_store as fresh_store
        import sqlite3
        import zlib
        from zipfile import BadZipFile
        try:
            if args.fresh_operation == "init":
                result = fresh_store.initialize(args.db, fresh_store.read_raw(args.reference),
                    args.alias, commit=args.commit, lock=args.lock_sha256,
                    expected_digest=args.reference_sha256)
                print(json.dumps(result, indent=2))
            else:
                save_json(fresh_store.board(args.db), args.output)
            return 0
        except (ValueError, TypeError, KeyError, OSError, sqlite3.Error, BadZipFile,
                OverflowError, RecursionError, zlib.error) as exc:
            p.error(str(exc))
    if args.command in ("adaptive-pack", "adaptive-inspect", "adaptive-guidance"):
        from .adaptive_validation import pack_directory, inspect_archive, MAX_ARCHIVE
        from zipfile import BadZipFile
        import zlib
        try:
            if args.command == "adaptive-pack":
                pack_directory(args.directory, args.output)
            else:
                with args.archive.open("rb") as stream:
                    raw = stream.read(MAX_ARCHIVE + 1)
                result = inspect_archive(raw, approved_commit=args.commit,
                                         approved_lock=args.lock_sha256)
                if args.command == "adaptive-guidance":
                    from .workload_guidance import build_guidance, render_guidance
                    report = build_guidance(result)
                    with args.output.open("x",encoding="utf-8") as stream:
                        stream.write(render_guidance(report))
                else:
                    save_json(result, args.output)
                print(f"Valid metrics: {result['valid']}/{result['expected']}")
                return 0 if result["valid"] else 1
            return 0
        except (ValueError, OSError, TypeError, KeyError, BadZipFile,
                OverflowError, RecursionError, zlib.error) as exc:
            p.error(str(exc))
    if args.command=="tdse-batch":
        from .tdse_batch import tune_tdse_batch
        from .tdse_tuning import METHODS
        try:
            result=tune_tdse_batch(args.n,args.bandwidth,args.duration,args.jobs,args.output_dir,
                     model=args.model,coupling=args.coupling,budget=args.budget,timeout=args.timeout,
                     methods=tuple(args.methods or METHODS))
        except (ValueError,OSError) as exc:
            p.error(str(exc))
        if result["recommendation"]:
            for label in ("fastest","recommended"):
                r=result["recommendation"][label]
                print(f"{label}: {r['method']}, {r['processes']} processes x {r['threads_per_process']} requested threads; {r['median_s']:.5g} s")
        print(f"Local TDSE batch report: {args.output_dir / 'tdse-batch.json'}")
        return 130 if result["state"]=="interrupted" else 0 if result["state"] in ("completed","partial") else 1
    if args.command=="tdse-tune":
        from .tdse_joint import tune_joint
        from .tdse_tuning import METHODS
        try:
            result=tune_joint(args.n,args.bandwidth,args.duration,args.output_dir,
                     model=args.model,coupling=args.coupling,objective=args.objective,
                     budget=args.budget,timeout=args.timeout,methods=tuple(args.methods or METHODS))
        except (ValueError,OSError) as exc:
            p.error(str(exc))
        if result["recommendation"]:
            for label,r in result["recommendation"].items():
                print(f"{label}: {r['method']}, {r['requested_threads']} requested threads")
        print(f"Local joint tuning report: {args.output_dir / 'tdse-joint.json'}")
        return 130 if result["state"]=="interrupted" else 0 if result["state"] in ("completed","partial") else 1
    if args.command=="tdse-methods":
        from .tdse_tuning import compare_tdse,METHODS
        try:
            result=compare_tdse(args.n,args.bandwidth,args.duration,args.output_dir,
                        threads=args.threads,timeout=args.timeout,methods=tuple(args.methods or METHODS),
                        model=args.model,coupling=args.coupling)
        except (ValueError,OSError) as exc:
            p.error(str(exc))
        if result["recommendation"]:
            for label,r in result["recommendation"].items():
                print(f"{label}: {r['method']}; max state error {r['max_state_l2_error']:.3g}")
        print(f"Local TDSE method report: {args.output_dir / 'tdse-methods.json'}")
        return 130 if result["state"]=="interrupted" else 0 if result["state"] in ("completed","partial") else 1
    if args.command=="custom-forecast":
        from .custom_tuning import custom_case
        from .batch_forecast import tune_forecast
        try:
            result=tune_forecast(custom_case(args.case,args.n,args.side),args.jobs,args.output_dir,args.timeout)
        except (ValueError,OSError) as exc:
            p.error(str(exc))
        if result["recommendation"]:
            for label in ("fastest","recommended"):
                r=result["recommendation"][label]
                print(f"{label}: {r['processes']} processes x {r['threads_per_process']} requested threads; predicted {r['predicted_s']:.5g} s (not measured)")
        print(f"Local forecast report: {args.output_dir / 'batch-forecast.json'}")
        return 130 if result["state"]=="interrupted" else 0 if result["state"]=="completed" else 1
    if args.command=="custom-batch":
        from .custom_tuning import custom_case
        from .custom_batch import tune_batch
        try:
            result=tune_batch(custom_case(args.case,args.n,args.side),args.jobs,args.output_dir,args.timeout)
        except (ValueError,OSError) as exc:
            p.error(str(exc))
        if result["recommendation"]:
            for label in ("fastest","recommended"):
                r=result["recommendation"][label]
                print(f"{label}: {r['processes']} processes x {r['threads_per_process']} requested threads; {r['median_s']:.5g} s")
        print(f"Local finite batch report: {args.output_dir / 'custom-batch.json'}")
        return 130 if result["state"]=="interrupted" else 0 if result["state"]=="completed" else 1
    if args.command=="custom-tune":
        from .custom_tuning import custom_case,tune
        try:
            result=tune(custom_case(args.case,args.n,args.side),args.output_dir,args.timeout)
        except (ValueError,OSError) as exc:
            p.error(str(exc))
        if result["recommendation"]:
            recommendation=result["recommendation"]
            print("Fastest confirmed: "+str(recommendation["fastest"]["parallelism"])+" requested threads")
            print("Recommended: "+str(recommendation["recommended"]["parallelism"])+" requested threads")
        print(f"Local tuning report: {args.output_dir / 'custom-tuning.json'}")
        return 130 if result["state"]=="interrupted" else 0 if result["state"]=="completed" else 1
    if args.command in ("participant-pack","participant-inspect"):
        from .participant_validation import pack,inspect,MAX_ARCHIVE
        try:
            if args.command=="participant-pack":
                pack(args.directory,args.output)
            else:
                with args.archive.open("rb") as stream:
                    result=inspect(stream.read(MAX_ARCHIVE+1),approved_commit=args.commit,
                                   approved_lock=args.lock_sha256)
                if args.output.exists():
                    raise ValueError("output already exists")
                save_json(result,args.output)
                print(f"Validated {result['valid']}/{result['expected']} pilot metrics (not ranked)")
        except (OSError,ValueError,KeyError,TypeError) as exc:
            p.error(str(exc))
        return 0
    if args.command=="participant-pilot":
        from .participant_pilot import run_pilot
        try:
            result=run_pilot(args.output_dir)
        except (OSError,ValueError) as exc:
            p.error(str(exc))
        print(f"Local calibration: {args.output_dir / 'results.html'}")
        return 130 if result["state"]=="interrupted" else 0 if result["state"] in ("complete","partial") else 1
    if args.command=="adaptive-benchmark":
        from .adaptive_suite import run_adaptive_suite
        try:
            result = run_adaptive_suite(args.output_dir, args.timeout)
        except (ValueError, OSError) as exc:
            p.error(str(exc))
        for entry in result["stages"]:
            print(f"{entry['name']}: {entry['state']}")
        print(f"Adaptive benchmark manifest: {args.output_dir / 'manifest.json'}")
        return 130 if result["state"] == "interrupted" else 0 if result["state"] in ("completed", "partial") else 1
    if args.command=="cpu-scope":
        from .cpu_scope import describe_cpu_scope
        print(json.dumps(describe_cpu_scope(), indent=2))
        return 0
    if args.command=="memory-hierarchy":
        from .memory_hierarchy import run_memory_hierarchy
        try:
            result=run_memory_hierarchy(args.output_dir,args.compiler)
        except (ValueError,OSError) as exc:
            p.error(str(exc))
        print(f"Memory hierarchy report: {args.output_dir / 'memory-hierarchy.json'}")
        return 130 if result["state"]=="interrupted" else 0 if result["state"] in ("completed","partial") else 1
    if args.command=="memory-capacity":
        from .memory_capacity import run_memory_capacity
        try:
            result = run_memory_capacity(args.output_dir, args.profile)
        except KeyboardInterrupt:
            return 130
        except (ValueError, OSError) as exc:
            p.error(str(exc))
        best = result["best_confirmed"]
        if best is not None:
            print(f"Best observed logical bandwidth: {best['median_bandwidth_bytes_s']/1e9:.3f} GB/s at {best['workers']} workers")
        print(f"Memory capacity report: {args.output_dir / 'memory-capacity.json'}")
        return 0 if best is not None else 1
    if args.command=="hybrid-capacity":
        from .hybrid_capacity import run_hybrid_capacity
        try:
            result=run_hybrid_capacity(args.output_dir,args.timeout)
        except (ValueError,OSError) as exc:
            p.error(str(exc))
        print(f"Hybrid report: {args.output_dir / 'hybrid-capacity.json'}")
        return 130 if result["state"]=="interrupted" else 0 if result["state"] in ("completed","partial") else 1
    if args.command=="native-capacity":
        from .native_capacity import run_native_capacity
        try:
            result = run_native_capacity(args.output_dir, args.profile, args.timeout)
        except KeyboardInterrupt:
            return 130
        except (ValueError, OSError) as exc:
            p.error(str(exc))
        for row in result["cases"]:
            best = row["best_confirmed"]
            if best is not None:
                print(f"{row['case']['id']}: {best['median_s']:.6g} s at {best['requested_threads']} requested threads")
            else:
                print(f"{row['case']['id']}: unavailable")
        print(f"Native capacity report: {args.output_dir / 'native-capacity.json'}")
        return 0 if result["state"] == "completed" else 1
    if args.command=="capacity":
        from .capacity import run_capacity
        try:
            result = run_capacity(args.output_dir, args.timeout)
        except KeyboardInterrupt:
            return 130
        except (ValueError, OSError) as exc:
            p.error(str(exc))
        best = result["best_confirmed"]
        if best is not None:
            print(f"Best confirmed: {best['median_jobs_per_s']:.3f} jobs/s at {best['workers']} workers")
        print(f"Capacity report: {args.output_dir / 'capacity.json'}")
        return 0 if best is not None else 1
    if args.command=="benchmark":
        from .benchmark_suite import run_suite
        output=args.output_dir or Path("results")/(
            args.profile+"-"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S-%fZ"))
        try:
            return run_suite(args.profile,output,args.chemistry,args.ac,args.power_mode,args.timeout)
        except (ValueError,OSError) as exc:
            p.error(str(exc))
    if args.command=="collection":
        import sqlite3
        from .collection import add,list_records,compare_records,export_record
        try:
            if args.operation=="add":
                result=add(args.input,args.alias,args.db)
            elif args.operation=="list":
                result=list_records(args.db,args.alias)
            elif args.operation=="compare":
                if args.output.exists():
                    raise ValueError("output already exists; choose a new file")
                result=compare_records(args.reference,args.candidate,args.db)
                save_json(result,args.output)
                print(f"Provisional comparison: {args.output}")
                return 0 if any(r["relative_index"] is not None for r in result["rows"]) else 2
            else:
                export_record(args.digest,args.output,args.db)
                print(f"Original result: {args.output}")
                return 0
            print(json.dumps(result,indent=2,allow_nan=False))
            return 0
        except (ValueError,OSError,TypeError,KeyError,OverflowError,AttributeError,sqlite3.Error) as exc:
            p.error(str(exc))
    if args.command in ("catalog","audit"):
        from .release_review import catalog,audit
        try:
            if args.output and args.output.exists():
                raise ValueError("output already exists; choose a new file")
            if args.command=="catalog":
                result=catalog()
            else:
                raw,digest=read_result(args.input)
                result=audit(raw,digest,args.profile)
            if args.output:
                save_json(result,args.output)
                print(f"Review data: {args.output}")
            else:
                print(json.dumps(result,indent=2,allow_nan=False))
            return 0 if args.command=="catalog" or result["passes_recorded_review_checks"] else 1
        except (ValueError,OSError,TypeError,KeyError,OverflowError,AttributeError) as exc:
            p.error(str(exc))
    if args.command=="diagnose-memory":
        from .chemistry_memory import run_memory_experiment
        output=args.output or Path("results") / (
            "chemistry-memory-"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S-%fZ.json"))
        try:
            result=run_memory_experiment(args.profile,args.threads,args.repeats,args.timeout,
                                         args.memory_mb,list(dict.fromkeys(args.case or ["CH01","CH02"])),output)
        except (ValueError,OSError) as exc:
            p.error(str(exc))
        for row in result["configurations"]:
            print(f"{row['case_id']} {row['memory_mb']} MB {row['lifecycle']}: "
                  +("passed" if row["all_passed"] else "not passed"))
        print(f"Diagnostic results (not scores): {output}")
        return 0 if result["all_passed"] else 1
    if args.command=="diagnose-chemistry":
        from .chemistry_diagnostics import run_diagnostics
        output=args.output or Path("results") / (
            "chemistry-diagnostic-"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S-%fZ.json"))
        if output.exists():
            p.error("output already exists; choose a new file")
        result=run_diagnostics(args.profile,args.threads,args.repeats,args.timeout)
        save_json(result,output)
        for row in result["cases"]:
            print(f"{row['case']['id']}: {row['status']}")
        print(f"Diagnostic results (not scores): {output}")
        return 0 if all(row["status"]=="passed" for row in result["cases"]) else 1
    if args.command in ("compare","report"):
        try:
            if args.output and args.output.exists():
                raise ValueError("output already exists; choose a new file")
            if args.command=="compare":
                a,ha=read_result(args.reference)
                b,hb=read_result(args.candidate)
                result=compare(a,b,ha,hb)
                output=args.output or Path("results") / (
                    "comparison-"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S-%fZ.json"))
                save_json(result,output)
                for row in result["rows"]:
                    index=row["relative_index"]
                    label=row["id"]+"/"+row["profile"]
                    if "workers" in row:
                        label+="/"+row["workers"]
                    print(f"{label}: {index:.1f}" if index is not None else f"{label}: {row['reason']}")
                print(f"Provisional comparison: {output}")
                return 0 if any(r["relative_index"] is not None for r in result["rows"]) else 2
            obj,_=read_result(args.input)
            content=render(obj,args.format)
            if args.output:
                save_report(content,args.output)
                print(f"Report: {args.output}")
            else:
                print(content,end="")
            return 0
        except (ValueError,OSError,TypeError,KeyError,OverflowError,AttributeError) as exc:
            p.error(str(exc))
    if args.command in ("sweep","endurance"):
        try:
            options = worker_options(args.workers)
            case = get_case(args.benchmark,args.profile)
            engine=getattr(args,"engine","cold")
            if args.command=="sweep" and case.id not in (("QD01","QD02") if engine=="warm" else ("QD01",)):
                raise ValueError("cold sweeps support QD01; warm sweeps support QD01 and QD02")
            if args.command=="endurance":
                if len(options)!=1 or not math.isfinite(args.hours) or not 0<args.hours<=168:
                    raise ValueError("endurance requires one worker option and 0 < hours <= 168")
                target = args.hours*3600
            else:
                target = PROFILE_JOBS[args.profile]
            if args.resume and not args.output:
                raise ValueError("--resume requires the original --output")
            output = args.output or Path("results") / (
                args.command+"-"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S-%fZ.json"))
            result = run_parallel(args.command,case,options,target,args.timeout,output,args.resume,engine=engine)
        except (ValueError,OSError) as exc:
            p.error(str(exc))
        for row in result["configurations"]:
            rate = row["valid_jobs_per_s"]
            rate_text = f"{rate:.3f}" if rate is not None else "n/a"
            print(f"workers={row['requested_workers']}: {row['valid_jobs']}/{row['attempted_jobs']} valid, {rate_text} jobs/s")
        print(f"Results: {output}")
        return 0 if all(row["complete"] and row["attempted_jobs"]==row["valid_jobs"] and row["valid_jobs"]>0
                        for row in result["configurations"]) else 1
    if args.command == "list":
        print(json.dumps([c.metadata() for c in cases()], indent=2))
        return 0
    if args.command == "info":
        print(json.dumps(metadata(), indent=2))
        return 0
    selected = [c for c in cases() if c.profile == args.profile
                and (not args.category or c.category == args.category)
                and (not args.case or c.id == args.case)]
    if not selected:
        p.error("No implemented cases match the selection; see laserbench list.")
    output = args.output or Path("results") / (
        datetime.now(timezone.utc).strftime("run-%Y%m%dT%H%M%S-%fZ.json"))
    result = run(selected, threads=args.threads, repeats=args.repeats,
                 timeout=args.timeout, warmup=not args.no_warmup)
    save_json(result, output)
    for item in result["cases"]:
        print(f"{item['case']['id']}: {item['status']}")
    print(f"Results: {output}")
    items = result["cases"]
    optional_reasons = {"optional_pyscf_not_installed", "optional_pyscf_version_mismatch"}
    if any(x["status"] not in ("passed", "skipped") or
           (x["status"] == "skipped" and x.get("reason") not in optional_reasons)
           for x in items):
        return 1
    return 0 if any(x["status"] == "passed" for x in items) else 2
