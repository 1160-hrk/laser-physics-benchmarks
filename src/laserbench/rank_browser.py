"""Read-only authenticated browser views for the managed HTTPS adapter.

Session state is bounded and process-local. Participant credentials are never
stored in plaintext in sessions or returned in HTML.
"""
from hashlib import sha256
from secrets import token_urlsafe, compare_digest
from time import monotonic
from urllib.parse import parse_qs
import sqlite3

from . import participant_store as members, ranking_store as store
from .comparison import require
from .leaderboard import checked_alias
from .local_web import page,dashboard,detail,e,METRICS

COOKIE="__Host-laserbench"
TTL=8*3600
MAX_SESSIONS=200
ROUTES={"/","/machine","/login","/logout"}


def cookie_value(header):
    if not isinstance(header,str) or len(header)>4096:
        return None
    values=[p.strip().partition("=")[2] for p in header.split(";")
            if p.strip().partition("=")[0]==COOKIE]
    return values[0] if len(values)==1 and members.TOKEN.fullmatch(values[0]) else None


def cookie(token="",max_age=0):
    return f"{COOKIE}={token}; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age={max_age}"


def login_page(message=""):
    body="<h1>Sign in to LaserBench</h1><p>Use the participant credential issued by the administrator.</p>"
    if message:
        body+="<p role='alert'>"+e(message)+"</p>"
    body+=("<form method='post' action='/login'><label>Participant credential "
           "<input name='credential' type='password' required maxlength='43' autocomplete='current-password'>"
           "</label> <button type='submit'>Sign in</button></form>")
    return page("Sign in",body,managed=True)


def fields(raw,expected):
    data=parse_qs(raw.decode("ascii"),strict_parsing=True,keep_blank_values=True,max_num_fields=1)
    require(set(data)=={expected} and len(data[expected])==1,"invalid form")
    return data[expected][0]


class Browser:
    def __init__(self,db_path,host):
        self.db_path=db_path
        self.origin="https://"+host
        self.sessions={}

    def expire(self):
        now=monotonic()
        for key in list(self.sessions):
            if self.sessions[key]["deadline"]<=now:
                del self.sessions[key]

    def get_session(self,environ):
        token=cookie_value(environ.get("HTTP_COOKIE"))
        key=sha256(token.encode("ascii")).hexdigest() if token else None
        entry=self.sessions.get(key)
        if entry is None:
            return None,None
        # Rotation/revocation immediately invalidates the next authenticated request.
        with store.database(self.db_path) as db:
            members.managed(db)
            row=db.execute("SELECT participant_id FROM participants WHERE credential_sha256=? AND active=1",
                           (entry["credential_hash"],)).fetchone()
            if row is not None:
                aliases=[r[0] for r in db.execute("SELECT alias FROM machine_owners WHERE participant_id=?",
                                                 (row[0],))]
                return key,{**entry,"aliases":aliases}
        del self.sessions[key]
        return None,None

    def handle(self,environ,method,path,query,read_body):
        """Return (HTTP status, HTML, optional Set-Cookie). No measurement writes."""
        def error(status,message):
            return status,page("Request unavailable","<h1>"+e(message)+"</h1>",managed=True),None
        self.expire()
        site=environ.get("HTTP_SEC_FETCH_SITE")
        if site not in (None,"none","same-origin"):
            return error(403,"Same-origin browser requests only")
        origin=environ.get("HTTP_ORIGIN")
        if (method=="POST" and origin!=self.origin) or (origin is not None and origin!=self.origin):
            return error(403,"Same-origin browser requests only")
        if environ.get("HTTP_AUTHORIZATION"):
            return error(400,"Use the browser sign-in form")
        try:
            q=parse_qs(query,keep_blank_values=True,strict_parsing=True,max_num_fields=1)
            if path=="/login":
                require(not q,"unexpected query")
                if method=="GET":
                    return 200,login_page(),None
                if method!="POST":
                    return error(405,"Method not allowed")
                credential=fields(read_body(1024,"application/x-www-form-urlencoded"),"credential")
                try:
                    with store.database(self.db_path) as db:
                        members.managed(db)
                        members.authenticate(db,credential)
                    hashed=members.token_hash(credential)
                except ValueError:
                    return 401,login_page("Sign-in failed"),cookie()
                # Replace all previous sessions for this credential, not other participants.
                for key in list(self.sessions):
                    if self.sessions[key]["credential_hash"]==hashed:
                        del self.sessions[key]
                require(len(self.sessions)<MAX_SESSIONS,"session capacity reached")
                token=token_urlsafe(32)
                csrf=token_urlsafe(32)
                self.sessions[sha256(token.encode("ascii")).hexdigest()]={
                    "credential_hash":hashed,"csrf":csrf,"deadline":monotonic()+TTL}
                return 200,page("Signed in","<h1>Signed in</h1><p><a href='/'>View rankings</a></p>",
                                managed=True,csrf=csrf),cookie(token,TTL)
            if path not in ROUTES:
                return error(404,"Page not found")
            key,session=self.get_session(environ)
            if session is None:
                return 401,login_page("Sign in to continue"),cookie()
            csrf=session["csrf"]
            if path=="/logout":
                require(not q,"unexpected query")
                if method!="POST":
                    return error(405,"Method not allowed")
                supplied=fields(read_body(1024,"application/x-www-form-urlencoded"),"csrf")
                require(supplied.isascii() and compare_digest(csrf,supplied),"invalid form token")
                del self.sessions[key]
                return 200,login_page("Signed out"),cookie()
            if method!="GET":
                return error(405,"Read-only rankings")
            if path=="/":
                require(set(q)<={"metric"} and all(len(v)==1 for v in q.values()),"invalid query")
                metric=q.get("metric",["core"])[0]
                require(metric in METRICS,"unknown metric")
                return 200,dashboard(store.board(self.db_path),metric,csrf=csrf),None
            require(set(q)=={"alias"} and len(q["alias"])==1,"invalid query")
            alias=checked_alias(q["alias"][0])
            board=store.board(self.db_path)
            history=store.history(self.db_path,alias) if alias in session["aliases"] else None
            body=detail(board,alias,history,csrf=csrf)
            return (200,body,None) if body is not None else error(404,"Machine not found")
        except (ValueError,KeyError,TypeError,AttributeError,OverflowError,RecursionError):
            return error(400,"Invalid request")
        except (OSError,sqlite3.Error):
            return error(503,"Ranking database unavailable")
