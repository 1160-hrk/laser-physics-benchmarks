"""Unscored dependent-load latency and working-set bandwidth diagnostics."""
from hashlib import sha256
import json
from pathlib import Path
import shutil
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

from .comparison import positive
from .environment import metadata
from .memory_capacity import available_memory, isolated_bandwidth, bandwidth_metric
from .memory_topology import topology
from .runner import save_json

SOURCE=Path(__file__).resolve().parents[2]/"native"/"memory_chase.c"
LATENCY_BYTES=tuple(2**k for k in range(12,29,2))+(2**29,)
STEPS=2**22+137
WARMUP=2**18+31
BANDWIDTH_ELEMENTS=tuple(2**k for k in range(14,27,2))
TARGET_BYTES=2**30
REPEATS=3


def compiler_command(name,source,output):
    if name=="cl":
        return ["cl","/nologo","/O2","/W4","/std:c11",str(source),"/Fe:"+str(output)]
    if name not in ("cc","clang","gcc"):
        raise ValueError("unsupported compiler")
    return [name,"-O3","-std=c11","-Wall","-Wextra",str(source),"-o",str(output)]


def build(directory, compiler="auto"):
    if compiler not in ("auto","cc","clang","gcc","cl"):
        raise ValueError("unsupported compiler")
    names=(("cl","clang","gcc") if sys.platform=="win32" else ("cc","clang","gcc")) if compiler=="auto" else (compiler,)
    name=next((n for n in names if shutil.which(n)),None)
    if name is None:
        return None,{"state":"unavailable","reason":"compiler_not_found"}
    if sys.platform=="darwin":
        # Avoid invoking Apple's compiler stubs when developer tools are absent.
        try:
            check=subprocess.run(["/usr/bin/xcode-select","-p"],capture_output=True,timeout=5)
            if check.returncode:
                return None,{"state":"unavailable","reason":"developer_tools_not_configured"}
        except (OSError,subprocess.SubprocessError):
            return None,{"state":"unavailable","reason":"developer_tools_not_configured"}
    if not SOURCE.is_file():
        return None,{"state":"unavailable","reason":"native_source_missing_use_checkout"}
    source=Path(directory)/"memory_chase.c"
    source.write_bytes(SOURCE.read_bytes())
    binary=Path(directory)/("memory_chase.exe" if sys.platform=="win32" else "memory_chase")
    cmd=compiler_command(name,source,binary)
    flags=["/O2","/W4","/std:c11"] if name=="cl" else ["-O3","-std=c11","-Wall","-Wextra"]
    info={"compiler":name,"flags":flags,"source_sha256":sha256(source.read_bytes()).hexdigest(),
          "state":"unavailable"}
    try:
        proc=subprocess.run(cmd,cwd=directory,capture_output=True,timeout=120)
        if proc.returncode or not binary.is_file():
            return None,{**info,"reason":"compile_failed"}
    except (OSError,subprocess.SubprocessError):
        return None,{**info,"reason":"compiler_launch_or_timeout"}
    return binary,{**info,"state":"built","binary_sha256":sha256(binary.read_bytes()).hexdigest()}


def latency_metric(row, size, steps=STEPS, warmup=WARMUP):
    if (row.get("status")!="passed" or row.get("bytes")!=size or
            row.get("steps")!=steps or row.get("warmup_steps")!=warmup):
        return None
    expected=row.get("expected")
    warm_expected=row.get("warmup_expected")
    if (type(expected) is not int or not 0<=expected<size//4 or
            type(warm_expected) is not int or not 0<=warm_expected<size//4 or
            row.get("final")!=[expected]*REPEATS or row.get("warmup_final")!=warm_expected):
        return None
    times=row.get("times_s")
    if not isinstance(times,list) or len(times)!=REPEATS or not all(positive(x) for x in times):
        return None
    return median(times)*1e9/steps


def latency_trial(binary,size,*,memory=available_memory,steps=STEPS,warmup=WARMUP):
    available=memory()
    estimate=2*size+64*1024**2
    info={"bytes":size,"steps":steps,"warmup_steps":warmup,
          "estimated_peak_bytes":estimate,"available_bytes":available,
          "memory_budget_bytes":available//2}
    if estimate>available//2:
        return {**info,"status":"skipped","reason":"memory_budget"}
    try:
        proc=subprocess.run([str(binary),str(size),str(steps),str(warmup)],
                     capture_output=True,text=True,encoding="utf-8",timeout=300)
        if proc.returncode:
            return {**info,"status":"error","reason":"worker_exit"}
        raw=json.loads(proc.stdout)
        if not isinstance(raw,dict):
            raise ValueError("worker protocol")
        return {**info,**raw}
    except subprocess.TimeoutExpired:
        return {**info,"status":"timeout","reason":"worker_timeout"}
    except (OSError,ValueError,UnicodeError):
        return {**info,"status":"error","reason":"worker_protocol"}


def run_memory_hierarchy(output_dir,compiler="auto",*,environment=metadata,
                         observe=topology, compile_native=build, latency=latency_trial,
                         bandwidth=isolated_bandwidth):
    root=Path(output_dir).resolve()
    root.mkdir(parents=True,exist_ok=False)
    env=environment()
    report={"kind":"memory-hierarchy-diagnostic","revision":1,"scored":False,
            "environment":env,"topology":observe(),"state":"running",
            "latency_protocol":"single-dependent-uint32-chain-v1",
            "bandwidth_protocol":"single-worker-two-pass-logical-v1",
            "latency":[],"bandwidth":[]}
    start=perf_counter()
    def checkpoint():
        save_json(report,root/"memory-hierarchy.json")
    checkpoint()
    try:
        with TemporaryDirectory(prefix="native-build-",dir=root) as tmp:
            binary,info=compile_native(Path(tmp),compiler)
            report["native_build"]=info
            checkpoint()
            for size in LATENCY_BYTES:
                print(f"Dependent load latency: {size} bytes",flush=True)
                row=latency(binary,size) if binary is not None else {
                    "status":"skipped","reason":"native_compiler_unavailable","bytes":size}
                value=latency_metric(row,size)
                report["latency"].append({"working_set_bytes":size,"median_ns_per_load":value,"result":row})
                checkpoint()
        for n in BANDWIDTH_ELEMENTS:
            iterations=max(1,(TARGET_BYTES+40*n-1)//(40*n))
            print(f"Single-worker bandwidth: {24*n} bytes",flush=True)
            rows=[]
            for _ in range(REPEATS):
                rows.append(bandwidth(n,iterations,1))
            rates=[bandwidth_metric(r,n,iterations,1) for r in rows]
            report["bandwidth"].append({"working_set_bytes":24*n,"elements":n,"iterations":iterations,
                "median_logical_bytes_s":median(rates) if all(x is not None for x in rates) else None,
                "samples_logical_bytes_s":rates,"results":rows})
            checkpoint()
        values=[r["median_ns_per_load"] for r in report["latency"]]+[
                r["median_logical_bytes_s"] for r in report["bandwidth"]]
        report["state"]="completed" if all(v is not None for v in values) else "partial" if any(v is not None for v in values) else "unavailable"
    except KeyboardInterrupt:
        report["state"]="interrupted"
    except BaseException:
        report["state"]="error"
        raise
    finally:
        report["wall_s"]=perf_counter()-start
        report["environment_after"]=environment()
        checkpoint()
    return report
