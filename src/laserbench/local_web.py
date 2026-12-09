"""Read-only loopback browser dashboard for the local ranking store.

This is intentionally not a network deployment, authentication or upload service.
"""
from html import escape
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlencode, urlsplit
import sqlite3

from . import ranking_store as store
from .leaderboard import LABELS, checked_alias
from .comparison import require

METRICS={"core":"Overall core","auto":"Auto throughput",
         **{k:v for k,v in LABELS.items()}}
CASES={
    "NM01":"Complex dense matrix multiplication",
    "NM02":"Hermitian eigensystem","NM03":"Sparse matrix-vector product",
    "NM04":"FFT","NM05":"Streaming array operations",
    "QD01":"Explicit TDSE integration","QD02":"Implicit TDSE integration (Radau)",
    "QD03":"Lindblad density-matrix evolution",
    "NL01":"Soliton propagation","NL02":"Generalized NLSE",
    "OP01":"Three-wave mixing","OP02":"Pulsed OPA","OP03":"OPO cavity map",
    "LS01":"Laser rate equations","LS02":"Passive mode locking",
    "LS03":"Mode-locking build-up"}
STYLE="""body{font:15px system-ui,sans-serif;max-width:1150px;margin:2rem auto;padding:0 1rem;color:#172033;background:#fff}
h1{font-size:1.8rem}h2{font-size:1.2rem;margin-top:2rem}
a{color:#174e83}nav a{display:inline-block;padding:.45rem .65rem;margin:.15rem;border:1px solid #ccd4dd;border-radius:.3rem;text-decoration:none}
nav a[aria-current]{background:#e8eef5;font-weight:600}
table{border-collapse:collapse;width:100%}th,td{text-align:left;padding:.6rem;border-bottom:1px solid #d9e0e7;vertical-align:top}
.num{text-align:right;font-variant-numeric:tabular-nums}.scroll{overflow-x:auto}
small,.muted{color:#536275}.meter{display:block;width:100%;height:.6rem;accent-color:#315b87}
summary{cursor:pointer}code{overflow-wrap:anywhere}footer{margin-top:2rem;color:#536275;font-size:.85rem}"""


def e(value):
    return escape(str(value),quote=True)


def fmt(value,places=1):
    return "—" if value is None else f"{value:,.{places}f}"


def page(title,body):
    return ("<!doctype html><html lang='en'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width, initial-scale=1'>"
            "<title>"+e(title)+" | LaserBench</title><style>"+STYLE+"</style></head><body>"
            "<header><a href='/'>LaserBench</a> <small>Local preview · self-reported results</small></header>"
            "<main>"+body+"</main><footer>Read-only loopback dashboard. No automatic uploads. "
            "Scores are provisional, not authenticated hardware measurements.</footer></body></html>")


def metric_value(row,metric):
    if metric=="core":
        return row["core_index"]
    if metric=="auto":
        return row["auto_index"]
    return row["category_indices"].get(metric)


def machine_link(alias):
    return "/machine?"+urlencode({"alias":alias})


def dashboard(board,metric="core"):
    require(metric in METRICS,"unknown ranking metric")
    rows=sorted(board["entries"],key=lambda r:(metric_value(r,metric) is None,
                  -(metric_value(r,metric) or 0),r["alias"].casefold()))
    maximum=max((metric_value(r,metric) or 0 for r in rows),default=0) or 1
    body="<h1>Machine rankings</h1><p>Reference: <strong>"+e(board["reference_alias"])+        "</strong> · index 1,000 · higher is faster</p>"
    body+="<p class='muted'>"+e(board.get("submission_count",0))+" stored submissions. Best core run per machine; all displayed metrics come from that run.</p><nav aria-label='Ranking metric'>"
    for key,label in METRICS.items():
        body+="<a href='/?"+e(urlencode({"metric":key}))+"'"+(" aria-current='page'" if key==metric else "")+">"+e(label)+"</a>"
    body+="</nav><h2>"+e(METRICS[metric])+"</h2><div class='scroll'><table><thead><tr><th>Rank</th><th>Machine / CPU</th><th>System / RAM</th><th class='num'>Index</th><th>Relative performance</th></tr></thead><tbody>"
    values=[metric_value(r,metric) for r in rows]
    for row,value in zip(rows,values):
        m=row["machine"]
        rank=1+sum(v is not None and v>value for v in values) if value is not None else None
        body+="<tr><td>"+e(rank if rank is not None else "—")+"</td><td><a href='"+e(machine_link(row["alias"]))+"'>"+e(row["alias"])+"</a><br><small>"+e(m["cpu_model"])+"</small></td>"
        body+="<td>"+e(m["system"])+" / "+e(fmt(m["ram_bytes"]/2**30))+" GiB<br><small>"+e(m["logical_cpus"])+" logical CPUs</small></td>"
        body+="<td class='num'>"+e(fmt(value))+"</td><td>"
        if value is not None:
            body+="<meter class='meter' min='0' max='"+e(maximum)+"' value='"+e(value)+"' aria-label='"+e(fmt(value))+"'></meter>"
        else:
            body+="<small>Not eligible / unavailable</small>"
        body+="</td></tr>"
    body+="</tbody></table></div><details><summary>Provenance and limitations</summary><p>Reference bundle: <code>"+e(board["reference_bundle_sha256"])+"</code><br>Series: "+e(board["series_id"] or "exact commit only")+"<br>Policy digest: <code>"+e(board["series_sha256"] or "not applicable")+"</code></p><ul>"
    body+="".join("<li>"+e(x)+"</li>" for x in board["limitations"])+"</ul></details>"
    return page("Rankings",body)


def detail(board,alias,history):
    row=next((r for r in board["entries"] if r["alias"]==alias),None)
    if row is None:
        return None
    m=row["machine"]
    body="<p><a href='/'>Back to rankings</a></p><h1>"+e(alias)+"</h1><p>"+e(m["cpu_model"])+        " · "+e(m["system"])+" / "+e(m["architecture"])+" · "+e(fmt(m["ram_bytes"]/2**30))+" GiB RAM</p>"
    body+="<p>"+e(m["physical_cpus"] if m["physical_cpus"] is not None else "Unknown")+" physical cores · "+e(m["logical_cpus"])+" logical CPUs · Core index <strong>"+e(fmt(row["core_index"]))+"</strong> · Auto index "+e(fmt(row["auto_index"]))+"</p>"
    body+="<p>AC / power mode: "+e(row["conditions"]["ac"])+" / "+e(row["conditions"]["power_mode"])+" · Native pools unobserved: "+e(len(row["native_pools_unobserved"]))+"/16</p>"
    body+="<h2>Selected run: Standard compute medians</h2><div class='scroll'><table><thead><tr><th>Workload</th><th>Category</th><th class='num'>Time (s)</th><th class='num'>Index</th></tr></thead><tbody>"
    for ident,item in sorted(row["core"].items()):
        body+="<tr><td>"+e(ident)+" · "+e(CASES.get(ident,ident))+"</td><td>"+e(LABELS.get(item["category"],item["category"]))+"</td><td class='num'>"+e(fmt(item["median_s"],5))+"</td><td class='num'>"+e(fmt(row["case_indices"][ident]))+"</td></tr>"
    body+="</tbody></table></div><h2>Independent TDSE throughput (Quick)</h2>"
    if row["auto"] is not None:
        body+="<p>"+e(fmt(row["auto"]["jobs_per_s"],3))+" validated jobs/s with "+e(row["auto"]["workers"])+" workers (startup excluded).</p>"
    else:
        body+="<p>Unavailable: "+e(row["auto_unavailable_reason"] or "no compatible reference")+".</p>"
    body+="<h2>Measurement history</h2>"
    if not history:
        body+="<p>Fixed reference; no submitted measurement history.</p>"
    else:
        body+="<div class='scroll'><table><thead><tr><th>Registered (UTC)</th><th>Commit</th><th class='num'>Core</th><th class='num'>Auto</th><th>Bundle digest</th></tr></thead><tbody>"
        for h in history:
            body+="<tr><td>"+e(h["imported_utc"])+("</td>" if h["bundle_sha256"]!=row["bundle_sha256"] else " · selected</td>")+"<td><code>"+e(h["commit"][:12])+"</code></td><td class='num'>"+e(fmt(h["core_index"]))+"</td><td class='num'>"+e(fmt(h["auto_index"]))+"</td><td><code>"+e(h["bundle_sha256"])+"</code></td></tr>"
        body+="</tbody></table></div>"
    body+="<p class='muted'>Native tuning recommendations and raw validation records remain in the original local benchmark reports.</p>"
    return page(alias,body)


class LocalServer(HTTPServer):
    def get_request(self):
        connection,address=super().get_request()
        connection.settimeout(5)
        return connection,address

    def handle_error(self,request,client_address):
        # Never print client-controlled input or local traceback paths.
        pass


def create_server(db_path,port=8765):
    require(type(port) is int and 0<=port<=65535,"invalid port")
    # Fail before binding if the database or ranking contract is invalid.
    store.board(db_path)

    class Handler(BaseHTTPRequestHandler):
        protocol_version="HTTP/1.0"

        def log_message(self,*args):
            pass

        def response(self,status,body):
            data=body.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type","text/html; charset=utf-8")
            self.send_header("Content-Length",str(len(data)))
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Referrer-Policy","no-referrer")
            self.send_header("Content-Security-Policy","default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
            self.send_header("X-Frame-Options","DENY")
            self.end_headers()
            self.wfile.write(data)

        def error_page(self,status,message):
            self.response(status,page("Request unavailable","<h1>"+e(message)+"</h1>"))

        def do_GET(self):
            # Strict loopback host validation prevents arbitrary DNS-rebinding hosts.
            if (self.headers.get_all("Host")!=[f"127.0.0.1:{self.server.server_port}"]
                    or self.headers.get("Sec-Fetch-Site")=="cross-site"):
                self.error_page(403,"Local dashboard only")
                return
            if len(self.path)>1024 or not self.path.startswith("/") or self.path.startswith("//"):
                self.error_page(400,"Invalid request")
                return
            try:
                url=urlsplit(self.path)
                query=parse_qs(url.query,keep_blank_values=True,max_num_fields=2,strict_parsing=True)
                if url.path=="/":
                    require(set(query)<= {"metric"} and all(len(v)==1 for v in query.values()),"invalid query")
                    metric=query.get("metric",["core"])[0]
                    require(metric in METRICS,"unknown metric")
                    body=dashboard(store.board(db_path),metric)
                elif url.path=="/machine":
                    require(set(query)=={"alias"} and len(query["alias"])==1,"invalid alias query")
                    alias=checked_alias(query["alias"][0])
                    body=detail(store.board(db_path),alias,store.history(db_path,alias))
                    if body is None:
                        self.error_page(404,"Machine not found")
                        return
                else:
                    self.error_page(404,"Page not found")
                    return
            except ValueError:
                self.error_page(400,"Invalid request or ranking data")
                return
            except (sqlite3.Error,OSError,KeyError,TypeError,OverflowError):
                self.error_page(503,"Ranking database unavailable")
                return
            self.response(200,body)

        def do_POST(self):
            self.error_page(405,"Read-only dashboard")

    return LocalServer(("127.0.0.1",port),Handler)


def serve(db_path,port=8765):
    with create_server(db_path,port) as server:
        print(f"Read-only local dashboard: http://127.0.0.1:{server.server_port}/",flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0
