"""WSGI transport adapter for a future lab-managed HTTPS service.

No listener is created here. A trusted WSGI server and TLS endpoint are required.
The application must be instantiated once in a single process.
"""
from collections import deque
from http import HTTPStatus
from ipaddress import IPv4Address
import json
import os
from pathlib import Path
import re
from threading import Lock
from time import monotonic

from . import participant_store as members, ranking_store as store
from .comparison import require
from .network_authority import checked_dns_authority
from .managed_api import Pending, MAX_RESPONSE, dispatch_request
from .rank_browser import Browser, ROUTES
from .open_ranking import OpenBrowser, OpenPending, dispatch as dispatch_open

HOST=re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?(?::[0-9]{1,5})?")
WINDOW_SECONDS=60
MAX_REQUESTS=120


def checked_host(host):
    require(isinstance(host,str) and HOST.fullmatch(host),"configure a single DNS name or IPv4 host")
    name,sep,port=host.partition(":")
    require(all(0<len(label)<=63 and not label.startswith("-") and not label.endswith("-")
                for label in name.split(".")),"invalid configured host")
    require(not sep or 1<=int(port)<=65535,"invalid configured port")
    return host.lower()


def checked_pilot_host(host,mode,pilot):
    """An optional, exact external IPv4 authority; never a bind address."""
    if pilot=="":
        return None
    require(mode=="open-lab","pilot authority requires explicit open-lab mode")
    primary=checked_host(host)
    require(primary.startswith("127.0.0.1:"),"pilot requires a loopback primary authority")
    name,sep,port=checked_host(pilot).partition(":")
    ip=IPv4Address(name)
    require(sep and 1024<=int(port)<=65535 and port==str(int(port))
            and name==str(ip),"canonical IPv4:port required")
    require(not (ip.is_loopback or ip.is_unspecified or ip.is_multicast
                 or ip.is_link_local or ip.is_reserved),"invalid pilot IPv4 address")
    return f"{ip}:{port}"


def configured_dns_host(primary,mode,pilot,dns):
    """DNS mode replaces the pilot authority, not the loopback socket."""
    if dns=="":
        return None
    require(mode=="open-lab" and not pilot,"DNS authority requires open-lab without IP pilot")
    require(checked_host(primary).startswith("127.0.0.1:"),"DNS authority requires loopback primary")
    return checked_dns_authority(dns)


class Application:
    def __init__(self,db_path,host,*,mode="managed",pilot_host=""):
        self.db_path=Path(db_path).resolve()
        self.host=checked_host(host)
        with store.database(self.db_path) as db:
            members.managed(db)
        require(mode in ("managed","open-lab"),"unknown ranking access mode")
        self.mode=mode
        self.pilot_host=checked_pilot_host(self.host,mode,pilot_host)
        self.hosts={self.host} | ({self.pilot_host} if self.pilot_host else set())
        self.pending=OpenPending(self.db_path) if mode=="open-lab" else Pending(self.db_path)
        self.browser=OpenBrowser(self.db_path,self.host) if mode=="open-lab" else Browser(self.db_path,self.host)
        self.pilot_browser=OpenBrowser(self.db_path,self.pilot_host) if self.pilot_host else None
        self.lock=Lock()
        self.requests=deque()

    def response(self,start_response,status,result):
        data=json.dumps(result,allow_nan=False,separators=(",",":")).encode("utf-8")
        if len(data)>MAX_RESPONSE:
            status,data=503,b'{"error":"response limit exceeded"}'
        headers=[("Content-Type","application/json"),("Content-Length",str(len(data))),
                 ("Cache-Control","no-store"),("X-Content-Type-Options","nosniff"),
                 ("Referrer-Policy","no-referrer"),
                 ("Content-Security-Policy","default-src 'none'; frame-ancestors 'none'")]
        if status==401:
            headers.append(("WWW-Authenticate","Bearer"))
        if status in (429,503):
            headers.append(("Retry-After","60" if status==429 else "1"))
        start_response(f"{status} {HTTPStatus(status).phrase}",headers)
        return [data]

    def html_response(self,start_response,status,body,cookie):
        data=body.encode("utf-8")
        if len(data)>MAX_RESPONSE:
            status,data=503,b"Response limit exceeded"
            cookie=None
        headers=[("Content-Type","text/html; charset=utf-8"),("Content-Length",str(len(data))),
                 ("Cache-Control","no-store"),("X-Content-Type-Options","nosniff"),
                 ("Referrer-Policy","same-origin"),("X-Frame-Options","DENY"),
                 ("Content-Security-Policy","default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")]
        if cookie is not None:
            headers.append(("Set-Cookie",cookie))
        start_response(f"{status} {HTTPStatus(status).phrase}",headers)
        return [data]

    def __call__(self,environ,start_response):
        def respond(status,result):
            return self.response(start_response,status,result)
        # Trust only the WSGI server's scheme, never a client forwarding header.
        if (environ.get("wsgi.url_scheme")!="https" or
                environ.get("HTTP_HOST","").lower() not in self.hosts or
                environ.get("SCRIPT_NAME","")!=""):
            return respond(403,{"error":"HTTPS and configured host required"})
        # Preview tickets are process-local; no multi-process deployment.
        if environ.get("wsgi.multiprocess") is not False:
            return respond(503,{"error":"single process required"})
        if not self.lock.acquire(blocking=False):
            return respond(503,{"error":"service busy"})
        try:
            self.pending.expire()
            self.browser.expire()
            now=monotonic()
            while self.requests and self.requests[0]<=now-WINDOW_SECONDS:
                self.requests.popleft()
            if len(self.requests)>=MAX_REQUESTS:
                return respond(429,{"error":"service request limit reached"})
            self.requests.append(now)

            method=environ.get("REQUEST_METHOD")
            path=environ.get("PATH_INFO","")
            query=environ.get("QUERY_STRING","")
            if (not isinstance(path,str) or not isinstance(query,str) or
                    "?" in path or "#" in path or len(path)+len(query)>1023):
                return respond(400,{"error":"invalid path"})
            if ("HTTP_TRANSFER_ENCODING" in environ or
                    (method in ("GET","DELETE") and environ.get("CONTENT_LENGTH","") not in ("","0"))):
                return respond(400,{"error":"unsupported request framing"})

            def read_body(limit,content_type):
                length=environ.get("CONTENT_LENGTH","")
                require(isinstance(length,str) and length.isascii() and length.isdecimal()
                        and len(length)<=10,"invalid content length")
                require(environ.get("CONTENT_TYPE")==content_type,"invalid content type")
                n=int(length)
                require(0<n<=limit,"body too large")
                raw=environ["wsgi.input"].read(n)
                require(isinstance(raw,bytes) and len(raw)==n,"incomplete request body")
                return raw

            if path in ROUTES:
                browser=self.pilot_browser if environ.get("HTTP_HOST","").lower()==self.pilot_host else self.browser
                status,body,cookie=browser.handle(environ,method,path,query,read_body)
                return self.html_response(start_response,status,body,cookie)
            # Browser cookies never authorize the bearer-only API.
            if "HTTP_ORIGIN" in environ or "HTTP_SEC_FETCH_SITE" in environ:
                return respond(403,{"error":"HTTPS CLI API only"})
            if self.mode=="open-lab":
                status,result=dispatch_open(self.db_path,self.pending,method,
                                            path+("?" + query if query else ""),read_body)
                return respond(status,result)
            auth=environ.get("HTTP_AUTHORIZATION")
            status,result=dispatch_request(self.db_path,self.pending,method,
                                           path+("?" + query if query else ""),
                                           [auth] if isinstance(auth,str) else [],read_body)
            return respond(status,result)
        finally:
            self.lock.release()


def create_app(db_path,host,*,mode="managed",pilot_host=""):
    """Create a single WSGI application with an explicit database and HTTPS Host."""
    return Application(db_path,host,mode=mode,pilot_host=pilot_host)


def from_environment():
    """WSGI application factory, not a development server launcher."""
    path=os.environ.get("LASERBENCH_RANKING_DB","")
    host=os.environ.get("LASERBENCH_RANKING_HOST","")
    require(path and Path(path).is_absolute(),"configure an absolute ranking database path")
    mode=os.environ.get("LASERBENCH_RANKING_MODE","managed")
    pilot=os.environ.get("LASERBENCH_RANKING_PILOT_HOST","")
    dns=configured_dns_host(host,mode,pilot,os.environ.get("LASERBENCH_RANKING_DNS_HOST",""))
    return create_app(path,dns or host,mode=mode,pilot_host=pilot)
