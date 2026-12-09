"""Offline reports from stored JSON; no execution or external web resources."""
import csv
import os
import tempfile
from pathlib import Path
from html import escape
from io import StringIO

from .comparison import result_kind,index_cases,index_configs,single_metric,parallel_metric,chemistry_path_signature
from .report_charts import render_charts


def report_rows(obj):
    kind=result_kind(obj)
    if kind=="comparison":
        if not isinstance(obj.get("rows"),list) or not isinstance(obj.get("aggregates"),list):
            raise ValueError("invalid comparison rows")
        return obj["rows"]+[
            {"id":r["group"],"profile":r["profile"],"category":"aggregate",
             "metric":"geometric_mean_index","relative_index":r["relative_index"],
             "coverage":f'{r["matched"]}/{r["expected"]}',
             "reason":None if r["relative_index"] is not None else "incomplete_or_mixed_policy"}
            for r in obj["aggregates"]]
    if kind=="single":
        rows=[]
        for (ident,profile),x in sorted(index_cases(obj).items()):
            value,reason=single_metric(x)
            path,path_reason=chemistry_path_signature(x) if reason is None else (None,None)
            rows.append({"id":ident,"profile":profile,"category":x["case"]["category"],
                         "metric":"median_compute_s","candidate":value,"reason":reason or path_reason,
                         "candidate_chemistry_path":path,
                         "candidate_status":x.get("status"),
                         "requested_native_threads":x.get("requested_native_threads"),
                         "peak_rss_bytes":(x.get("peak_rss") or {}).get("bytes")})
        return rows
    rows=[]
    for key,x in index_configs(obj).items():
        # Diagnostic throughput is retained even for resumed/capped runs,
        # but it is never promoted to a comparable index.
        rate,workers,reason=parallel_metric(obj,x)
        rows.append({"id":obj["id"],"profile":obj["case"]["profile"],"category":"parallel",
                     "workers":key,"candidate_workers":workers,"metric":"validated_jobs_per_s",
                     "candidate":x.get("valid_jobs_per_s"),"reason":reason,
                     "coverage":f'{x.get("valid_jobs")}/{x.get("attempted_jobs")}'})
    return rows


def machine(env):
    if not isinstance(env,dict):
        return "unknown"
    return " | ".join(str(env.get(k) or "unknown") for k in ("cpu_model","system","architecture","python"))


def display(x):
    if x is None:
        return "—"
    if isinstance(x,float):
        return f"{x:.6g}"
    if isinstance(x,list):
        return ", ".join(map(str,x))
    return str(x)


def render(obj,format):
    rows=report_rows(obj)
    fields=["id","profile","category","workers","reference_workers","candidate_workers",
            "metric","reference","candidate","relative_index","coverage",
            "reference_min_s","reference_max_s","candidate_min_s","candidate_max_s",
            "reference_speedup","candidate_speedup","reference_parallel_efficiency","candidate_parallel_efficiency",
            "requested_native_threads","peak_rss_bytes","reference_status","candidate_status",
            "reference_chemistry_path","candidate_chemistry_path","reason","notes"]
    fields=[k for k in fields if any(k in row and row[k] is not None for row in rows)]
    kind=result_kind(obj)
    lines=["LaserBench — calibration report",
           "Provisional measurements only. No official scores. Reference index = 1000."]
    if kind=="comparison":
        lines.extend(["Reference: "+machine(obj.get("reference_environment")),
                      "Candidate: "+machine(obj.get("candidate_environment")),
                      "Environment differences: "+display(obj.get("environment_differences",[]))])
    else:
        lines.append("Machine: "+machine(obj.get("environment")))
    if format=="csv":
        def csv_value(x):
            s=display(x)
            # Avoid formula injection in spreadsheet readers.
            if isinstance(x,str) and s.lstrip().startswith(("=","+","-","@")):
                return "'"+s
            return s
        out=StringIO(newline="")
        writer=csv.writer(out)
        writer.writerow(fields)
        for row in rows:
            writer.writerow([csv_value(row.get(k)) for k in fields])
        return out.getvalue()
    if format=="md":
        def md(x):
            return display(x).replace("&","&amp;").replace("<","&lt;").replace(">","&gt;").replace("|","\\|").replace("\r"," ").replace("\n"," ")
        return "# "+md(lines[0])+"\n\n"+"\n\n".join(md(l) for l in lines[1:])+"\n\n| "+" | ".join(fields)+" |\n| "+" | ".join("---" for _ in fields)+" |\n"+ "".join("| "+" | ".join(md(r.get(k)) for k in fields)+" |\n" for r in rows)
    if format!="html":
        raise ValueError("unknown report format")
    head="".join("<th>"+escape(k)+"</th>" for k in fields)
    body="".join("<tr>"+"".join("<td>"+escape(display(r.get(k)))+"</td>" for k in fields)+"</tr>" for r in rows)
    summary="".join("<p>"+escape(l)+"</p>" for l in lines[1:])
    return ('<!doctype html><html lang="en"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>LaserBench calibration report</title>'
            '<style>body{font:15px system-ui,sans-serif;max-width:1200px;margin:2rem auto;padding:0 1rem;color:#243245}'
            'h1{font-size:1.7rem}p{line-height:1.5}.scroll{overflow:auto}table{border-collapse:collapse;width:100%}'
            'td,th{padding:.65rem;border-bottom:1px solid #dce2e9;text-align:left;white-space:nowrap}'
            'th{background:#e9eef4}tbody tr:nth-child(even){background:#f7f9fb}'
            '.viz{margin:1.4rem 0;padding:1rem;border:1px solid #dce2e9;border-radius:8px;overflow:auto}'
            '.viz h2{font-size:1.1rem;margin:0 0 .7rem}.viz svg{width:100%;max-width:900px;min-width:540px;height:auto;display:block}'
            '.viz svg text{font:12px system-ui,sans-serif;fill:#243245}.viz svg .muted{fill:#64748b}'
            '.gridline{stroke:#dce2e9;stroke-width:1}.baseline{stroke:#64748b;stroke-dasharray:4 3}'
            '.trend{stroke:#2563eb;stroke-width:2;fill:none}.viz-note{font-size:.85rem;color:#475569}</style>'
            '<h1>'+escape(lines[0])+'</h1>'+summary+render_charts(obj)+'<div class="scroll"><table><thead><tr>'+head+
            '</tr></thead><tbody>'+body+'</tbody></table></div></html>\n')


def save_report(content,path):
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=None
    try:
        with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",newline="",
                                         dir=path.parent,delete=False) as f:
            temp=Path(f.name)
            f.write(content)
        os.replace(temp,path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
