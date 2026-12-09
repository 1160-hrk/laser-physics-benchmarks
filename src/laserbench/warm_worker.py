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
    p.add_argument("case",choices=("QD01","QD02"))
    p.add_argument("profile",choices=("smoke","quick","standard"))
    p.add_argument("--fixed",action="store_true")
    a=p.parse_args()
    try:
        # Import once, before any timed job, and retain limits for the process lifetime.
        with redirect_stdout(sys.stderr):
            import numpy
            import scipy.integrate
            import scipy.sparse
            import scipy.linalg
            import scipy.fft
            from threadpoolctl import threadpool_limits
        with threadpool_limits(limits=1):
            with redirect_stdout(sys.stderr):
                warmup=_execute(get_case(a.case,a.profile),1,False,True)
            emit({"event":"ready","warmup":warmup,"compute_pid":os.getpid()})
            if warmup.get("status")!="passed":
                return
            for line in sys.stdin:
                request=json.loads(line)
                index=request["variant"]
                try:
                    with redirect_stdout(sys.stderr):
                        case=get_case(a.case,a.profile,variant=None if a.fixed else index)
                        result=_execute(case,1,False,True)
                    result["case"]=case.metadata()
                except Exception as exc:
                    result={"status":"error","reason":type(exc).__name__}
                emit({"event":"result","variant":index,"result":result})
    except Exception as exc:
        emit({"event":"error","reason":type(exc).__name__})


if __name__=="__main__":
    main()
