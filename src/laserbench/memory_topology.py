"""Read-only, best-effort memory topology; no page-placement inference."""
from pathlib import Path
import re
import subprocess
import sys

from .cpu_scope import describe_cpu_scope


def cpu_list(value):
    result=set()
    for word in value.strip().split(","):
        if not word:
            continue
        if not re.fullmatch(r"[0-9]+(?:-[0-9]+)?",word):
            raise ValueError("invalid CPU list")
        a,_,b=word.partition("-")
        lo,hi=int(a),int(b or a)
        if not 0<=lo<=hi<=65535:
            raise ValueError("invalid CPU interval")
        result.update(range(lo,hi+1))
    return result


def read(path):
    try:
        return path.read_text(encoding="ascii").strip()
    except (OSError,UnicodeError):
        return None


def linux_nodes(root, affinity=None):
    nodes=[]
    for path in sorted(Path(root).glob("node[0-9]*"),key=lambda p:p.name):
        if not re.fullmatch(r"node[0-9]+",path.name):
            continue
        try:
            cpus=cpu_list(read(path/"cpulist") or "")
        except ValueError:
            cpus=None
        mem=read(path/"meminfo") or ""
        m=re.search(r"^Node\s+\d+\s+MemTotal:\s+(\d+)\s+kB$",mem,re.M)
        nodes.append({"node":int(path.name[4:]),"reported_cpu_count":len(cpus) if cpus is not None else None,
                      "allowed_cpu_count":len(cpus & affinity) if cpus is not None and affinity is not None else None,
                      "reported_memory_bytes":int(m.group(1))*1024 if m else None})
    return nodes or None


def linux_caches(root):
    seen=set()
    caches=[]
    for path in Path(root).glob("cpu[0-9]*/cache/index[0-9]*"):
        level,kind,size,shared=(read(path/k) for k in ("level","type","size","shared_cpu_list"))
        if level is None or not level.isdecimal() or kind not in ("Data","Instruction","Unified") or shared is None:
            continue
        m=re.fullmatch(r"(\d+)([KMG])",size or "")
        try:
            cpus=cpu_list(shared)
        except ValueError:
            continue
        if not m or not cpus:
            continue
        capacity=int(m.group(1))*1024**("KMG".index(m.group(2))+1)
        key=(int(level),kind,capacity,tuple(sorted(cpus)))
        if key in seen:
            continue
        seen.add(key)
        caches.append({"level":int(level),"kind":kind,"bytes":capacity,"shared_cpu_count":len(cpus)})
    return sorted(caches,key=lambda r:(r["level"],r["kind"],r["bytes"],r["shared_cpu_count"])) or None


def mac_caches():
    values={}
    for key in ("hw.l1dcachesize","hw.l1icachesize","hw.l2cachesize","hw.l3cachesize"):
        try:
            value=subprocess.check_output(["/usr/sbin/sysctl","-n",key],text=True,
                          stderr=subprocess.DEVNULL,timeout=3).strip()
            values[key]=int(value) if value.isdecimal() and int(value)>0 else None
        except (OSError,subprocess.SubprocessError,ValueError):
            values[key]=None
    return values


def topology():
    scope=describe_cpu_scope()
    result={"cpu_scope":scope,"numa_nodes":None,"cache_instances":None,
            "mac_cache_sysctls":None,"placement_verified":False,
            "topology_source":None}
    if sys.platform.startswith("linux"):
        import psutil
        try:
            affinity=set(psutil.Process().cpu_affinity())
        except (AttributeError,NotImplementedError,psutil.Error):
            affinity=None
        result.update(numa_nodes=linux_nodes("/sys/devices/system/node",affinity),
                      cache_instances=linux_caches("/sys/devices/system/cpu"),
                      topology_source="linux-sysfs")
    elif sys.platform=="darwin":
        result.update(mac_cache_sysctls=mac_caches(),topology_source="macos-sysctl")
    elif sys.platform=="win32":
        result["topology_source"]="windows-processor-groups-only"
    return result
