"""Dependency-free, escaped offline SVG charts for calibration reports."""
from html import escape
import math

MAX_POINTS=120
COLORS=("#2563eb","#0f766e","#9333ea")


def number(value,zero=False):
    if type(value) not in (float,int):
        return None
    try:
        return float(value) if math.isfinite(value) and (value>=0 if zero else value>0) else None
    except OverflowError:
        return None


def fmt(value):
    return f"{value:.4g}"


def label(value):
    return escape(str(value)[:120],quote=True)


def panel(title,body,note=""):
    return ('<section class="viz"><h2>'+label(title)+'</h2>'+body+
            ('<p class="viz-note">'+escape(str(note),quote=True)+'</p>' if note else '')+'</section>')


def svg(title,width,height,body):
    return (f'<svg role="img" aria-label="{label(title)}" viewBox="0 0 {width} {height}" '
            'xmlns="http://www.w3.org/2000/svg"><title>'+label(title)+'</title>'+body+'</svg>')


def bars(title,rows,series,unit,baseline=None,note=""):
    """Grouped horizontal bars; no numeric bar for missing/invalid values."""
    rows=rows[:MAX_POINTS]
    if not rows or not any(number(r.get(k),True) is not None for r in rows for k,_ in series):
        return ""
    ceiling=max([number(r.get(k),True) or 0. for r in rows for k,_ in series]+[baseline or 0.,1e-30])
    x0=185
    plot=440
    row_h=26+18*(len(series)-1)
    top=38
    height=top+row_h*len(rows)+35
    parts=[]
    for i,(key,name) in enumerate(series):
        x=15+230*i
        parts.append(f'<rect x="{x}" y="8" width="11" height="11" fill="{COLORS[i]}"/>'
                     f'<text x="{x+17}" y="18">{label(name)}</text>')
    for tick in range(5):
        x=x0+plot*tick/4
        parts.append(f'<line x1="{x:.2f}" y1="{top}" x2="{x:.2f}" y2="{height-28}" class="gridline"/>'
                     f'<text x="{x:.2f}" y="{height-10}" text-anchor="middle">{fmt(ceiling*(tick/4))}</text>')
    if baseline is not None:
        x=x0+plot*baseline/ceiling
        parts.append(f'<line x1="{x:.2f}" y1="{top-5}" x2="{x:.2f}" y2="{height-28}" class="baseline"/>')
    for j,r in enumerate(rows):
        y=top+j*row_h
        name=str(r["label"])
        short=name if len(name)<=24 else name[:21]+"..."
        parts.append(f'<text x="8" y="{y+14}"><title>{label(name)}</title>{label(short)}</text>')
        for i,(key,_) in enumerate(series):
            value=number(r.get(key),True)
            by=y+i*18
            if value is None:
                parts.append(f'<text x="{x0+4}" y="{by+13}" class="muted">n/a</text>')
                continue
            w=plot*(value/ceiling)
            parts.append(f'<rect x="{x0}" y="{by+1}" width="{w:.3f}" height="14" rx="2" fill="{COLORS[i]}">'
                         f'<title>{label(r["label"])}: {fmt(value)} {label(unit)}</title></rect>'
                         f'<text x="{x0+w+5:.3f}" y="{by+13}">{fmt(value)}</text>')
    return panel(title,svg(title,760,height,"".join(parts)),note+" | Unit: "+unit if note else "Unit: "+unit)


def time_plot(title,points,unit,note,intervals=False):
    """Use actual active-time coordinates, break lines at missing samples/segments."""
    points=points[:MAX_POINTS]
    valid=[(x,y) for x,y,_,_ in points if number(x,True) is not None and number(y,True) is not None]
    if not valid:
        return ""
    xmax=max(x for x,_ in valid) or 1.
    ymax=max(y for _,y in valid) or 1.
    w,h=760,245
    left,top,pw,ph=70,18,660,185
    def xy(x,y):
        return left+pw*(x/xmax),top+ph*(1-y/ymax)
    parts=[]
    for i in range(5):
        y=top+ph*(1-i/4)
        x=left+pw*i/4
        parts.append(f'<line x1="{left}" y1="{y:.2f}" x2="{left+pw}" y2="{y:.2f}" class="gridline"/>'
                     f'<text x="{left-7}" y="{y+4:.2f}" text-anchor="end">{fmt(ymax*(i/4))}</text>'
                     f'<text x="{x:.2f}" y="{top+ph+19}" text-anchor="middle">{fmt(xmax*(i/4))}</text>')
    parts.append(f'<text x="{left+pw/2}" y="240" text-anchor="middle">Active time (s)</text>')
    previous=None
    for x,y,segment,start in points:
        if number(x,True) is None or number(y,True) is None:
            previous=None
            continue
        px,py=xy(x,y)
        if intervals and number(start,True) is not None and 0<=start<=x:
            sx,_=xy(start,y)
            parts.append(f'<line x1="{sx:.2f}" y1="{py:.2f}" x2="{px:.2f}" y2="{py:.2f}" class="trend"/>')
        elif not intervals and previous is not None and previous[2]==segment and x>=previous[0]:
            qx,qy=xy(previous[0],previous[1])
            parts.append(f'<line x1="{qx:.2f}" y1="{qy:.2f}" x2="{px:.2f}" y2="{py:.2f}" class="trend"/>')
        parts.append(f'<circle cx="{px:.2f}" cy="{py:.2f}" r="3" fill="{COLORS[0]}">'
                     f'<title>{fmt(x)} s: {fmt(y)} {label(unit)}</title></circle>')
        previous=(x,y,segment)
    return panel(title,svg(title,w,h,"".join(parts)),note+" | Unit: "+unit)


def comparison_charts(obj):
    out=[]
    rows=obj["rows"]
    profiles=sorted({str(r.get("profile","unknown")) for r in rows if isinstance(r,dict)})
    for profile in profiles:
        selected=[r for r in rows if isinstance(r,dict) and r.get("profile")==profile]
        if obj.get("source_kind")=="single":
            data=[{"label":r.get("id"),"index":number(r.get("relative_index"))
                   if r.get("reason") is None and profile!="smoke" else None} for r in selected]
            out.append(bars("Case relative indices — "+profile,data,[("index","Candidate")],"index",1000,
                            "Dashed reference = 1000. Missing or incompatible results are not zero."))
            agg=[{"label":r.get("group"),"index":number(r.get("relative_index"))
                  if type(r.get("matched")) is int and r["matched"]==r.get("expected") else None}
                 for r in obj["aggregates"] if isinstance(r,dict) and r.get("profile")==profile]
            out.append(bars("Complete-group indices — "+profile,agg,[("index","Candidate")],"index",1000,
                            "Geometric means from the saved comparison; incomplete groups remain unavailable."))
        elif obj.get("source_kind")=="parallel":
            data=[]
            for r in selected:
                row={"label":str(r.get("workers"))}
                if r.get("workers")=="auto":
                    row["label"]+=" ("+str(r.get("reference_workers"))+"/"+str(r.get("candidate_workers"))+")"
                if r.get("reason") is None and profile!="smoke" and number(r.get("relative_index")) is not None:
                    for key in ("reference","candidate","reference_speedup","candidate_speedup",
                                "reference_parallel_efficiency","candidate_parallel_efficiency"):
                        row[key]=number(r.get(key))
                data.append(row)
            out.append(bars("Matched throughput — "+profile,data,
                            [("reference","Reference"),("candidate","Candidate")],"jobs/s",note="Auto label: reference/candidate workers; whole-machine capacity."))
            out.append(bars("Within-machine speedup — "+profile,data,
                            [("reference_speedup","Reference"),("candidate_speedup","Candidate")],"Qp/Q1"))
            efficiency=[{**r,"reference_pct":100*r["reference_parallel_efficiency"] if r.get("reference_parallel_efficiency") is not None else None,
                         "candidate_pct":100*r["candidate_parallel_efficiency"] if r.get("candidate_parallel_efficiency") is not None else None} for r in data]
            out.append(bars("Parallel efficiency — "+profile,efficiency,
                            [("reference_pct","Reference"),("candidate_pct","Candidate")],"%",100,
                            "Dashed line = ideal linear scaling; values can exceed 100%."))
    return "".join(out)


def parallel_charts(obj):
    out=[]
    for row in obj["configurations"][:20]:
        if not isinstance(row,dict):
            continue
        tag=str(row.get("requested_workers"))+" workers (requested)"
        windows=row.get("rolling_windows")
        if isinstance(windows,list):
            points=[]
            for r in windows[:20]:
                if not isinstance(r,dict):
                    continue
                end,dt=number(r.get("end_elapsed_s"),True),number(r.get("elapsed_s"))
                rate=number(r.get("valid_jobs_per_s"),True)
                valid=r.get("valid_jobs")
                if end is None or dt is None or end<dt-1e-9 or type(valid) is not int or valid<0 or rate is None or not math.isclose(rate,valid/dt,rel_tol=1e-9):
                    continue
                points.append((end,rate,None,max(0.,end-dt)))
            out.append(time_plot("Observed throughput — "+tag,points,"jobs/s",
                "Grouped batch intervals, not continuous instantaneous rate. Failed/capped/resumed runs are diagnostic; active time excludes downtime and checkpoint gaps.",True))
        monitor=row.get("resource_monitor")
        if not isinstance(monitor,dict) or not isinstance(monitor.get("samples"),list):
            continue
        for key,title in (("worker_rss_sum_bytes","Observed sum of worker RSS"),
                          ("system_available_bytes","Available system RAM")):
            points=[]
            for sample in monitor["samples"][:MAX_POINTS]:
                if not isinstance(sample,dict):
                    points.append((None,None,None,None))
                    continue
                value=number(sample.get(key),True)
                points.append((number(sample.get("active_s"),True),
                               value/1024**3 if value is not None else None,sample.get("segment"),None))
            out.append(time_plot(title+" — "+tag,points,"GiB",
                 "Batch-boundary samples; gaps and segment changes break lines. RSS is not peak tree memory. Temperature and electrical power are not measured."))
    return "".join(out)


def render_charts(obj):
    if obj.get("kind")=="comparison":
        return comparison_charts(obj)
    if obj.get("kind")=="parallel":
        return parallel_charts(obj)
    return ""
