"""Assemble a private, single-download participant kit from two reviewed ZIPs.

No provisioning, network requests, new measurement identity, or uploads.
Inputs must be independently reviewed and their full ZIP digests pinned.
"""
import argparse
from hashlib import file_digest, sha256
import json
from pathlib import Path
import re
from zipfile import ZipFile, BadZipFile

from build_lab_distribution import (
    ROOT, MAX_ARCHIVE, MAX_EXPANDED, MAX_MEMBERS, checked_members,
    copy_members, add_bytes,
)
from lab_measure import PARTICIPANT_FIELDS
from laserbench.comparison import require

TARGETS = {"windows-x64": ".cmd", "macos-arm64": ".command"}
P = "LaserBench/"
D = "LaserBench Diagnostics/"
SHA = re.compile(r"[0-9a-f]{64}")
COMMIT = re.compile(r"[0-9a-f]{40}")


def digest(stream):
    stream.seek(0)
    result = file_digest(stream, "sha256").hexdigest()
    stream.seek(0)
    return result


def verified(stream, expected):
    require(isinstance(expected, str) and SHA.fullmatch(expected),
            "independently recorded full ZIP digest required")
    require(stream.seek(0, 2) <= MAX_ARCHIVE, "input ZIP too large")
    require(digest(stream) == expected, "input ZIP digest mismatch")


def member(archive, files, name, limit=65536):
    item, _ = files[name.casefold()]
    require(item.filename == name and item.file_size <= limit,
            "unexpected member spelling or size")
    return archive.read(item)


def manifest(archive, files, name):
    obj = json.loads(member(archive, files, name))
    require(isinstance(obj, dict), "invalid package manifest")
    return obj


def pin(value, pattern):
    require(isinstance(value, str) and pattern.fullmatch(value),
            "invalid package pin")


def require_files(files, prefix, names, *, executable=()):
    require(all(item.filename.startswith(prefix) for item, _ in files.values()),
            "unexpected package root")
    for name in names:
        item, mode = files[(prefix+name).casefold()]
        require(item.filename == prefix+name and item.file_size > 0,
                "missing or empty package member")
        if name in executable:
            require(mode & 0o111, "macOS executable mode missing")


def participant(archive, files, target):
    ext = TARGETS[target]
    launchers = [n+ext for n in ("Start LaserBench","View Rankings",
                                 "Register Saved Results")]
    tools = (["tools/uv/uv","tools/git/bin/git"] if target=="macos-arm64" else [])
    require_files(files,P,launchers+tools+["distribution.json","lab-config.json",
        "lab-cert.pem","launcher/uv.lock","launcher/pyproject.toml",
        "launcher/scripts/lab_measure.py","READ ME.txt"],
        executable=launchers+tools if target=="macos-arm64" else [])
    m = manifest(archive,files,P+"distribution.json")
    c = manifest(archive,files,P+"lab-config.json")
    require(m.get("schema_version")==1 and m.get("target")==target
            and m.get("protocol")=="participant-v4"
            and set(c)==PARTICIPANT_FIELDS
            and c.get("ranking_kind")=="participant-ranking",
            "expected a participant-v4 package for the selected target")
    for k in ("measurement_commit","certificate_sha256"):
        require(m.get(k)==c.get(k),"participant config/manifest mismatch")
    for k in ("measurement_commit","launcher_commit"):
        pin(m.get(k),COMMIT)
    for k in ("lock_sha256","reference_archive_sha256","series_sha256","certificate_sha256"):
        pin(c.get(k),SHA)
    cert=member(archive,files,P+"lab-cert.pem")
    require(c.get("certificate")=="lab-cert.pem"
            and sha256(cert).hexdigest()==c["certificate_sha256"]
            and cert.count(b"-----BEGIN CERTIFICATE-----")==1
            and b"PRIVATE KEY" not in cert,"invalid participant public certificate")
    return {"protocol":"participant-v4","launcher_commit":m["launcher_commit"],
            "measurement_commit":m["measurement_commit"],
            "measurement_lock_sha256":c["lock_sha256"]}


def diagnostic(archive,files,target):
    launch="Start Diagnostics"+TARGETS[target]
    tools=(["tools/uv/uv","tools/git/bin/git"] if target=="macos-arm64" else [])
    require_files(files,D,[launch,*tools,"distribution.json","diagnostic-config.json",
                             "diagnostic_launcher.py","READ ME.txt"],
                  executable=[launch,*tools] if target=="macos-arm64" else [])
    m=manifest(archive,files,D+"distribution.json")
    c=manifest(archive,files,D+"diagnostic-config.json")
    require(set(c)=={"schema_version","protocol","target","repository",
                      "measurement_commit","python_version","lock_sha256"}
            and all(m.get(k)==v for k,v in c.items())
            and c["schema_version"]==1 and c["protocol"]=="integrated-diagnostics-v1"
            and c["target"]==target and c["python_version"]=="3.12.16",
            "diagnostic config/manifest mismatch or unsupported protocol")
    pin(c["measurement_commit"],COMMIT)
    pin(c["lock_sha256"],SHA)
    require(not any(k.endswith(("/lab-config.json","/lab-cert.pem"))
                    or "private key" in k or "register saved results" in k
                    or "view rankings" in k for k in files),
            "diagnostics must remain local only")
    return {"protocol":c["protocol"],"measurement_commit":c["measurement_commit"],
            "measurement_lock_sha256":c["lock_sha256"],"python_version":c["python_version"]}


def instructions(target):
    ext=TARGETS[target]
    return (
        "LASERBENCH | PRIVATE LAB CANDIDATE\n\n"
        "Extract the entire ZIP once. Do not run a launcher from inside the ZIP.\n"
        "STANDARD TEST (recommended for ordinary users)\n"
        f"  LaserBench/Start LaserBench{ext}\n"
        "  Enter your assigned machine alias and START. Keep the PC awake and plugged in.\n"
        "  Target about 10 minutes of measurement, plus initial automated setup.\n"
        "  Actual time and coverage vary. Review the local report and practical settings.\n"
        "  Type REGISTER only if you consent to submission on the authorized lab network.\n\n"
        f"RANKINGS ONLY: LaserBench/View Rankings{ext}\n"
        f"RETRY SAVED SUBMISSION: LaserBench/Register Saved Results{ext}\n"
        "Neither requires a new measurement. Retain local results when offline.\n\n"
        "OPTIONAL ADVANCED DIAGNOSTICS (not needed for ranking)\n"
        f"  LaserBench Diagnostics/Start Diagnostics{ext}\n"
        "  Focused: 15 minute budget; Full: 60 minute budget. Actual runtime varies.\n"
        "  Local reports only. No submission or leaderboard score.\n"
        "  Do not run the standard test and advanced diagnostics simultaneously.\n\n"
        "The two folders have independent version pins, environments and output directories.\n"
        "First-time setup needs internet. No administrator privileges or manual shell setup expected.\n"
        "Respect OS and institutional security restrictions; contact the lab administrator if blocked.\n"
        "This candidate requires private physical and network acceptance before general distribution.\n"
    )


def build(target, participant_zip, participant_sha, diagnostic_zip, diagnostic_sha, output):
    require(target in TARGETS,"unsupported target")
    output=Path(output)
    require(not output.resolve().is_relative_to(ROOT.resolve()),
            "write private kit outside the repository")
    require(not output.exists(),"output already exists")
    created=False
    try:
        with Path(participant_zip).open("rb") as ps, Path(diagnostic_zip).open("rb") as ds:
            verified(ps,participant_sha)
            verified(ds,diagnostic_sha)
            with ZipFile(ps) as pz, ZipFile(ds) as dz:
                pf,df=checked_members(pz),checked_members(dz)
                require(len(pf)+len(df)+2<=MAX_MEMBERS and sum(
                    i.file_size for i,_ in [*pf.values(),*df.values()])<=MAX_EXPANDED,
                    "combined kit exceeds packaging limits")
                pinfo=participant(pz,pf,target)
                dinfo=diagnostic(dz,df,target)
                info={"schema_version":1,"kind":"private-lab-release-kit-candidate","target":target,
                      "participant":{**pinfo,"input_zip_sha256":participant_sha},
                      "diagnostics":{**dinfo,"input_zip_sha256":diagnostic_sha},
                      "default":"participant","approved_for_release":False}
                with output.open("xb") as stream:
                    created=True
                    with ZipFile(stream,"w") as out:
                        copy_members(pz,out,pf,"")
                        copy_members(dz,out,df,"")
                        add_bytes(out,"READ FIRST.txt",instructions(target).encode("utf-8"))
                        add_bytes(out,"release-kit.json",json.dumps(info,indent=2).encode("utf-8"))
                # Detect input changes while copying, in addition to ZIP CRC checks.
                require(digest(ps)==participant_sha and digest(ds)==diagnostic_sha,
                        "input changed during assembly")
        with output.open("rb") as stream:
            return digest(stream)
    except BaseException:
        if created:
            output.unlink(missing_ok=True)
        raise


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--target",choices=TARGETS,required=True)
    p.add_argument("--participant-zip",type=Path,required=True)
    p.add_argument("--participant-sha256",required=True)
    p.add_argument("--diagnostic-zip",type=Path,required=True)
    p.add_argument("--diagnostic-sha256",required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args(argv)
    try:
        print("Private candidate SHA-256:",build(a.target,a.participant_zip,a.participant_sha256,
              a.diagnostic_zip,a.diagnostic_sha256,a.output))
    except (OSError,ValueError,TypeError,KeyError,BadZipFile) as exc:
        p.error(str(exc))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
