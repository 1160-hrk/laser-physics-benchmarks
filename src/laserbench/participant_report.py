"""Participant-facing local report from independently replayed evidence."""
from html import escape
from .ranking_snapshot import STYLE, number
from .local_web import CASES
from .participant_ranking_store import GROUPS


def e(value):
    return escape(str(value),quote=True)


def label(key):
    group,ident=key.split("/",1)
    if group=="memory":
        return "Streaming memory bandwidth · Standard"
    case,_,profile=ident.partition("-")
    return CASES[case]+" · "+profile.capitalize()


def value_text(value,unit):
    v=number(value)
    if v is None:
        return "Unavailable"
    if unit=="s":
        return f"{v*1000:,.3g} ms" if v<1 else f"{v:,.4g} s"
    if unit=="bytes/s":
        return f"{v/1e9:,.4g} GB/s"
    return f"{v:,.4g} {unit}"


def parallel_unit(key):
    return ("processes" if key.startswith("process/") else
            "workers" if key.startswith("memory/") else "requested threads")


def render_report(projection,alias):
    m=projection["machine"]
    metrics=projection["metrics"]
    valid=projection["valid"]
    expected=projection["expected"]
    sections=[]
    recommendations=[]
    detail=[]
    for group,title in (("core","Scientific computing"),("native","Native parallel"),
                        ("process","Process throughput"),("memory","Memory bandwidth")):
        rows=[]
        for key in GROUPS[group]:
            row=metrics[key]
            eligible=row["state"]=="valid"
            value=value_text(row.get("value") if eligible else None,row["unit"])
            rows.append('<div class="category-row"><span class="machine">'+e(label(key))+
                        '</span><span class="num">'+e(value)+'</span></div>')
            if group!="core":
                choice=row.get("choice") or {}
                if eligible and choice:
                    practical=str(choice["recommended"]["parallelism"])+" "+parallel_unit(key)
                    fastest=str(choice["fastest"]["parallelism"])
                    near=", ".join(map(str,choice["near_best_settings"]))
                    performance=value_text(choice["recommended"]["value"],row["unit"])
                else:
                    practical="Unavailable"
                    fastest=near=performance="—"
                recommendations.append("<tr><td>"+e(label(key))+"</td><td><strong>"+
                                       e(practical)+"</strong></td><td>"+e(performance)+
                                       "</td><td>"+e(fastest)+"</td><td>"+e(near)+"</td></tr>")
            detail.append("<tr><td>"+e(key)+"</td><td>"+e(row["state"])+
                          "</td><td>"+e(value)+"</td></tr>")
        sections.append('<section class="panel"><h3>'+e(title)+'</h3>'+"".join(rows)+'</section>')
    fields=(("Measurement commit",projection["commit"]),("Dependency lock",projection["lock_sha256"]),
            ("Evidence archive",projection["archive_sha256"]),("OS / architecture",
            m["system"]+" / "+m["architecture"]))
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">'
            '<title>LaserBench measurement results</title><style>'+STYLE+
            '.summary-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}'
            '.stat{font-size:27px;font-weight:750;color:var(--accent);overflow-wrap:anywhere}'
            '.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%}'
            'th,td{text-align:left;padding:10px 8px;border-bottom:1px solid var(--line);vertical-align:top}'
            'th{color:var(--muted);font-size:12px}td{font-size:14px}'
            '@media(max-width:520px){.summary-grid{grid-template-columns:1fr}}'
            '</style></head><body><main><header><div class="eyebrow">LaserBench · '+e(projection["protocol"])+'</div>'
            '<h1>Measurement results</h1><p><strong>'+e(alias)+'</strong> · '+e(m["cpu_model"])+
            '</p><p class="context">'+e(f"{m['ram_bytes']/2**30:,.1f} GiB")+
            ' RAM · '+e(m["logical_cpus"])+' logical CPUs · '+e(m["system"])+'</p></header>'
            '<div class="summary-grid"><section class="panel"><small>Validated metrics</small>'
            '<div class="stat">'+e(f"{valid}/{expected}")+'</div></section>'
            '<section class="panel"><small>Measurement wall time</small><div class="stat">'+
            e(f"{projection['reported_wall_s']:.1f} s")+'</div></section>'
            '<section class="panel"><small>CPU search limit</small><div class="stat">'+
            e(projection["cpu_scope"]["search_cpu_limit"])+'</div></section></div>'
            '<p class="context">Measurement time excludes first-time setup and registration. '
            'Local validated results; no relative score before comparison with the pinned reference.</p>'
            '<section class="subsection"><h2>Recommended parallel settings</h2>'
            '<p class="muted">Smallest confirmed setting delivering at least 95% of best confirmed rate '
            'for the exact measured workload. Thread requests are not verified active thread counts.</p>'
            '<div class="panel scroll"><table><thead><tr><th>Workload</th><th>Practical setting</th>'
            '<th>Practical performance</th><th>Fastest setting (count)</th><th>Near-best settings</th>'
            '</tr></thead><tbody>'+"".join(recommendations)+'</tbody></table></div>'
            '<p class="legend">Near-best settings are discrete tested values, not a confidence interval. '
            'Incomplete searches are not ranked and no recommendation is presented as validated.</p></section>'
            '<section class="subsection"><h2>Measured performance</h2><div class="categories">'+
            "".join(sections)+'</div><p class="legend">Best validated values. Scientific computing uses '
            'one requested native thread. Memory bandwidth is logical bytes transferred per second.</p></section>'
            '<details class="subsection"><summary>Technical details and provenance</summary><dl>'+
            "".join("<dt>"+e(k)+"</dt><dd><code>"+e(v)+"</code></dd>" for k,v in fields)+
            '</dl><div class="scroll"><table><thead><tr><th>Metric</th><th>State</th><th>Value</th></tr></thead><tbody>'+
            "".join(detail)+'</tbody></table></div><p>Original report and raw evidence remain in the local run directory.</p></details>'
            '<p class="context">Return to the launcher to approve optional registration or keep results local.</p>'
            '</main></body></html>')
