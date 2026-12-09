"""Local-only, explicit preview/confirmation of a bounded benchmark archive."""
from email import policy
from email.parser import BytesParser
from html import escape
from secrets import token_urlsafe, compare_digest
from time import monotonic
from urllib.parse import parse_qs
import json
import re

from .comparison import require
from .leaderboard import MAX_ZIP, checked_alias
from . import ranking_store as store

MAX_BODY=MAX_ZIP+64*1024
TTL=600


def multipart(content_type,raw):
    require(isinstance(content_type,str) and len(content_type)<=256 and
            re.fullmatch(r'multipart/form-data; boundary=(?:"[A-Za-z0-9._+-]{1,70}"|[A-Za-z0-9._+-]{1,70})',content_type),
            "invalid multipart content type")
    require(len(raw)<=MAX_BODY,"request too large")
    msg=BytesParser(policy=policy.default).parsebytes(
        b"Content-Type: "+content_type.encode("ascii")+b"\r\nMIME-Version: 1.0\r\n\r\n"+raw)
    require(msg.is_multipart() and not msg.defects,"malformed multipart body")
    fields={}
    for part in msg.iter_parts():
        require(not part.is_multipart() and not part.defects and
                part.get_content_disposition()=="form-data" and
                not part.get_all("Content-Transfer-Encoding"),"invalid form part")
        name=part.get_param("name",header="content-disposition")
        require(name in ("csrf","alias","bundle") and name not in fields,
                "unexpected or duplicate form field")
        data=part.get_payload(decode=True)
        require(isinstance(data,bytes),"invalid form payload")
        if name=="bundle":
            require(0<len(data)<=MAX_ZIP,"bundle exceeds size limit")
            fields[name]=data
        else:
            require(len(data)<=128,"form field too long")
            fields[name]=data.decode("ascii")
    require(set(fields)=={"csrf","alias","bundle"},"missing form field")
    return fields


def confirmation(content_type,raw):
    require(content_type=="application/x-www-form-urlencoded" and len(raw)<=1024,
            "invalid confirmation form")
    data=parse_qs(raw.decode("ascii"),strict_parsing=True,keep_blank_values=True,max_num_fields=3)
    require(set(data)=={"csrf","ticket","consent"} and all(len(v)==1 for v in data.values())
            and data["consent"]==["yes"],"explicit consent required")
    return {k:v[0] for k,v in data.items()}


class Intake:
    """One ephemeral preview per single-threaded local server; never trust a client projection."""
    def __init__(self,db_path):
        self.db_path=db_path
        self.csrf=token_urlsafe(32)
        self.pending=None

    def expire(self):
        if self.pending is not None and monotonic()>=self.pending["deadline"]:
            self.pending=None

    def token_ok(self,token):
        return isinstance(token,str) and token.isascii() and compare_digest(self.csrf,token)

    def preview(self,fields):
        require(self.token_ok(fields["csrf"]),"invalid request token")
        self.pending=None
        alias=checked_alias(fields["alias"])
        raw=fields["bundle"]
        preview=store.preview_bytes(self.db_path,raw,alias)
        ticket=token_urlsafe(32)
        self.pending={"raw":raw,"alias":alias,"preview":preview,
                      "ticket":ticket,"deadline":monotonic()+TTL}
        return preview,ticket

    def commit(self,fields):
        require(fields.get("consent")=="yes","explicit consent required")
        require(self.token_ok(fields["csrf"]),"invalid request token")
        self.expire()
        p=self.pending
        require(p is not None and fields["ticket"].isascii() and
                compare_digest(p["ticket"],fields["ticket"]),"preview expired or replaced")
        # Consume the ticket before attempting the transaction. No replay.
        self.pending=None
        preview=p["preview"]
        return store.add_bytes(self.db_path,p["raw"],p["alias"],
            preview["projection"]["bundle_sha256"],preview["reference_bundle_sha256"],
            preview["series_sha256"])


def form(csrf):
    return ("<h1>Import a Standard benchmark</h1>"
            "<p>Select the original benchmark.zip and a nonpersonal machine alias. "
            "The archive is checked locally; nothing is saved until you confirm.</p>"
            "<form method='post' action='/preview' enctype='multipart/form-data'>"
            "<input type='hidden' name='csrf' value='"+escape(csrf,quote=True)+"'>"
            "<p><label>Machine alias <input name='alias' maxlength='64' required></label></p>"
            "<p><label>Standard ZIP <input type='file' name='bundle' accept='.zip' required></label></p>"
            "<button type='submit'>Validate and preview</button></form>")


def review(preview,ticket,csrf):
    # Show the complete stored projection, not arbitrary supplied HTML or raw guidance.
    item=preview["projection"]
    data=escape(json.dumps(item,indent=2,allow_nan=False))
    auto="Unavailable" if preview["auto_index"] is None else f"{preview['auto_index']:.1f}"
    return ("<h1>Review before importing</h1><p>Core index: <strong>"+
            f"{preview['core_index']:.1f}"+"</strong> · Auto index: "+auto+"</p>"+
            ("<p>This exact bundle is already registered under this alias.</p>" if preview["duplicate"] else "")+
            "<p>The following projection and a registration timestamp will be stored. "
            "The archive bytes are temporary memory only. Keep your original ZIP for re-audit. "
            "This preview expires after ten minutes or when replaced.</p><pre>"+data+"</pre>"
            "<form method='post' action='/confirm'>"
            "<input type='hidden' name='csrf' value='"+escape(csrf,quote=True)+"'>"
            "<input type='hidden' name='ticket' value='"+escape(ticket,quote=True)+"'>"
            "<label><input type='checkbox' name='consent' value='yes' required> "
            "I confirm storage of this measurement under this machine alias.</label>"
            "<p><button type='submit'>Confirm local registration</button> "
            "<a href='/'>Return without registering</a></p></form>")
