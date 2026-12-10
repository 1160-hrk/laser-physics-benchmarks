"""Administrator-only: capture a verified ranking series for private distribution.

No upload, trust-store changes, network exposure, or source-control writes.
The administrator selects the measurement commit and verifies the certificate
file digest independently. Server data never selects executable code.
"""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess

from lab_measure import configured_client, check_board, COMMIT, SHA
from laserbench.comparison import require

ROOT=Path(__file__).resolve().parents[1]


def reviewed_lock(root,commit):
    require(isinstance(commit,str) and COMMIT.fullmatch(commit),"full reviewed measurement commit required")
    lock=subprocess.check_output(["git","--no-replace-objects","-C",str(root),
                                  "show",commit+":uv.lock"],timeout=15)
    return sha256(lock).hexdigest()


def prepare(server,certificate,certificate_sha256,network_name,networks,repository,
            commit,output,*,root=ROOT,lock_lookup=reviewed_lock,client_factory=configured_client,adaptive=False,participant=False):
    output=Path(output).resolve()
    require(not output.exists(),"configuration already exists")
    require(output.parent.is_dir(),"configuration parent directory must exist")
    certificate=Path(certificate).resolve()
    require(certificate!=output,"configuration and certificate must differ")
    with certificate.open("rb") as stream:
        pem=stream.read(65537)
    require(0<len(pem)<=65536 and sha256(pem).hexdigest()==certificate_sha256
            and pem.count(b"-----BEGIN CERTIFICATE-----")==1
            and b"PRIVATE KEY" not in pem,"verified public certificate required")
    lock=lock_lookup(root,commit)
    require(isinstance(lock,str) and SHA.fullmatch(lock),"reviewed lock digest required")
    require(not (adaptive and participant),"select one ranking series")
    reference_key="reference_archive_sha256" if adaptive or participant else "reference_bundle_sha256"
    cfg={"server":server,"certificate":str(certificate),"certificate_sha256":certificate_sha256,
         "network_name":network_name,"source_networks":list(networks),"repository":repository,
         "measurement_commit":commit,"lock_sha256":lock,
         reference_key:"0"*64,"series_sha256":"0"*64}
    if participant:
        cfg["ranking_kind"]="participant-ranking"
    client=client_factory(cfg,output.parent)
    board=client.board()
    require(isinstance(board,dict) and (board.get("kind")==("participant-ranking" if participant else "adaptive-ranking") and board.get("revision")==1
            if adaptive or participant else board.get("kind")=="leaderboard-preview" and board.get("policy_version")==2),"unexpected server ranking")
    for key in (reference_key,"series_sha256"):
        value=board.get(key)
        require(isinstance(value,str) and SHA.fullmatch(value),"reviewed series required")
        cfg[key]=value
    check_board(board,cfg)
    # Read-only connectivity and policy check completed. Do not overwrite a
    # prior configuration, and do not write outside the requested local file.
    payload=(json.dumps(cfg,ensure_ascii=True,indent=2)+"\n").encode("utf-8")
    fd=os.open(output,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:
        with os.fdopen(fd,"wb") as stream:
            stream.write(payload)
    except BaseException:
        output.unlink(missing_ok=True)
        raise
    return output


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--server",required=True)
    p.add_argument("--certificate",type=Path,required=True)
    p.add_argument("--certificate-sha256",required=True)
    p.add_argument("--network-name",required=True)
    p.add_argument("--source-network",action="append",required=True)
    p.add_argument("--repository",required=True)
    p.add_argument("--measurement-commit",required=True)
    p.add_argument("--output",type=Path,required=True)
    mode=p.add_mutually_exclusive_group()
    mode.add_argument("--adaptive",action="store_true",help="prepare the fresh adaptive series configuration")
    mode.add_argument("--participant",action="store_true",help="prepare the short participant series configuration")
    a=p.parse_args(argv)
    try:
        output=prepare(a.server,a.certificate,a.certificate_sha256,a.network_name,
                       a.source_network,a.repository,a.measurement_commit,a.output,adaptive=a.adaptive,participant=a.participant)
    except (ValueError,OSError,TypeError,KeyError,subprocess.SubprocessError) as exc:
        p.error(str(exc))
    print("Private lab configuration prepared:",output)
    return 0


if __name__=="__main__":
    raise SystemExit(main())
