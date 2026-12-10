"""Private line-oriented protocol for persistent, pre-warmed numerical workers."""
import argparse
from contextlib import redirect_stdout
import json
import os
import sys

from .registry import get_case
from .worker import _execute


def emit(obj):
    print(json.dumps(obj,allow_nan=False),flush=True)


def main():
    p=argparse.ArgumentParser()
    p.add_argument("case",choices=("QD01","QD02","NM01","NM02","NM04"))
    p.add_argument("profile",choices=("smoke","quick","standard","extended","custom","custom-tdse"))
    p.add_argument("--fixed",action="store_true")
    p.add_argument("--threads",type=int,default=1)
    p.add_argument("--custom-n",type=int)
    p.add_argument("--custom-side",type=int)
    p.add_argument("--tdse-bandwidth",type=float)
    p.add_argument("--tdse-duration",type=float)
    p.add_argument("--tdse-method")
    p.add_argument("--tdse-model")
    p.add_argument("--tdse-coupling",type=float)
    a=p.parse_args()
    if (a.threads < 1 or int(os.environ.get("LASERBENCH_NATIVE_THREADS","1")) != a.threads
            or (a.case in ("NM01","NM02","NM04") and not a.fixed)
            or (a.case in ("QD01","QD02") and a.profile!="custom-tdse" and (a.threads != 1 or a.profile == "extended"))):
        p.error("unsupported warm worker policy")
    try:
        tdse_options=(a.tdse_bandwidth,a.tdse_duration,a.tdse_method,a.tdse_model,a.tdse_coupling)
        if a.profile!="custom-tdse" and any(v is not None for v in tdse_options):
            raise ValueError("TDSE options require custom-tdse profile")
        if a.profile=="custom-tdse":
            from .tdse_tuning import tdse_case,CHAIN
            if not a.fixed or a.case!="QD01" or a.custom_side is not None:
                raise ValueError("invalid custom TDSE worker options")
            base=tdse_case(a.custom_n,a.tdse_bandwidth,a.tdse_duration,a.tdse_method,
                           a.tdse_model if a.tdse_model is not None else CHAIN,
                           a.tdse_coupling if a.tdse_coupling is not None else 1.)
        elif a.profile=="custom":
            from .custom_tuning import custom_case
            if not a.fixed:
                raise ValueError("custom warm workers require fixed input")
            base=custom_case(a.case,a.custom_n,a.custom_side)
        else:
            if a.custom_n is not None or a.custom_side is not None:
                raise ValueError("custom sizes require custom profile")
            base=get_case(a.case,a.profile)
        # Import once, before any timed job, and retain limits for the process lifetime.
        with redirect_stdout(sys.stderr):
            import numpy
            import scipy.integrate
            import scipy.sparse
            import scipy.linalg
            import scipy.fft
            from threadpoolctl import threadpool_limits
        with threadpool_limits(limits=a.threads):
            with redirect_stdout(sys.stderr):
                warmup=_execute(base,1,False,True)
            if a.case in ("NM01","NM02","NM04") or a.profile=="custom-tdse" or (a.case=="QD02" and a.profile=="quick" and a.fixed):
                warmup["case"]=base.metadata()
            emit({"event":"ready","warmup":warmup,"compute_pid":os.getpid()})
            if warmup.get("status")!="passed":
                return
            for line in sys.stdin:
                request=json.loads(line)
                index=request["variant"]
                try:
                    with redirect_stdout(sys.stderr):
                        case=base if a.fixed else get_case(a.case,a.profile,variant=index)
                        result=_execute(case,1,False,True)
                    result["case"]=case.metadata()
                except Exception as exc:
                    result={"status":"error","reason":type(exc).__name__}
                emit({"event":"result","variant":index,"result":result})
    except Exception as exc:
        emit({"event":"error","reason":type(exc).__name__})


if __name__=="__main__":
    main()
