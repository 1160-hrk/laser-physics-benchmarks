"""Portable read-only snapshot: no live forms, links or network dependencies."""
from html import escape
from .adaptive_web import metric_options, index, fmt, is_participant


def e(value):
    return escape(str(value), quote=True)


def render_snapshot(board, stamp):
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
