"""Explicit client for the managed API. No automatic transfer, redirects or credential files."""
from http.client import HTTPConnection,HTTPSConnection,HTTPException
import json
from ipaddress import ip_address, ip_network
from urllib.parse import urlsplit,urlencode
import ssl

from .comparison import require
from .leaderboard import MAX_ZIP, checked_alias, inspect_bundle_bytes, HASH
from .participant_store import TOKEN

MAX_RESPONSE=16*1024*1024


class Client:
    def __init__(self,base,credential=None,*,context=None,source_networks=()):
        url=urlsplit(base)
        require(url.scheme in ("http","https") and url.hostname is not None
                and not url.username and url.password is None
                and url.path in ("","/") and not url.query and not url.fragment,
                "provide an HTTP(S) origin without credentials or path")
        require(url.scheme=="https" or url.hostname=="127.0.0.1",
                "unencrypted HTTP is allowed only for IPv4 loopback")
        require(credential is None or (isinstance(credential,str) and TOKEN.fullmatch(credential)),"invalid credential")
        require(credential is not None or url.scheme=="https","anonymous access requires HTTPS")
        self.url=url
        self.credential=credential
        self.context=context
        self.source_networks=tuple(ip_network(n,strict=True) for n in source_networks)
        require(not self.source_networks or url.scheme=="https","network check requires HTTPS")
        if context is not None:
            require(url.scheme=="https" and context.check_hostname and context.verify_mode==ssl.CERT_REQUIRED,
                    "verified TLS context required")

    def request(self,method,path,raw=None,content_type=None):
        if self.url.scheme=="https":
            conn=HTTPSConnection(self.url.hostname,self.url.port,timeout=30,
                                 context=self.context or ssl.create_default_context())
        else:
            conn=HTTPConnection(self.url.hostname,self.url.port,timeout=30)
        try:
            if self.source_networks:
                conn.connect()
                source=ip_address(conn.sock.getsockname()[0])
                require(any(source in n for n in self.source_networks),
                        "Connect to the authorized lab network before continuing")
            headers={"Accept":"application/json"}
            if self.credential is not None:
                headers["Authorization"]="Bearer "+self.credential
            if raw is not None:
                headers["Content-Type"]=content_type
            conn.request(method,path,body=raw,headers=headers)
            response=conn.getresponse()
            require(response.status==200,f"server rejected operation (HTTP {response.status})")
            require(response.getheader("Content-Type")=="application/json","unexpected response type")
            data=response.read(MAX_RESPONSE+1)
            require(len(data)<=MAX_RESPONSE,"response limit exceeded")
            result=json.loads(data)
            require(isinstance(result,dict),"invalid response")
            return result
        finally:
            conn.close()

    def aliases(self):
        return self.request("GET","/v1/aliases")

    def board(self):
        return self.request("GET","/v1/board")

    def history(self,alias):
        return self.request("GET","/v1/history?"+urlencode({"alias":checked_alias(alias)}))

    def preview(self,raw,alias):
        require(isinstance(raw,bytes) and 0<len(raw)<=MAX_ZIP,"invalid archive size")
        return self.request("POST","/v1/preview?"+urlencode({"alias":checked_alias(alias)}),
                            raw,"application/zip")

    def confirm(self,ticket):
        require(isinstance(ticket,str) and TOKEN.fullmatch(ticket),"invalid ticket")
        return self.request("POST","/v1/confirm",
                            json.dumps({"ticket":ticket,"consent":True}).encode(),"application/json")

    def remove(self,digest):
        require(isinstance(digest,str) and HASH.fullmatch(digest),"invalid bundle digest")
        return self.request("DELETE","/v1/submission?"+urlencode({"digest":digest}))


def submit_interactive(client,path,alias):
    with path.open("rb") as stream:
        raw=stream.read(MAX_ZIP+1)
    local=inspect_bundle_bytes(raw,alias)
    print(json.dumps(local,indent=2,allow_nan=False))
    print("The complete original ZIP (including optional files and environment metadata) "
          "will be sent to the selected server for validation. Review the archive before sending. "
          "No registration occurs until a second confirmation.")
    if input("Type SEND to transfer the ZIP: ")!="SEND":
        return None
    preview=client.preview(raw,alias)
    require(preview.get("projection")==local,"server preview differs from local projection")
    print(json.dumps({k:v for k,v in preview.items() if k!="ticket"},indent=2,allow_nan=False))
    if input("Type REGISTER to confirm registration: ")!="REGISTER":
        return None
    return client.confirm(preview["ticket"])
