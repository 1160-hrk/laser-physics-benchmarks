"""Portable read-only snapshot: no live forms, links or network dependencies."""
from html import escape
from .adaptive_web import metric_options, index, fmt, is_participant, PARTICIPANT_GROUPS
from .ranking_snapshot import STYLE, bar, scale, number, fmt as score_text


def e(value):
    return escape(str(value), quote=True)


def render_snapshot(board, stamp):
    if is_participant(board):
        return render_participant(board, stamp)
    options = metric_options(board)
    label_series="participant" if is_participant(board) else "adaptive"
    head = ("<!doctype html><html lang='en'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width, initial-scale=1'>"
            "<meta http-equiv='Content-Security-Policy' content=\"default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'\">"
            "<title>LaserBench "+label_series+" ranking snapshot</title>"
            "<style>body{font:15px system-ui,sans-serif;margin:2rem;color:#172033;background:white}"
            "table{border-collapse:collapse}td,th{padding:.55rem;border-bottom:1px solid #ddd;text-align:left}"
            ".scroll{overflow:auto}small{color:#536275}</style></head><body>"
            "<h1>LaserBench "+label_series+" ranking</h1><p>Snapshot retrieved: " + e(stamp) +
            "</p><p>Reference: " + e(board["reference_alias"]) +
            " · index 1,000 · higher is faster. Latest accepted run per machine. "
            "Unavailable metrics are not zero. Refresh with View Rankings.</p>")
    for key, label in options.items():
        rows = sorted(board["entries"], key=lambda r: (index(r,key) is None,
                      -(index(r,key) or 0),r["alias"].casefold()))
        values = [index(r,key) for r in rows]
        head += ("<h2>" + e(label) + "</h2><div class='scroll'><table>"
                 "<thead><tr><th>Rank</th><th>Machine / CPU</th><th>Coverage (all metrics)</th>"
                 "<th>Index</th></tr></thead><tbody>")
        for row,value in zip(rows,values):
            rank = "—" if value is None else 1+sum(v is not None and v>value for v in values)
            head += ("<tr><td>"+e(rank)+"</td><td>"+e(row["alias"])+"<br><small>"+
                     e(row["machine"]["cpu_model"])+"</small></td><td>"+
                     e(f"{row['valid']}/{row['expected']}")+"</td><td>"+
                     e(fmt(value))+"</td></tr>")
        head += "</tbody></table></div>"
    return head + "<p>Provisional, self-reported evidence. Not a live dashboard.</p></body></html>"


def ranked(rows, key):
    return sorted(rows, key=lambda r: (number(index(r,key)) is None,
                  -(number(index(r,key)) or 0), r["alias"].casefold()))


def participant_overview(rows):
    ordered = ranked(rows, "overall")
    values = [number(index(r,"overall")) for r in ordered]
    maximum = scale(values)
    parts = []
    for row, value in zip(ordered, values):
        m = row["machine"]
        rank = "—" if value is None else 1+sum(v is not None and v>value for v in values)
        hardware = (e(m["cpu_model"])+" · "+e(f"{m['ram_bytes']/2**30:,.1f} GiB")
                    +" · "+e(m["logical_cpus"])+" logical CPUs")
        coverage = e(f"{row['valid']}/{row['expected']} metrics")
        parts.append('<div class="entry"><div class="rank">'+e(rank)+
                     '</div><div><div class="machine">'+e(row["alias"])+
                     (' <span class="ref">REFERENCE</span>' if row["reference"] else '')+
                     '</div><div class="hardware">'+hardware+' · '+coverage+'</div>'+
                     bar(value,maximum)+'</div><div class="score">'+e(score_text(value))+'</div></div>')
    return "".join(parts)


def participant_panel(rows, key, label):
    ordered = ranked(rows,key)
    maximum = scale(index(r,key) for r in ordered)
    parts = []
    for row in ordered:
        value = number(index(row,key))
        coverage = row["groups"].get(key)
        detail = (f"{coverage['valid']}/{coverage['expected']} comparable" if coverage else
                  ("1/1 comparable" if value is not None else "0/1 comparable"))
        parts.append('<div class="category-row"><span class="machine">'+e(row["alias"])+
                     '<br><small>'+e(detail)+'</small></span><span class="num">'+
                     e(score_text(value))+'</span>'+bar(value,maximum)+'</div>')
    return '<section class="panel"><h3>'+e(label)+'</h3>'+"".join(parts)+'</section>'


def render_participant(board, stamp):
    """Reuse legacy dashboard styling; consume the validated participant ranking indices."""
    rows = board["entries"]
    options = metric_options(board)
    categories = "".join(participant_panel(rows,key,label) for key,label in
                         PARTICIPANT_GROUPS.items() if key!="overall")
    workloads = "".join(participant_panel(rows,key,label) for key,label in
                        options.items() if "/" in key)
    fields = (("Reference archive",board["reference_archive_sha256"]),
              ("Measurement commit",board["commit"]),("Dependency lock",board["lock_sha256"]),
              ("Series digest",board["series_sha256"]))
    details = "<dl>"+"".join("<dt>"+e(k)+"</dt><dd><code>"+e(v)+"</code></dd>"
                              for k,v in fields)+"</dl>"
    for row in rows:
        details += ("<details><summary>"+e(row["alias"])+"</summary><p>Archive: <code>"+
                    e(row["archive_sha256"])+"</code></p><p>Received: "+
                    e(row["received_utc"] or "Pinned reference")+"</p></details>")
    details += "<ul>"+"".join("<li>"+e(v)+"</li>" for v in board["limitations"])+"</ul>"
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">'
            '<title>LaserBench participant ranking</title><style>'+STYLE+
            '.secondary .panel{margin:10px 0;padding:12px}.secondary .category-row{font-size:13px}'
            '</style></head><body><main><header><div class="eyebrow">LaserBench · Participant series</div>'
            '<h1>Machine rankings</h1><p class="context"><strong>'+e(len(rows))+
            ' entries</strong> · Reference: <strong>'+e(board["reference_alias"])+
            ' = 1,000</strong> · Higher is faster</p><p class="context">Snapshot retrieved '+e(stamp)+
            '. To refresh, launch View Rankings again.</p></header>'
            '<div class="ranking-layout" id="overall"><section class="panel primary"><h2>Overall performance</h2>'
            '<p class="muted">Equal-weight geometric mean of four complete categories · 12 metrics</p>'+
            participant_overview(rows)+
            '<p class="legend">Bar marker: reference 1,000. Latest accepted run per machine. '
            'Incomplete coverage is not ranked. Provisional, self-reported results.</p></section>'
            '<section class="secondary"><h2>Category rankings</h2>'
            '<p class="muted">Independent rankings · reference 1,000</p>'+categories+'</section></div>'
            '<details class="subsection" id="categories"><summary>Performance by workload</summary>'
            '<p class="muted">Each workload has its own scale with the same reference marker.</p>'
            '<div class="categories">'+workloads+'</div></details>'
            '<details class="subsection"><summary>Technical details, provenance and limitations</summary>'+
            details+'</details></main></body></html>')
