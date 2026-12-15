"""Descriptive independent-repeat evidence, separate from the choice policy."""
from statistics import median

from .comparison import positive

POLICY = "observed-repeat-envelope-v1"
FRACTION = 0.95


def setting_key(setting):
    return {k:v for k,v in setting.items() if k not in ("value","cpu_equivalent")}


def near(candidate, reference, higher):
    return candidate >= FRACTION*reference if higher else candidate*FRACTION <= reference


def repeatability(settings, preferred, higher, samples, sample_unit):
    """Classify observed envelopes, not confidence intervals or future rates.

    Compare each setting with all OTHER confirmed settings; comparing its
    worst sample with its own best would misclassify a single setting.
    FFT retains the pooled median objective and uses independent launch
    medians for the envelope, not correlated within-launch blocks.
    """
    count = {"fresh-confirmation":3,"independent-launch-median":2}.get(sample_unit)
    if not count or not settings or len(settings)!=len(samples):
        raise ValueError("missing repeat evidence")
    evidence=[]
    for s,values in zip(settings,samples):
        if (not positive(s.get("value")) or len(values)!=count
                or not all(positive(v) for v in values)
                or (sample_unit=="fresh-confirmation" and median(values)!=s["value"])):
            raise ValueError("invalid repeat evidence")
        lo,hi=min(values),max(values)
        spread=(hi-lo)/median(values)
        if spread!=0 and not positive(spread):
            raise ValueError("invalid repeat spread")
        evidence.append({"setting":setting_key(s),"value":s["value"],
                         "samples":list(values),"minimum":lo,"maximum":hi,
                         "relative_spread":spread})
    keys=[v["setting"] for v in evidence]
    if any(k in keys[:i] for i,k in enumerate(keys)):
        raise ValueError("duplicate repeat setting")
    if setting_key(preferred) not in keys:
        raise ValueError("preferred setting missing from repeat evidence")
    best=min(evidence,key=lambda v:-v["value"] if higher else v["value"])
    for i,v in enumerate(evidence):
        others=[u for j,u in enumerate(evidence) if i!=j]
        worst=v["minimum"] if higher else v["maximum"]
        optimistic=v["maximum"] if higher else v["minimum"]
        v["median_near_best"]=near(v["value"],best["value"],higher)
        if not others:
            v["observed_status"]="only_setting"
        else:
            strongest=max(u["maximum"] for u in others) if higher else min(u["minimum"] for u in others)
            weakest=max(u["minimum"] for u in others) if higher else min(u["maximum"] for u in others)
            v["observed_status"]=("within_95_across_observed_ranges" if near(worst,strongest,higher)
                                  else "outside_95_across_observed_ranges" if not near(optimistic,weakest,higher)
                                  else "sensitive_to_observed_variation")
    practical=evidence[keys.index(setting_key(preferred))]
    return {"policy":POLICY,"sample_unit":sample_unit,"independent_repeats":count,
            "settings":evidence,"preferred_status":practical["observed_status"],
            "preferred_relative_spread":practical["relative_spread"],
            "preferred_range":[practical["minimum"],practical["maximum"]]}


def group_separation(members, best_alias, higher):
    """Describe separation of the observed fastest-setting envelopes only."""
    if not best_alias or len(members)<2:
        return "not_assigned"
    chosen=[]
    for m in members:
        rep=m.get("repeatability") or {}
        key=setting_key(m["fastest"])
        matches=[v for v in rep.get("settings",[]) if v["setting"]==key]
        if len(matches)!=1:
            return "unavailable"
        chosen.append((m["alias"],matches[0],rep["sample_unit"]))
    if len({unit for _,_,unit in chosen})!=1:
        return "unavailable"
    best=next(v for alias,v,_ in chosen if alias==best_alias)
    others=[v for alias,v,_ in chosen if alias!=best_alias]
    separated=(all(best["minimum"]>v["maximum"] for v in others) if higher
               else all(best["maximum"]<v["minimum"] for v in others))
    return "observed_fastest_ranges_separated" if separated else "observed_fastest_ranges_not_separated"
