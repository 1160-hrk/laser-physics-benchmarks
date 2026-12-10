"""Read-only Linux loopback staging readiness checks.

Run as the dedicated unprivileged staging identity. The live database is
inspected through a verified temporary SQLite snapshot, never restored in place.
No service start, listener, permission changes or network access.
"""
import argparse
from importlib.metadata import version
import json
import os
from pathlib import Path
import shutil
import ssl
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import time

from laserbench import rank_backup
from laserbench.release_review import PACKAGE_PINS
from laserbench.comparison import require
from laserbench.rank_wsgi import checked_pilot_host, configured_dns_host

MIN_FREE=256*1024*1024
MIN_CERT_SECONDS=3600


def private_dir(path,uid):
    require(path.is_absolute() and path.resolve()==path,"absolute canonical directory required")
    info=path.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid==uid
            and not info.st_mode&0o077 and info.st_mode&0o700==0o700,
            "private owned directory required")
    # Ancestors must not permit untrusted replacement of the private directory.
    # Sticky shared ancestors (e.g. /tmp) protect owned directory entries.
    for parent in path.parents:
        s=parent.stat()
        require(s.st_uid in (0,uid),"untrusted ancestor owner")
        require(not s.st_mode&0o022 or bool(s.st_mode&stat.S_ISVTX),
                "writable non-sticky ancestor")


def owned_file(path,uid,private=True):
    require(path.is_absolute() and path.resolve()==path,"absolute canonical file required")
    info=path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid==uid and info.st_nlink==1,
            "owned single-link regular file required")
    require(not info.st_mode&(0o077 if private else 0o022),"unsafe file permissions")
    require(info.st_mode&0o400,"owner read permission required")
    return info


def check_config(env,uid):
    require(uid!=0,"run as an unprivileged service identity")
    require(not env.get("GUNICORN_CMD_ARGS"),"unexpected Gunicorn overrides")
    port=env.get("LASERBENCH_STAGING_PORT","8443")
    require(port.isascii() and port.isdecimal() and 1024<=int(port)<=65535,
            "invalid staging port")
    require(env.get("LASERBENCH_RANKING_HOST")==f"127.0.0.1:{int(port)}","loopback Host required")
    mode=env.get("LASERBENCH_RANKING_MODE","managed")
    require(mode in ("managed","open-lab"),"unknown ranking access mode")
    pilot=env.get("LASERBENCH_RANKING_PILOT_HOST","")
    checked_pilot_host(env["LASERBENCH_RANKING_HOST"],mode,pilot)
    configured_dns_host(env["LASERBENCH_RANKING_HOST"],mode,pilot,env.get("LASERBENCH_RANKING_DNS_HOST",""))
    paths=[]
    for name in ("LASERBENCH_RANKING_DB","LASERBENCH_STAGING_CERT","LASERBENCH_STAGING_KEY"):
        require(bool(env.get(name)),"missing staging file configuration")
        paths.append(Path(env[name]))
    db,cert,key=paths
    require(len(set(paths))==3,"distinct staging files required")
    for p in paths:
        private_dir(p.parent,uid)
    info=owned_file(db,uid)
    require(info.st_mode&0o200,"database owner write permission required")
    require(0<info.st_size<=rank_backup.MAX_BYTES,"invalid database size")
    owned_file(cert,uid,private=False)
    owned_file(key,uid)
    for suffix in ("-wal","-shm","-journal"):
        p=Path(str(db)+suffix)
        if os.path.lexists(p):
            owned_file(p,uid)
    require(shutil.disk_usage(db.parent).free>=MIN_FREE,"insufficient database filesystem free space")
    return db,cert,key


def check_certificate(cert,key,pilot_ip=None,*,dns_name=None):
    # OpenSSL checks the leaf expiry and its IP SAN. This is not client trust
    # validation or full-chain validation; the loopback TLS test supplies that.
    context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version=ssl.TLSVersion.TLSv1_2
    def password():
        raise ValueError("interactive encrypted key not supported in staging")
    context.load_cert_chain(str(cert),str(key),password=password)
    checks=[["-checkend",str(MIN_CERT_SECONDS)],["-startdate"]]
    if dns_name is None:
        checks.append(["-checkip","127.0.0.1"])
        if pilot_ip is not None:
            checks.append(["-checkip",pilot_ip])
    else:
        # Public certificates need not and generally cannot cover localhost.
        # Require an exact DNS SAN, not a common-name fallback or wildcard.
        checks.append(["-ext","subjectAltName"])
    for args in checks:
        result=subprocess.run(["openssl","x509","-in",str(cert),"-noout",*args],
                              capture_output=True,timeout=10,check=True,
                              env={**os.environ,"LC_ALL":"C"})
        if args[0]=="-checkip":
            # Some OpenSSL versions return zero even for a mismatch.
            require(("IP "+args[1]+" does match certificate").encode("ascii") in result.stdout,
                    "certificate does not match staging IP")
        elif args[0]=="-ext":
            values=" ".join(result.stdout.decode("ascii").splitlines()[1:])
            require("DNS:"+dns_name in [v.strip().lower().replace("dns:","DNS:",1) for v in values.split(",")],
                    "certificate lacks exact DNS subject alternative name")
        elif args[0]=="-startdate":
            start=result.stdout.decode("ascii").strip()
            require(start.startswith("notBefore=") and ssl.cert_time_to_seconds(start[10:])<=time(),
                    "certificate is not yet valid")


def run(env,uid,*,runtime=version,certificate_check=check_certificate):
    checks={}
    def stage(name,operation):
        try:
            value=operation()
        except (ValueError,OSError,RuntimeError,KeyError,TypeError,subprocess.SubprocessError):
            checks[name]=False
            return None
        # SQLite errors and missing package metadata also fail closed.
        except Exception:
            checks[name]=False
            return None
        checks[name]=True
        return value
    def runtime_check():
        require(sys.version_info[:2]==(3,12),"Python 3.12 required")
        require(runtime("gunicorn")=="27.0.1","unexpected server version")
        require(all(runtime(k)==v for k,v in PACKAGE_PINS.items()),"unexpected core dependency version")
        return True
    stage("runtime",runtime_check)
    paths=stage("configuration_and_permissions",lambda:check_config(env,uid))
    if paths:
        db,cert,key=paths
        pilot=env.get("LASERBENCH_RANKING_PILOT_HOST","")
        dns=env.get("LASERBENCH_RANKING_DNS_HOST","")
        stage("certificate_key_and_expiry",lambda:certificate_check(cert,key,dns_name=dns.split(":")[0])
              if dns else certificate_check(cert,key,pilot.split(":")[0])
              if pilot else certificate_check(cert,key))
        def snapshot():
            with TemporaryDirectory(prefix=".ranking-health-",dir=db.parent) as d:
                result=rank_backup.backup(db,Path(d)/"check.sqlite3")
                require(result["managed"] is True,"managed ranking database required")
                return True
        stage("verified_database_snapshot",snapshot)
    return {"schema_version":1,"kind":"loopback-staging-readiness",
            "passed":len(checks)==4 and all(checks.values()),"checks":checks,
            "official":False,"production_ready":False,
            "limitations":["No listener or network probe; no public CA chain validation.",
                           "Snapshot check uses temporary private disk space and is not a retained backup.",
                           "No systemd, firewall, ingress or production approval."]}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.parse_args()
    if sys.platform!="linux":
        print("Linux staging identity required",file=sys.stderr)
        return 2
    report=run(os.environ,os.geteuid())
    print(json.dumps(report,indent=2,allow_nan=False))
    return 0 if report["passed"] else 2


if __name__=="__main__":
    raise SystemExit(main())
