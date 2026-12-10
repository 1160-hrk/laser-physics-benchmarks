"""Isolated twelve-metric participant series using shared transactional storage."""
from functools import partial
from pathlib import Path
import math

from . import adaptive_store as store
from .comparison import require
from .adaptive_validation import safe_value
from .participant_validation import inspect,KIND
from .participant_pilot import CORE,NATIVE,PROTOCOL

APPLICATION_ID=0x4C425052
DEFAULT_DB=Path("results/participant-ranking.sqlite3")
GROUPS={
    "core":tuple(f"core/{i}-{p}" for i,p in CORE),
    "native":tuple(f"native/{i}-{p}" for i,p in NATIVE),
    "process":("process/QD02-quick",),
    "memory":("memory/standard",),
}
KEYS=frozenset(k for keys in GROUPS.values() for k in keys)


def aggregate(values):
    return {"valid":sum(v is not None for v in values),"expected":len(values),
            "index":math.exp(math.fsum(math.log(v) for v in values)/len(values))
                    if all(v is not None for v in values) else None}


def compare_projections(reference,candidate):
    require(reference["kind"]==candidate["kind"]==KIND
            and reference["protocol"]==candidate["protocol"]==PROTOCOL
            and reference["revision"]==candidate["revision"]==1
            and reference["commit"]==candidate["commit"]
            and reference["lock_sha256"]==candidate["lock_sha256"]
            and set(reference["metrics"])==set(candidate["metrics"])==KEYS,
            "incompatible participant projections")
    indices={}
    for key in sorted(KEYS):
        a,b=reference["metrics"][key],candidate["metrics"][key]
        require(a["unit"]==b["unit"] and a["direction"]==b["direction"]
                and a["direction"] in ("lower","higher"),"metric contract mismatch")
        index=None
        if a["state"]==b["state"]=="valid" and safe_value(a["value"]) is not None and safe_value(b["value"]) is not None:
            index=1000*(a["value"]/b["value"] if a["direction"]=="lower" else b["value"]/a["value"])
        indices[key]=index
    groups={name:aggregate([indices[k] for k in keys]) for name,keys in GROUPS.items()}
    # Equal group weighting, not an accidental weighting by workload count.
    # Expose all constituent categories; do not rank incomplete coverage.
    overall=aggregate([r["index"] for r in groups.values()])
    groups["overall"]=overall
    return {"kind":"participant-comparison","revision":1,"scored":False,
            "reference_archive_sha256":reference["archive_sha256"],
            "candidate_archive_sha256":candidate["archive_sha256"],
            "indices":indices,"groups":groups}


CONTRACT=store.StoreContract(APPLICATION_ID,"participant-ranking",len(KEYS),inspect,compare_projections)
database=partial(store.database,contract=CONTRACT)
config=store.config
read_raw=store.read_raw
project=partial(store.project,contract=CONTRACT)
initialize=partial(store.initialize,contract=CONTRACT)
preview=partial(store.preview,contract=CONTRACT)
confirm_checked=partial(store.confirm_checked,contract=CONTRACT)
board=partial(store.board,contract=CONTRACT)
