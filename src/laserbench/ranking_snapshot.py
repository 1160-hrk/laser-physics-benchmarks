"""Offline ranking presentation only; never changes scores or server state."""
from html import escape
from math import isfinite
from .leaderboard import LABELS

STYLE="""
:root{color-scheme:light dark;--bg:#f3f5f8;--panel:#fff;--ink:#192b3b;--muted:#566779;--line:#dce3ea;--accent:#236a83}
@media(prefers-color-scheme:dark){:root{--bg:#111820;--panel:#1b2630;--ink:#edf3f7;--muted:#a9bac8;--line:#374653;--accent:#79bdcf}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,sans-serif}
main{max-width:1120px;margin:auto;padding:32px 20px 48px}h1{font-size:30px;line-height:1.2;margin:8px 0}h2{font-size:20px;margin:0 0 6px}h3{font-size:15px;margin:0 0 8px}
p{margin:6px 0}.muted,small{color:var(--muted)}.eyebrow{font-size:11px;font-weight:700;letter-spacing:.12em;text-transform:uppercase;color:var(--muted)}
.panel{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:20px;margin:16px 0;min-width:0}
.twocol,.categories{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}.twocol .panel,.categories .panel{margin:0}
.entry{display:grid;grid-template-columns:2.2rem minmax(0,1fr) auto;gap:10px;align-items:start;padding:12px 0;border-bottom:1px solid var(--line)}
.entry:last-child{border-bottom:0}.rank{font-size:15px;font-weight:600;color:var(--muted);padding-top:5px}
.machine{font-weight:650;overflow-wrap:anywhere}.hardware{font-size:12px;color:var(--muted);overflow-wrap:anywhere}
.score{font-size:24px;font-weight:700;text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.bar{height:8px;background:var(--line);border-radius:3px;position:relative;overflow:hidden;margin:8px 0 2px}
.fill{height:100%;background:var(--accent);border-radius:3px}.baseline{position:absolute;top:0;bottom:0;border-left:2px solid var(--ink)}
.legend{font-size:12px;color:var(--muted);margin-top:10px}.ref{font-size:11px;color:var(--muted);font-weight:500}
.category-row{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:4px 8px;padding:8px 0;border-bottom:1px solid var(--line)}
.category-row:last-child{border-bottom:0}.category-row .bar{grid-column:1/-1;margin:0}.num{font-variant-numeric:tabular-nums;font-weight:650;white-space:nowrap}
details{margin:12px 0}summary{cursor:pointer;font-weight:600}dl{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,2fr);gap:5px 12px}
dt{color:var(--muted)}dd{margin:0;overflow-wrap:anywhere}code{overflow-wrap:anywhere}ul{padding-left:20px}
nav{display:flex;flex-wrap:wrap;gap:14px;margin:14px 0}a{color:var(--accent)}
@media(max-width:760px){main{padding:20px 12px}.twocol,.categories{grid-template-columns:1fr}.panel{padding:14px}.score{font-size:21px}}
"""


def e(value):
    return escape(str(value),quote=True)


def number(value):
    if type(value) not in (float,int) or not isfinite(value) or value<0:
        return None
    return value


def fmt(value):
    value=number(value)
    return "—" if value is None else f"{value:,.1f}"


def scale(values):
    return max([1000]+[v for v in map(number,values) if v is not None])


def bar(value,maximum):
    value=number(value)
    if value is None:
        return '<small>Unavailable / ineligible</small>'
    # Only validated numeric strings enter CSS; aliases never do.
    return ('<div class="bar" role="img" aria-label="'+e(fmt(value)+'; reference 1000')+'">'
            '<div class="fill" style="width:'+format(100*value/maximum,".6f")+'%"></div>'
            '<div class="baseline" style="left:'+format(100*1000/maximum,".6f")+'%"></div></div>')


def ordered(rows,key):
    return sorted(rows,key=lambda row:(number(row.get(key)) is None,
                                      -(number(row.get(key)) or 0),str(row["alias"]).casefold()))


def overview(rows,metric,reference):
    key=metric+"_index"
    maximum=scale(r.get(key) for r in rows)
    html=[]
    for row in ordered(rows,key):
        value=number(row.get(key))
        machine=row["machine"]
        rank=row.get(metric+"_rank") if value is not None else None
        hardware=e(machine["cpu_model"])+" · "+e(fmt(machine["ram_bytes"]/2**30))+" GiB"
        if metric=="auto":
            hardware+=" · "+e(row["auto"]["workers"] if row.get("auto") else "—")+" workers"
        else:
            hardware+=" · "+e(machine["logical_cpus"])+" logical CPUs"
        html.append('<div class="entry"><div class="rank">'+e(rank if rank is not None else "—")+
                    '</div><div><div class="machine">'+e(row["alias"])+
                    (' <span class="ref">REFERENCE</span>' if row["alias"]==reference else '')+
                    '</div><div class="hardware">'+hardware+'</div>'+bar(value,maximum)+
                    '</div><div class="score">'+e(fmt(value))+'</div></div>')
    return "".join(html)


def categories(rows):
    panels=[]
    for key in sorted({k for row in rows for k in row["category_indices"]}):
        value=lambda row:number(row["category_indices"].get(key))
        maximum=scale(value(r) for r in rows)
        items=[]
        for row in sorted(rows,key=lambda r:(value(r) is None,-(value(r) or 0),r["alias"].casefold())):
            items.append('<div class="category-row"><span class="machine">'+e(row["alias"])+
                         '</span><span class="num">'+e(fmt(value(row)))+'</span>'+bar(value(row),maximum)+'</div>')
        panels.append('<section class="panel"><h3>'+e(LABELS.get(key,key))+'</h3>'+"".join(items)+'</section>')
    return "".join(panels)


def provenance(board):
    fields=(("Reference",board["reference_alias"]),("Reference bundle",board["reference_bundle_sha256"]),
            ("Reference commit",board["commit"]),("Series",board["series_id"] or "Exact commit only"),
            ("Series digest",board["series_sha256"] or "Not applicable"),("Dependency lock",board["lock_sha256"]))
    body="<dl>"+"".join("<dt>"+e(k)+"</dt><dd><code>"+e(v)+"</code></dd>" for k,v in fields)+"</dl>"
    for row in board["entries"]:
        m=row["machine"]
        conditions=row["conditions"]
        items=(("CPU",m["cpu_model"]),("OS / architecture",m["system"]+" / "+m["architecture"]),
               ("Commit",row["commit"]),("Bundle digest",row["bundle_sha256"]),
               ("Power / mode",conditions["ac"]+" / "+conditions["power_mode"]),
               ("Native pools unobserved",len(row["native_pools_unobserved"])))
        body+="<details><summary>"+e(row["alias"])+"</summary><dl>"+"".join(
            "<dt>"+e(k)+"</dt><dd>"+e(v)+"</dd>" for k,v in items)+"</dl></details>"
    if board["excluded"]:
        body+="<h3>Excluded submissions</h3><ul>"+"".join(
            "<li>"+e(r["alias"])+": "+e(r["reason"])+"</li>" for r in board["excluded"])+"</ul>"
    body+="<h3>Scope and limitations</h3><ul>"+"".join("<li>"+e(x)+"</li>" for x in board["limitations"])+"</ul>"
    return body


def render_snapshot(board,stamp):
    rows=board["entries"]
    ref=board["reference_alias"]
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">'
            '<title>LaserBench ranking</title><style>'+STYLE+'</style></head><body><main>'
            '<div class="eyebrow">Laser physics benchmarks · Lab preview</div><h1>Machine rankings</h1>'
            '<p class="muted">Snapshot retrieved '+e(stamp)+'. To refresh, launch View Rankings again.</p>'
            '<p><strong>'+e(len(rows))+' machines / aliases</strong> · Reference: <strong>'+e(ref)+
            ' = 1,000</strong> · Higher is faster</p>'
            '<p class="muted">Provisional, self-reported measurements. Best core run per alias; all scores use that run.</p>'
            '<nav aria-label="Sections"><a href="#overall">Overall</a><a href="#categories">Workload categories</a>'
            '<a href="#details">Technical details</a></nav>'
            '<div class="twocol" id="overall"><section class="panel"><h2>Core performance</h2>'
            '<p class="muted">16 Standard single-thread scientific workloads</p>'+overview(rows,"core",ref)+
            '<p class="legend">Bar marker: reference 1,000</p></section>'
            '<section class="panel"><h2>Parallel throughput</h2><p class="muted">Auto · independent QD02 Quick jobs/s</p>'+
            overview(rows,"auto",ref)+'<p class="legend">Bar marker: reference 1,000</p></section></div>'
            '<h2 id="categories" style="margin-top:28px">Performance by workload</h2>'
            '<p class="muted">Category indices; each panel uses its own scale with the same 1,000 reference marker.</p>'
            '<div class="categories" style="margin-top:12px">'+categories(rows)+'</div>'
            '<section class="panel" id="details"><details><summary>Technical details, provenance and limitations</summary>'+
            provenance(board)+'</details></section></main></body></html>')
