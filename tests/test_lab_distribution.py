"""Synthetic distribution assembly tests; never install or execute real tools."""
from hashlib import sha256
from importlib.util import spec_from_file_location,module_from_spec
from io import BytesIO
import json
from pathlib import Path
import os
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile, ZipInfo

SCRIPTS=Path(__file__).resolve().parents[1]/"scripts"
sys.path.insert(0,str(SCRIPTS))
try:
    spec=spec_from_file_location("build_lab_distribution",SCRIPTS/"build_lab_distribution.py")
    dist=module_from_spec(spec)
    spec.loader.exec_module(dist)
finally:
    sys.path.pop(0)


def zipped(files):
    buffer=BytesIO()
    with ZipFile(buffer,"w") as archive:
        for name,content,mode in files:
            info=ZipInfo(name)
            info.create_system=3
            info.external_attr=mode<<16
            archive.writestr(info,content)
    return buffer.getvalue()


def file(name,content=b"fixture",executable=False):
    return name,content,stat.S_IFREG|(0o755 if executable else 0o644)


class DistributionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.cert=b"-----BEGIN CERTIFICATE-----\nfixture\n-----END CERTIFICATE-----\n"
        (self.root/"certificate.pem").write_bytes(self.cert)
        self.cfg={"certificate":"certificate.pem","certificate_sha256":sha256(self.cert).hexdigest(),
                  "measurement_commit":"a"*40,"network_name":"Example lab"}
        self.config=self.root/"config.json"
        self.config.write_text(json.dumps(self.cfg),encoding="utf-8")
        self.tools=self.root/"tools.zip"
        self.out=self.root/"participant.zip"
        self.source=zipped([file(n) for n in ("src/laserbench/__init__.py","scripts/lab_measure.py",
                                              "pyproject.toml","uv.lock","README.md","LICENSE")])

    def tools_bytes(self,target,extra=()):
        required=dist.TARGETS[target][2]
        entries=[file(n,b"#!/bin/sh\n" if n=="git/bin/git" else b"fixture",executable=True) for n in required]
        if target.startswith("macos"):
            entries.extend(file(n) for n in dist.MACOS_ADAPTER_FILES)
        return zipped(entries+[file("licenses/NOTICE")]+list(extra))

    def package(self,target="windows-x64",raw=None,digest=None,source=None):
        raw=self.tools_bytes(target) if raw is None else raw
        self.tools.write_bytes(raw)
        with patch.object(dist,"load_config",return_value=(self.cfg,None)):
            return dist.build(self.config,self.tools,digest or sha256(raw).hexdigest(),
                              target,"b"*40,self.out,source_archive=lambda *args:
                              self.source if source is None else source)

    def test_windows_package(self):
        digest=self.package()
        self.assertEqual(digest,sha256(self.out.read_bytes()).hexdigest())
        with ZipFile(self.out) as archive:
            names=archive.namelist()
            self.assertIn("LaserBench/tools/git/cmd/git.exe",names)
            self.assertIn("LaserBench/launcher/uv.lock",names)
            self.assertIn("LaserBench/Start LaserBench.cmd",names)
            self.assertIn("LaserBench/View Rankings.cmd",names)
            self.assertIn(b"--ranking-only --config",archive.read("LaserBench/View Rankings.cmd"))
            self.assertNotIn("LaserBench/Start LaserBench.command",names)
            cfg=json.loads(archive.read("LaserBench/lab-config.json"))
            self.assertEqual(cfg["certificate"],"lab-cert.pem")
            self.assertEqual(archive.read("LaserBench/lab-cert.pem"),self.cert)
            script=archive.read("LaserBench/Start LaserBench.cmd")
            self.assertIn(b"Allow about 10 minutes",script)
            self.assertIn(b'--config "%ROOT%lab-config.json"',script)
            self.assertIn(b"run --locked --python 3.12",script)
            self.assertIn(b"\r\n",script)
        with self.assertRaises(ValueError):
            self.package()
        self.assertEqual(digest,sha256(self.out.read_bytes()).hexdigest())

    def test_adaptive_package_requires_new_source_and_accurate_message(self):
        self.cfg["reference_archive_sha256"]="c"*64
        with self.assertRaises(ValueError):
            self.package()
        names=("src/laserbench/__init__.py","scripts/lab_measure.py","pyproject.toml","uv.lock",
               "README.md","LICENSE",*dist.ADAPTIVE_SOURCE)
        self.package(source=zipped([file(n) for n in names]))
        with ZipFile(self.out) as archive:
            script=archive.read("LaserBench/Start LaserBench.cmd")
            self.assertNotIn(b"Allow about 10 minutes",script)
            self.assertIn(b"duration varies",script)
            self.assertEqual(json.loads(archive.read("LaserBench/distribution.json"))["protocol"],"adaptive-v2")

    def test_participant_package(self):
        self.cfg.update(reference_archive_sha256="c"*64,ranking_kind="participant-ranking")
        names=("src/laserbench/__init__.py","scripts/lab_measure.py","pyproject.toml","uv.lock",
               "README.md","LICENSE",*dist.ADAPTIVE_SOURCE,*dist.PARTICIPANT_SOURCE)
        self.package(source=zipped([file(n) for n in names]))
        with ZipFile(self.out) as archive:
            self.assertIn(b"--register-saved --config",archive.read("LaserBench/Register Saved Results.cmd"))
            self.assertIn(b"REGISTER",archive.read("LaserBench/READ ME.txt"))
            self.assertEqual(json.loads(archive.read("LaserBench/distribution.json"))["protocol"],"participant-v4")

    def test_mac_executable_modes(self):
        self.package("macos-arm64")
        with ZipFile(self.out) as archive:
            self.assertIn(b"--ranking-only --config",archive.read("LaserBench/View Rankings.command"))
            for n in ("Start LaserBench.command","View Rankings.command","tools/git/bin/git","tools/uv/uv"):
                self.assertTrue((archive.getinfo("LaserBench/"+n).external_attr>>16)&0o111)
            self.assertIn(b"lab-config.json",archive.read("LaserBench/Start LaserBench.command"))

    @unittest.skipIf(sys.platform=="win32","POSIX shell fixture")
    def test_mac_wrapper_executes_only_bundled_uv(self):
        setup=b"""export LASERBENCH_GIT_PYTHON="$adapter_tmp/env/bin/python"
export PATH="$tools_root/git/bin:$tools_root/uv:/usr/bin:/bin:/usr/sbin:/sbin"
printf '%s\\n' "$adapter_tmp" > "$tools_root/adapter-path.txt"
"""
        raw=zipped([file("uv/uv",b'#!/bin/sh\nprintf "%s\\n" "$@" > "$PWD/args.txt"\nprintf "%s\\n" "$LASERBENCH_GIT_PYTHON" > "$PWD/git-paths.txt"\n',True),
                    file("git/bin/git",b"#!/bin/sh\nexit 99\n",True),
                    file("git/prepare.sh",setup),file("licenses/NOTICE")]+
                   [file(n) for n in dist.MACOS_ADAPTER_FILES if n!="git/prepare.sh"])
        self.package("macos-arm64",raw=raw)
        extracted=self.root/"folder with spaces"
        with ZipFile(self.out) as archive:
            for member in archive.infolist():
                path=Path(archive.extract(member,extracted))
                path.chmod((member.external_attr>>16)&0o777)
        launch=extracted/"LaserBench"/"Start LaserBench.command"
        run=subprocess.run(["sh",str(launch)],capture_output=True,text=True,timeout=10)
        self.assertEqual(run.returncode,0,run.stderr)
        args=(launch.parent/"launcher"/"args.txt").read_text().splitlines()
        self.assertEqual(args[:7],["run","--locked","--python","3.12","python","-u","scripts/lab_measure.py"])
        self.assertEqual(args[7:],["--config",str((launch.parent/"lab-config.json").resolve())])
        paths=(launch.parent/"launcher"/"git-paths.txt").read_text().splitlines()
        temp=Path((launch.parent/"tools/adapter-path.txt").read_text().strip())
        self.assertEqual(len(paths),1)
        self.assertEqual(Path(paths[0]),temp/"env/bin/python")
        self.assertFalse(temp.exists())

    def test_mac_rejects_incomplete_or_native_git_tools(self):
        for raw in (zipped([file("uv/uv",executable=True),file("git/bin/git",executable=True),
                            file("licenses/NOTICE")]),
                    self.tools_bytes("macos-arm64",[file("git/libexec/git-core/git-remote-https")])):
            with self.assertRaises(ValueError):
                self.package("macos-arm64",raw=raw)
            self.assertFalse(self.out.exists())

    @unittest.skipIf(sys.platform=="win32","POSIX shell fixture")
    def test_mac_missing_config_reports_path(self):
        launch=self.root/"Start LaserBench.command"
        launch.write_text(dist.MACOS,encoding="utf-8")
        result=subprocess.run(["sh",str(launch)],capture_output=True,text=True,timeout=10)
        self.assertEqual(result.returncode,2,result.stdout+result.stderr)
        self.assertIn("Missing or inaccessible:",result.stdout)
        self.assertIn("lab-config.json",result.stdout)

    def test_bad_tools_digest_or_members(self):
        with self.assertRaises(ValueError):
            self.package(digest="0"*64)
        for entry in (file("../escape"),file("/absolute"),file("a/../escape"),
                      file("uv/UV.EXE"),file("uv/uv.exe/child"),file("CON"),
                      ("symlink",b"elsewhere",stat.S_IFLNK|0o777)):
            with self.subTest(entry=entry[0]):
                with self.assertRaises(ValueError):
                    self.package(raw=self.tools_bytes("windows-x64",[entry]))
                self.assertFalse(self.out.exists())

    def test_missing_tools_and_unexpected_source(self):
        with self.assertRaises(ValueError):
            self.package(raw=zipped([file("licenses/NOTICE")]))
        with self.assertRaises(ValueError):
            self.package(source=zipped([file("private.sqlite3")]))
        self.assertFalse(self.out.exists())

    def test_private_key_never_packaged(self):
        self.cert+=b"-----BEGIN PRIVATE KEY-----\nfixture"
        (self.root/"certificate.pem").write_bytes(self.cert)
        self.cfg["certificate_sha256"]=sha256(self.cert).hexdigest()
        with self.assertRaises(ValueError):
            self.package()
        self.assertFalse(self.out.exists())


if __name__=="__main__":
    unittest.main()
