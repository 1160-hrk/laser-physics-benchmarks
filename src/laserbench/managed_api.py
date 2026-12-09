"""Authenticated loopback API prototype; not a production HTTP server."""
from hashlib import sha256
from http.server import BaseHTTPRequestHandler
from secrets import token_urlsafe, compare_digest
from time import monotonic
from urllib.parse import parse_qs, urlsplit
import json
import sqlite3
from zipfile import BadZipFile
import zlib

from . import participant_store as members, ranking_store as store
from .comparison import require
from .leaderboard import MAX_ZIP, checked_alias
from .local_web import LocalServer

TTL=600
MAX_PENDING=4
MAX_RESPONSE=16*1024*1024


class Pending:
    def __init__(self,db_path):
        self.db_path=db_path
        self.items={}

    def expire(self):
        now=monotonic()
        for ticket in list(self.items):
            if self.items[ticket]["deadline"]<=now:
                del self.items[ticket]

    def preview(self,credential,raw,alias):
        self.expire()
        hashed=members.token_hash(credential)
        result=members.preview(self.db_path,credential,raw,alias)
        for key in list(self.items):
            if self.items[key]["credential_hash"]==hashed:
                del self.items[key]
        require(len(self.items)<MAX_PENDING,"preview capacity reached")
        ticket=token_urlsafe(32)
        self.items[ticket]={"credential_hash":hashed,"raw":raw,"alias":alias,
                            "preview":result,"deadline":monotonic()+TTL}
        return {**result,"ticket":ticket}

    def confirm(self,credential,ticket):
        self.expire()
        require(isinstance(ticket,str) and members.TOKEN.fullmatch(ticket),"invalid ticket")
        item=self.items.get(ticket)
        require(item is not None and compare_digest(item["credential_hash"],members.token_hash(credential)),
                "preview unavailable")
        del self.items[ticket]
        p=item["preview"]
        return members.submit(self.db_path,credential,item["raw"],item["alias"],
            expected_digest=p["projection"]["bundle_sha256"],
            expected_reference=p["reference_bundle_sha256"],
            expected_series=p["series_sha256"],consent=True)


def create_server(db_path,port=8766):
    require(type(port) is int and 0<=port<=65535,"invalid port")
    with store.database(db_path) as db:
        members.managed(db)
    pending=Pending(db_path)

    class Handler(BaseHTTPRequestHandler):
        protocol_version="HTTP/1.0"

        def log_message(self,*args):
            pass

        def response(self,status,result):
            data=json.dumps(result,allow_nan=False,separators=(",",":")).encode("utf-8")
            if len(data)>MAX_RESPONSE:
                status,data=503,b'{"error":"response limit exceeded"}'
            self.send_response(status)
            self.send_header("Content-Type","application/json")
            self.send_header("Content-Length",str(len(data)))
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Content-Security-Policy","default-src 'none'; frame-ancestors 'none'")
            if status==401:
                self.send_header("WWW-Authenticate","Bearer")
            self.end_headers()
            self.wfile.write(data)

        def read_body(self,limit,content_type):
            lengths=self.headers.get_all("Content-Length") or []
            require(not self.headers.get_all("Transfer-Encoding") and len(lengths)==1
                    and lengths[0].isascii() and lengths[0].isdecimal()
                    and len(lengths[0])<=10,"invalid content length")
            require(self.headers.get_all("Content-Type")==[content_type],"invalid content type")
            length=int(lengths[0])
            require(0<length<=limit,"body too large")
            deadline=monotonic()+15
            parts=[]
            while length:
                require(monotonic()<deadline,"body deadline")
                part=self.rfile.read1(min(length,65536))
                require(bool(part),"incomplete body")
                parts.append(part)
                length-=len(part)
            return b"".join(parts)

        def dispatch(self,method):
            # This is a CLI API. Reject browser-origin requests; no CORS or cookies.
            if (self.headers.get_all("Host")!=[f"127.0.0.1:{self.server.server_port}"]
                    or self.headers.get_all("Origin") or self.headers.get_all("Sec-Fetch-Site")):
                self.response(403,{"error":"local API only"})
                return
            auth=self.headers.get_all("Authorization") or []
            if len(auth)!=1 or not auth[0].startswith("Bearer "):
                self.response(401,{"error":"authentication required"})
                return
            credential=auth[0][7:]
            try:
                aliases=members.aliases(db_path,credential)
            except ValueError:
                self.response(401,{"error":"authentication required"})
                return
            except (sqlite3.Error,OSError,KeyError,TypeError):
                self.response(503,{"error":"database unavailable"})
                return
            try:
                require(len(self.path)<=1024 and self.path.startswith("/") and
                        not self.path.startswith("//"),"invalid path")
                url=urlsplit(self.path)
                require(not url.fragment,"invalid path")
                q=parse_qs(url.query,keep_blank_values=True,max_num_fields=1,strict_parsing=True)
                if method=="GET" and url.path in ("/v1/aliases","/v1/board"):
                    require(not q,"unexpected query")
                    result={"aliases":aliases} if url.path.endswith("aliases") else store.board(db_path)
                elif method=="GET" and url.path=="/v1/history":
                    require(set(q)=={"alias"} and len(q["alias"])==1,"invalid query")
                    result={"history":members.history(db_path,credential,q["alias"][0])}
                elif method=="POST" and url.path=="/v1/preview":
                    require(set(q)=={"alias"} and len(q["alias"])==1,"invalid query")
                    alias=checked_alias(q["alias"][0])
                    require(alias in aliases,"unassigned alias")
                    result=pending.preview(credential,self.read_body(MAX_ZIP,"application/zip"),alias)
                elif method=="POST" and url.path=="/v1/confirm":
                    require(not q,"unexpected query")
                    raw=self.read_body(1024,"application/json")
                    # Exact fixed shape, rejecting duplicate keys and non-boolean consent.
                    def unique(pairs):
                        out={}
                        for k,v in pairs:
                            require(k not in out,"duplicate key")
                            out[k]=v
                        return out
                    obj=json.loads(raw,object_pairs_hook=unique)
                    require(isinstance(obj,dict) and set(obj)=={"ticket","consent"}
                            and obj["consent"] is True,"consent required")
                    result=pending.confirm(credential,obj["ticket"])
                elif method=="DELETE" and url.path=="/v1/submission":
                    require(set(q)=={"digest"} and len(q["digest"])==1,"invalid query")
                    result=members.remove(db_path,credential,q["digest"][0])
                else:
                    self.response(404,{"error":"unknown endpoint"})
                    return
            except (ValueError,KeyError,TypeError,AttributeError,OverflowError,
                    RecursionError,BadZipFile,EOFError,zlib.error,RuntimeError):
                self.response(400,{"error":"invalid, unauthorized or incompatible operation"})
                return
            except (sqlite3.Error,OSError):
                self.response(503,{"error":"database or request unavailable"})
                return
            self.response(200,result)

        def do_GET(self):
            self.dispatch("GET")

        def do_POST(self):
            self.dispatch("POST")

        def do_DELETE(self):
            self.dispatch("DELETE")

    class Server(LocalServer):
        def service_actions(self):
            pending.expire()

    return Server(("127.0.0.1",port),Handler)


def serve(db_path,port=8766):
    with create_server(db_path,port) as server:
        print(f"Managed API prototype: http://127.0.0.1:{server.server_port}/",flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0
