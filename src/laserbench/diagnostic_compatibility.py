"""Explicit, narrow review of the Stage 87/88 diagnostic repair contracts.

No wildcard revisions, ancestor inference, arbitrary user policy files or
provenance rewriting. The policy groups measurements, not scores, and
does not claim the same candidate grids or hardware state.
"""
POLICY = "stage87-stage88-coverage-v1"
STAGE87 = "0782032918d1595b6880aa49ad79ccdf6917d5e4"
STAGE88 = "9badcf691077b0b0c1816eaa9974b80d190dc60e"
LOCK = "442183e9a5329884f16e09b28d01a682de1e588fe5f31b3e770d8d080ba39bb5"
COMMITS = (STAGE87, STAGE88)


def validate_policy(policy):
    if policy is not None and policy != POLICY:
        raise ValueError("unknown reviewed diagnostic compatibility policy")


def reviewed_scope(row):
    """Only the four physically repaired workload contracts are in scope."""
    p = row["provenance"]
    if p["commit"] not in COMMITS or p["lock_sha256"] != LOCK:
        return False
    if p["runtime_profile"] != "uv-default" or p["python"] != "3.12.16":
        return False
    w = row["workload"]
    c = w.get("case") or {}
    params = c.get("parameters") or {}
    if row["kind"] == "native-size-map":
        return (row.get("source_revision")==1 and c.get("id") == "NM01" and c.get("profile") == "custom"
                and params.get("n") == 4096
                and row["metric"] == "single-job compute latency"
                and row["unit"] == "s" and row["higher_is_better"] is False)
    if (row["kind"] != "hybrid-size-map"
            or row.get("source_revision")!=(1 if p["commit"]==STAGE87 else 2)
            or w.get("protocol") != "warm-fixed-input-batch-wall-v2"
            or w.get("screen_seconds") != 1 or w.get("confirm_seconds") != 3
            or row["metric"] != "warm validated job throughput"
            or row["unit"] != "jobs/s" or row["higher_is_better"] is not True):
        return False
    return (
        (c.get("profile") == "custom" and c.get("id") in ("NM01", "NM02")
         and params.get("n") == 512)
        or (c.get("profile") == "custom-tdse" and c.get("id") == "QD01"
            and params.get("n") == 128 and params.get("bandwidth") == 30.
            and params.get("duration") == 4. and params.get("method") == "radau-csc"
            and "model" not in params)
    )


def comparison_contract(row, policy=None):
    validate_policy(policy)
    result = {k: row[k] for k in ("kind", "workload", "metric", "unit",
                                    "higher_is_better", "provenance")}
    if row["kind"] == "blas-environment-map":
        result["backend_family"] = row["backend_family"]
    if policy == POLICY and reviewed_scope(row):
        # Keep actual commits on every member and source. A comparison
        # contract has a separate reviewed source set, not a fake commit.
        result["provenance"] = {k: v for k, v in row["provenance"].items()
                                if k != "commit"}
        result["reviewed_source_set"] = {"policy": POLICY, "commits": list(COMMITS)}
    return result
