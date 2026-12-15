"""Local native-library and CPU-use diagnostic. No scores or network access."""
import argparse
from pathlib import Path
from statistics import median
from time import perf_counter

from first_run import preflight, ROOT
from laserbench.capacity import worker_grid
from laserbench.cpu_scope import describe_cpu_scope
from laserbench.environment import metadata
from laserbench.guidance import NATIVE_PROBES
from laserbench.parallel import cpu_limit
from laserbench.registry import get_case
from laserbench.runner import run_case, save_json
from laserbench.comparison import require, single_metric


def probe(output, commit, *, profile="standard", repeats=2, root=ROOT,
          check=preflight, environment=metadata, scope=describe_cpu_scope,
          available=cpu_limit, execute=run_case):
    output = Path(output).resolve()
    require(not output.is_relative_to(Path(root).resolve()), "use an output outside the checkout")
    require(not output.exists(), "output already exists")
    require(profile in ("standard","extended") and repeats in (1,2,3), "invalid diagnostic plan")
    checked = check(root, False)
    require(checked["commit"] == commit, "measurement checkout mismatch")
    env = environment()
    n = available()
    grid = worker_grid(n, env.get("physical_cpus"))
    report = {"kind":"native-observation-diagnostic","revision":1,"scored":False,
              "environment":env,"lock_sha256":checked["lock_sha256"],
              "cpu_scope":scope(),"profile":profile,"repeats":repeats,
              "thread_grid":grid,"cases":[],"state":"running"}
    output.parent.mkdir(parents=True, exist_ok=True)
    save_json(report,output)
    start = perf_counter()
    try:
        for ident in NATIVE_PROBES:
            case = get_case(ident, profile)
            result = {"case":case.metadata(),"trials":[]}
            report["cases"].append(result)
            for threads in grid:
                print(f"Native diagnostic {ident}/{profile}: {threads} requested threads",flush=True)
                row = execute(case,repeats=repeats,threads=threads,timeout=1800,warmup=True)
                value, reason = single_metric(row)
                samples = row.get("compute_cpu_samples",[])
                observed = [s["cpu_equivalent"] for s in samples if s.get("cpu_equivalent") is not None]
                result["trials"].append({"requested_threads":threads,"median_s":value,"reason":reason,
                      "median_cpu_equivalent":median(observed) if observed else None,"result":row})
                save_json(report,output)
        report["state"] = "completed"
    except KeyboardInterrupt:
        report["state"] = "interrupted"
    except BaseException:
        report["state"] = "error"
        raise
    finally:
        report["wall_s"] = perf_counter()-start
        report["environment_after"] = environment()
        save_json(report,output)
        print("Local native diagnostic: "+str(output),flush=True)
    return report


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--commit",required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--profile",choices=("standard","extended"),default="standard")
    p.add_argument("--repeats",type=int,choices=(1,2,3),default=2)
    a = p.parse_args(argv)
    try:
        r = probe(a.output,a.commit,profile=a.profile,repeats=a.repeats)
    except (OSError,ValueError,KeyError) as exc:
        p.error(str(exc))
    return 130 if r["state"]=="interrupted" else 0


if __name__=="__main__":
    raise SystemExit(main())
