"""Offline ranking presentation only; never changes scores or server state."""
from html import escape
from math import isfinite
from .leaderboard import LABELS

STYLE="""
:root{color-scheme:light dark;--bg:#f5f6f8;--panel:#fff;--ink:#142537;--muted:#5d6a79;--line:#dce2e8;--track:#e8edf1;--accent:#185a79;--secondary:#8196a6}
@media(prefers-color-scheme:dark){:root{--bg:#111820;--panel:#1b2630;--ink:#eef3f7;--muted:#a9bac8;--line:#374653;--track:#30404c;--accent:#80c4de;--secondary:#8ca1b2}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.45 system-ui,sans-serif}
main{max-width:1080px;margin:auto;padding:36px 24px 48px}h1{font-size:30px;line-height:1.15;letter-spacing:-.035em;margin:6px 0 8px}h2{font-size:19px;margin:0 0 4px}h3{font-size:15px;margin:0 0 8px}
p{margin:4px 0}.muted,small{color:var(--muted)}.eyebrow{font-size:11px;font-weight:650;letter-spacing:.12em;text-transform:uppercase;color:var(--muted)}
header{margin-bottom:24px}.context{font-size:13px;color:var(--muted)}.context strong{color:var(--ink)}
.panel{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:20px;min-width:0}
.ranking-layout{display:grid;grid-template-columns:minmax(0,2.25fr) minmax(0,1fr);gap:20px;align-items:start}
.primary{padding:24px;border-top:3px solid var(--accent)}.primary h2{font-size:24px;letter-spacing:-.025em}
.secondary{background:transparent;border:0;border-left:1px solid var(--line);border-radius:0;padding:14px 0 14px 18px}
.secondary h2{font-size:16px}.secondary .muted{font-size:12px}
.entry{display:grid;grid-template-columns:2.2rem minmax(0,1fr) auto;gap:10px;align-items:start;padding:15px 0;border-bottom:1px solid var(--line)}
.entry:last-of-type{border-bottom:0}.rank{font-size:16px;font-weight:600;color:var(--muted);padding-top:3px}
.machine{font-weight:650;overflow-wrap:anywhere}.hardware{font-size:12px;color:var(--muted);overflow-wrap:anywhere;margin-top:3px}
.primary .machine{font-size:17px}.score{font-size:30px;line-height:1.1;letter-spacing:-.035em;font-weight:750;text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.primary .score{color:var(--accent)}.secondary .score{font-size:18px;letter-spacing:0;font-weight:650;color:var(--ink)}
.secondary .entry{grid-template-columns:1.3rem minmax(0,1fr) auto;gap:7px;padding:12px 0}.secondary .machine{font-size:13px}.secondary .rank{font-size:12px;padding-top:2px}
.bar{height:9px;background:var(--track);border-radius:4px;position:relative;overflow:hidden;margin:9px 0 2px}
.fill{height:100%;background:var(--accent);border-radius:4px}.baseline{position:absolute;top:0;bottom:0;border-left:2px solid var(--ink)}
.secondary .fill,.categories .fill{background:var(--secondary)}.secondary .bar,.categories .bar{height:5px}
.legend{font-size:11px;color:var(--muted);margin-top:10px}.ref{font-size:10px;color:var(--muted);font-weight:500;letter-spacing:.04em}
.subsection{border-top:1px solid var(--line);margin-top:24px;padding-top:14px}
.subsection>summary{font-size:15px;font-weight:600;color:var(--ink)}
.categories{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin-top:12px}
.category-row{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:4px 8px;padding:8px 0;border-bottom:1px solid var(--line)}
.category-row:last-child{border-bottom:0}.category-row .bar{grid-column:1/-1;margin:0}.num{font-variant-numeric:tabular-nums;font-weight:650;white-space:nowrap}
details{margin:12px 0}summary{cursor:pointer;font-weight:600}dl{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,2fr);gap:5px 12px}
dt{color:var(--muted)}dd{margin:0;overflow-wrap:anywhere}code{overflow-wrap:anywhere}ul{padding-left:20px}
@media(max-width:800px){main{padding:24px 14px}.ranking-layout{grid-template-columns:1fr;gap:8px}.secondary{border-left:0;padding:14px 4px}.primary{padding:18px}.score{font-size:26px}}
@media(max-width:520px){.categories{grid-template-columns:1fr}.entry{grid-template-columns:1.5rem minmax(0,1fr) auto;gap:6px}.primary .machine{font-size:15px}.score{font-size:23px}}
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
    return 1.05*max([1000]+[v for v in map(number,values) if v is not None])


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
            hardware=e(row["auto"]["workers"] if row.get("auto") else "—")+" workers"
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
            '<header><div class="eyebrow">LaserBench · Lab preview</div><h1>Machine rankings</h1>'
            '<p class="context"><strong>'+e(len(rows))+' entries</strong> · Reference: <strong>'+e(ref)+
            ' = 1,000</strong> · Higher is faster</p>'
            '<p class="context">Snapshot retrieved '+e(stamp)+'. To refresh, launch View Rankings again.</p></header>'
            '<div class="ranking-layout" id="overall"><section class="panel primary"><h2>Core performance</h2>'
            '<p class="muted">Overall ranking · 16 single-thread scientific workloads</p>'+overview(rows,"core",ref)+
            '<p class="legend">Bar marker: reference 1,000. Provisional, self-reported results.</p></section>'
            '<section class="secondary"><h2>Parallel throughput</h2><p class="muted">Independent Auto ranking · QD02 Quick</p>'+
            overview(rows,"auto",ref)+'<p class="legend">Bar marker: reference 1,000</p></section></div>'
            '<details class="subsection" id="categories"><summary>Performance by workload</summary>'
            '<p class="muted">Each category has its own scale with the same 1,000 reference marker.</p>'
            '<div class="categories">'+categories(rows)+'</div></details>'
            '<section id="details"><details class="subsection"><summary>Technical details, provenance and limitations</summary>'
            '<p class="muted">Best core run per alias; all scores use that run.</p>'+
            provenance(board)+'</details></section></main></body></html>')
