"""Reusable subprocesses, with explicit per-request timeout and teardown."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from queue import Queue,Empty
import subprocess
import sys
from threading import Thread
from time import perf_counter

from .registry import get_case
from .runner import THREAD_VARS


class ProtocolError(Exception):
    pass


class TDSEWarmupError(ProtocolError):
    """Retain numerical warmup evidence without exporting process identity."""
    def __init__(self, warmup):
        super().__init__("TDSE warmup validation failed")
        self.warmup = warmup


class WarmWorker:
    def __init__(self,case,timeout,fixed=False,threads=1):
        self.case=case
        if type(threads) is not int or threads < 1 or (not fixed and threads != 1):
            raise ValueError("invalid warm worker thread policy")
        if case.profile=="custom":
            from .custom_tuning import custom_case
            if not fixed or case.metadata()!=custom_case(case.id,case.parameters["n"],case.parameters.get("side")).metadata():
                raise ValueError("invalid custom warm worker contract")
        if case.profile=="custom-tdse":
            from .tdse_tuning import reconstruct
            if not fixed or case.metadata()!=reconstruct(case.parameters).metadata():
                raise ValueError("invalid custom TDSE warm worker contract")
        self.threads=threads
        self.timeout=timeout
        self.fixed=fixed
        self.messages=Queue()
        self.process=None
        self.reader=None
        self.compute_process=None

    def start(self):
        env=dict(os.environ)
        env.update({key:str(self.threads) for key in THREAD_VARS})
        env.update(OMP_DYNAMIC="FALSE",MKL_DYNAMIC="FALSE")
        group=({"creationflags":subprocess.CREATE_NEW_PROCESS_GROUP}
               if os.name=="nt" else {"start_new_session":True})
        start=perf_counter()
        cmd=[sys.executable,"-m","laserbench.warm_worker",self.case.id,self.case.profile]
        if self.fixed:
            cmd.append("--fixed")
        if self.case.id in ("NM01","NM02","NM04"):
            cmd.extend(["--threads",str(self.threads)])
        if self.case.profile=="custom":
            cmd.extend(["--custom-n",str(self.case.parameters["n"])])
            if "side" in self.case.parameters:
                cmd.extend(["--custom-side",str(self.case.parameters["side"])])
        if self.case.profile=="custom-tdse":
            params=self.case.parameters
            cmd.extend(["--threads",str(self.threads),"--custom-n",str(params["n"]),
                        "--tdse-bandwidth",str(params["bandwidth"]),"--tdse-duration",str(params["duration"]),
                        "--tdse-method",params["method"]])
            if "model" in params:
                cmd.extend(["--tdse-model",params["model"],"--tdse-coupling",str(params["coupling"])])
        self.process=subprocess.Popen(
            cmd,
            env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
            text=True,encoding="utf-8",errors="strict",bufsize=1,**group)
        self.reader=Thread(target=self._read,daemon=True)
        self.reader.start()
        ready=self._receive(self.timeout)
        if ready.get("event")!="ready" or not isinstance(ready.get("warmup"),dict):
            raise ProtocolError("worker startup protocol")
        warmup=ready["warmup"]
        if self.case.id in ("NM01","NM02","NM04") and (warmup.get("case")!=self.case.metadata() or
                (warmup.get("native_observation") or {}).get("requested_threads")!=self.threads):
            raise ProtocolError("hybrid warmup identity mismatch")
        if self.case.profile=="custom-tdse":
            from .tdse_tuning import sample
            obs=warmup.get("native_observation") or {}
            raw={**warmup,"requested_native_threads":self.threads,"requested_repeats":1,
                 "requested_warmup":False}
            if obs.get("requested_threads")!=self.threads or sample(self.case,raw,self.threads,warmup=False) is None:
                raise TDSEWarmupError(warmup)
        if warmup.get("status")!="passed":
            raise ProtocolError("worker warmup failed")
        # A venv launcher can have a different PID from the actual interpreter.
        # Resolve and retain a psutil handle privately; do not journal the PID.
        import psutil
        pid=ready.get("compute_pid")
        if type(pid) is not int or pid<=0:
            raise ProtocolError("missing compute process identity")
        try:
            candidate=psutil.Process(pid)
            launcher=psutil.Process(self.process.pid)
            if candidate.pid!=launcher.pid and launcher.pid not in [p.pid for p in candidate.parents()]:
                raise ProtocolError("compute process is not launcher or descendant")
            self.compute_process=candidate
        except (psutil.Error,OSError):
            # Missing permission or process observation does not invalidate numerical results.
            self.compute_process=None
        return {"startup_wall_s":perf_counter()-start,
                "warmup":warmup}

    def _read(self):
        try:
            for line in self.process.stdout:
                self.messages.put(json.loads(line))
        except (OSError,ValueError,UnicodeError):
            pass
        finally:
            self.messages.put(None)

    def _receive(self,timeout):
        try:
            value=self.messages.get(timeout=timeout)
        except Empty:
            raise TimeoutError("warm worker response timeout") from None
        if not isinstance(value,dict):
            raise ProtocolError("worker exited or invalid protocol")
        return value

    def run(self,index):
        case=self.case if self.fixed else get_case(self.case.id,self.case.profile,variant=index)
        started=perf_counter()
        try:
            self.process.stdin.write(json.dumps({"variant":index})+"\n")
            self.process.stdin.flush()
            remaining=self.timeout-(perf_counter()-started)
            if remaining<=0:
                raise TimeoutError()
            message=self._receive(remaining)
            if message.get("event")!="result" or message.get("variant")!=index:
                raise ProtocolError("unexpected result")
            result=message.get("result")
            if not isinstance(result,dict) or result.get("status") not in ("passed","invalid","error"):
                raise ProtocolError("invalid result")
            if result["status"]=="passed" and result.get("case")!=case.metadata():
                raise ProtocolError("worker case mismatch")
        except TimeoutError:
            result={"status":"timeout","reason":"warm_job_timeout"}
            self.close(kill=True)
        except (OSError,ValueError,ProtocolError):
            result={"status":"error","reason":"warm_worker_protocol_or_exit"}
            self.close(kill=True)
        return {**result,"case":case.metadata(),"requested_native_threads":self.threads,
                "requested_repeats":1,"requested_warmup":False,
                "worker_wall_s":perf_counter()-started,"timeout_s":self.timeout}

    def kill_compute_process(self):
        import psutil
        proc=self.compute_process
        if proc is not None and proc.pid!=self.process.pid:
            try:
                proc.kill()  # psutil checks PID reuse before signaling.
            except (psutil.Error,OSError):
                pass

    def close(self,kill=False):
        p=self.process
        if p is None:
            return
        try:
            if kill:
                self.kill_compute_process()
                if p.poll() is None:
                    p.kill()
            if p.stdin and not p.stdin.closed:
                try:
                    p.stdin.close()
                except OSError:
                    pass
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.kill_compute_process()
                p.kill()
                p.wait()
        finally:
            if self.reader is not None:
                self.reader.join(timeout=5)
            if p.stdout and not p.stdout.closed:
                p.stdout.close()


class WarmPool:
    """One reusable child per slot; no timed imports, no hidden retries."""
    def __init__(self,case,workers,timeout,fixed=False,threads=1):
        self.workers=[WarmWorker(case,timeout,fixed=fixed,threads=threads) for _ in range(workers)]
        self.executor=None
        self.startup=None

    def __enter__(self):
        self.executor=ThreadPoolExecutor(max_workers=len(self.workers))
        start=perf_counter()
        try:
            futures=[self.executor.submit(w.start) for w in self.workers]
            records=[f.result() for f in futures]
            self.startup={"pool_startup_wall_s":perf_counter()-start,
                          "workers":records}
            return self
        except BaseException:
            self.executor.shutdown(wait=True,cancel_futures=True)
            for w in self.workers:
                w.close(kill=True)
            raise

    def batch(self,ids,timeout=None):
        if timeout is not None:
            if timeout<=0:
                raise ValueError("positive batch timeout required")
            for w in self.workers:
                w.timeout=timeout
        # Preserve the original batch barrier and fixed variant order.
        futures=[self.executor.submit(w.run,i) for w,i in zip(self.workers,ids)]
        return [f.result() for f in futures]

    def __exit__(self,*exc):
        self.executor.shutdown(wait=True,cancel_futures=True)
        for w in self.workers:
            w.close(kill=exc[0] is not None)
