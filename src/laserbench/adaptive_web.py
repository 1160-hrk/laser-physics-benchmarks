"""Read-only browser views for the fresh adaptive ranking."""
from html import escape
from urllib.parse import urlencode

from .comparison import require
from .local_web import STYLE, CASES
from .workload_guidance import build_guidance, render_section

GROUPS = {
    "core": "Single-thread core",
    "process": "Process throughput",
    "native-standard": "Native parallel / Standard",
    "native-extended": "Native parallel / Extended",
    "memory-standard": "Memory bandwidth / Standard",
    "memory-extended": "Memory bandwidth / Extended",
}


PARTICIPANT_GROUPS={"overall":"Overall", "core":"Scientific computing",
                    "native":"Native parallel", "process":"Process throughput",
                    "memory":"Memory bandwidth"}


def is_participant(board):
    return board.get("kind")=="participant-ranking"


def group_labels(board):
    return PARTICIPANT_GROUPS if is_participant(board) else GROUPS


def e(value):
    return escape(str(value), quote=True)


def fmt(value):
    return "Unavailable" if value is None else f"{value:,.2f}"


def page(title, body, *, participant=False):
    return ("<!doctype html><html lang='en'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width, initial-scale=1'>"
            "<title>" + e(title) + " | LaserBench</title><style>" + STYLE +
            "</style></head><body><header><a href='/'>LaserBench</a> " +
            ("<small>Participant series · provisional</small>" if participant else
             "<small>Fresh adaptive series · provisional</small>") + "</header><main>" + body +
            "</main><footer>Self-reported measurements, not authenticated hardware scores. "
            "Reference index = 1,000. Higher is faster. " +
            ("Overall: equal weight for four complete categories." if participant else "No overall aggregate.") +
            "</footer></body></html>")


def link(path, **kwargs):
    return e(path + "?" + urlencode(kwargs))


def metric_options(board):
    ref = next(r for r in board["entries"] if r["reference"])
    out = {}
    for group, label in group_labels(board).items():
        if group in ref["groups"]:
            out[group] = label
        for key in ref["metrics"]:
            prefix, ident = key.split("/", 1)
            if prefix == group:
                ident_base,_,profile=ident.partition("-")
                title=CASES.get(ident_base,"Triad" if group=="memory" or ident=="triad" else ident_base)
                out[key]=label+" · "+title+(" / "+profile if profile and is_participant(board) else "")
    return out


def index(row, key):
    return row["groups"][key]["index"] if key in row["groups"] else row["indices"][key]


def metric_raw(row, key):
    if key in row["groups"]:
        return "—"
    value = row["metrics"][key]["value"]
    unit = row["metrics"][key]["unit"]
    if value is None:
        return "Unavailable"
    if unit == "bytes/s":
        return f"{value/1e9:,.3f} GB/s"
    return f"{value:,.6g} {unit}"


def compare_form(board):
    opts = "".join("<option value='" + e(r["alias"]) + "'>" + e(r["alias"]) +
                   "</option>" for r in board["entries"])
    return ("<h2>Compare two machines</h2><form action='/compare' method='get'>"
            "<label>Machine A <select name='a'>" + opts +
            "</select></label> <label>Machine B <select name='b'>" + opts +
            "</select></label> <button type='submit'>Compare</button></form>")


def dashboard(board, metric="core"):
    options = metric_options(board)
    require(metric in options, "unknown ranking metric")
    rows = sorted(board["entries"], key=lambda r: (index(r, metric) is None,
                  -(index(r, metric) or 0), r["alias"].casefold()))
    values = [index(r, metric) for r in rows]
    maximum = max((v for v in values if v is not None), default=1)
    select = "".join("<option value='" + e(k) + "'" +
                     (" selected" if k == metric else "") + ">" + e(v) + "</option>"
                     for k, v in options.items())
    body = ("<h1>Machine rankings</h1><p>Reference: <strong>" + e(board["reference_alias"]) +
            "</strong> · " + e(board["submission_count"]) +
            " accepted submissions. Latest accepted run per machine.</p>"
            "<form method='get' action='/'><label>Rank by <select name='metric'>" +
            select + "</select></label> <button type='submit'>Show</button></form>"
            "<h2>" + e(options[metric]) + "</h2><div class='scroll'><table>"
            "<thead><tr><th>Rank</th><th>Machine / CPU</th><th>OS / RAM</th>"
            "<th>Coverage</th><th>Measured value</th><th>Index</th>"
            "<th>Relative performance</th></tr></thead><tbody>")
    for row, value in zip(rows, values):
        m = row["machine"]
        rank = "—" if value is None else 1 + sum(v is not None and v > value for v in values)
        coverage = row["groups"][metric] if metric in row["groups"] else {
            "valid": int(value is not None), "expected": 1}
        body += ("<tr><td>" + e(rank) + "</td><td><a href='" +
                 link("/machine", alias=row["alias"]) + "'>" + e(row["alias"]) +
                 "</a><br><small>" + e(m["cpu_model"]) +
                 (" · reference" if row["reference"] else "") +
                 "</small></td><td>" + e(m["system"]) + " / " +
                 e(f"{m['ram_bytes']/2**30:,.1f} GiB") + "<br><small>" +
                 e(m["logical_cpus"]) + " logical CPUs</small></td><td>" +
                 e(f"{coverage['valid']}/{coverage['expected']}") + "</td><td>" +
                 e(metric_raw(row, metric)) + "</td><td class='num'>" + e(fmt(value)) + "</td><td>")
        if value is not None:
            body += ("<meter class='meter' min='0' max='" + e(maximum) + "' value='" +
                     e(value) + "' aria-label='" + e(fmt(value)) + "'></meter>")
        else:
            body += "<small>Not ranked</small>"
        body += "</td></tr>"
    body += "</tbody></table></div>" + compare_form(board)
    body += ("<details><summary>Series provenance</summary><p>Commit: <code>" +
             e(board["commit"]) + "</code><br>Reference archive: <code>" +
             e(board["reference_archive_sha256"]) + "</code><br>Series: <code>" +
             e(board["series_sha256"]) + "</code></p><ul>" +
             "".join("<li>" + e(x) + "</li>" for x in board["limitations"]) +
             "</ul></details>")
    return page("Rankings", body,participant=is_participant(board))


def find(board, alias):
    return next((r for r in board["entries"] if r["alias"] == alias), None)


def machine(board, alias):
    row = find(board, alias)
    if row is None:
        return None
    m = row["machine"]
    body = ("<h1>" + e(alias) + "</h1><p>" + e(m["cpu_model"]) + " · " +
            e(m["system"]) + " / " + e(m["architecture"]) + " · " +
            e(f"{m['ram_bytes']/2**30:,.1f} GiB RAM") + "</p><p>" +
            e(m["physical_cpus"]) + " physical / " + e(m["logical_cpus"]) +
            " logical CPUs · search limit: " + e(row["cpu_scope"]["search_cpu_limit"]) +
            " · valid metrics: " + e(f"{row['valid']}/{row['expected']}") +
            "</p><p>Received: " + e(row["received_utc"] or "Pinned reference") +
            "</p><div class='scroll'><table><thead><tr><th>Metric</th><th>Measured value</th>"
            "<th>Selected parallelism</th><th>Index</th><th>Validation</th></tr></thead><tbody>")
    for key, label in metric_options(board).items():
        if key in row["groups"]:
            g = row["groups"][key]
            detail = f"{g['valid']}/{g['expected']} comparable"
            parallel = "—"
        else:
            r = row["metrics"][key]
            detail = r.get("reason", r["state"])
            parallel = r.get("parallelism", "—")
        body += ("<tr><td><a href='" + link("/", metric=key) + "'>" + e(label) +
                 "</a></td><td>" + e(metric_raw(row, key)) + "</td><td>" +
                 e(parallel) + "</td><td>" + e(fmt(index(row, key))) +
                 "</td><td>" + e(detail) + "</td></tr>")
    body += "</tbody></table></div>" + compare_form(board)
    if is_participant(board):
        body += participant_guidance(row)
    else:
        body += render_section(build_guidance(row))
    return page(alias, body,participant=is_participant(board))


def compare(board, a, b):
    left, right = find(board, a), find(board, b)
    if left is None or right is None:
        return None
    body = ("<h1>Machine comparison</h1><p><a href='" + link("/machine", alias=a) +
            "'>" + e(a) + "</a> vs <a href='" + link("/machine", alias=b) + "'>" +
            e(b) + "</a></p><div class='scroll'><table><thead><tr><th>Metric</th><th>" +
            e(a) + " index</th><th>" + e(b) + " index</th><th>B / A performance</th>"
            "</tr></thead><tbody>")
    for key, label in metric_options(board).items():
        x, y = index(left, key), index(right, key)
        ratio = "Unavailable" if x is None or y is None else f"{y/x:,.3f}×"
        body += ("<tr><td>" + e(label) + "</td><td>" + e(fmt(x)) +
                 "</td><td>" + e(fmt(y)) + "</td><td>" + e(ratio) + "</td></tr>")
    body += "</tbody></table></div>" + compare_form(board)
    return page("Compare", body,participant=is_participant(board))


def participant_guidance(row):
    body=("<h2>Measured operating guidance</h2><p>Exact fixed workloads only. "
          "Requested thread counts are not verified active thread counts. "
          "Practical = smallest confirmed setting within 95% of best confirmed rate; "
          "the near-best list is discrete, not a confidence interval.</p>"
          "<div class='scroll'><table><thead><tr><th>Workload</th><th>Fastest</th>"
          "<th>Practical</th><th>Near-best settings</th></tr></thead><tbody>")
    for key,r in row["metrics"].items():
        if key.startswith("core/"):
            continue
        choice=r.get("choice") or {}
        valid=r["state"]=="valid" and bool(choice)
        unit="processes" if key.startswith("process/") else "workers" if key.startswith("memory/") else "requested threads"
        fast=str(choice["fastest"]["parallelism"])+" "+unit if valid else "Unavailable"
        practical=str(choice["recommended"]["parallelism"])+" "+unit if valid else "Unavailable"
        near=", ".join(str(n) for n in choice["near_best_settings"]) if valid else "—"
        body+="<tr><td>"+e(key)+"</td><td>"+e(fast)+"</td><td>"+e(practical)+"</td><td>"+e(near)+"</td></tr>"
    return body+"</tbody></table></div>"
