"""Synthetic package, launcher consent, and exact checkout evidence tests."""
from hashlib import sha256
from pathlib import Path
import json
import sys
import tempfile
import unittest
from zipfile import ZipFile

SCRIPTS=Path(__file__).resolve().parents[1]/"scripts"
sys.path.insert(0,str(SCRIPTS))
try:
    import build_diagnostic_distribution as dist
    import diagnostic_launcher as launcher
finally:
    sys.path.pop(0)
from test_lab_distribution import zipped, file

COMMIT="a"*40
LOCK=b"fixture lock\n"
REPO="https://github.com/example/benchmark.git"


def source(root,commit,path):
    assert commit==COMMIT
    return LOCK if path=="uv.lock" else b"fixture source"


def cfg(target="windows-x64"):
    return {"schema_version":1,"protocol":"integrated-diagnostics-v1","target":target,
            "repository":REPO,"measurement_commit":COMMIT,"python_version":launcher.PYTHON_PIN,
            "lock_sha256":sha256(LOCK).hexdigest()}


def mac_tools():
    return zipped([file("uv/uv",executable=True),file("git/bin/git",b"#!/bin/sh\n",True),
                   file("licenses/NOTICE")]+[file(n) for n in dist.MACOS_ADAPTER_FILES])


class DistributionTests(unittest.TestCase):
    def test_windows_package(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"windows.zip"
            digest=dist.build("windows-x64",REPO,COMMIT,path,read_source=source)
            self.assertEqual(digest,sha256(path.read_bytes()).hexdigest())
            with ZipFile(path) as z:
                self.assertEqual(json.loads(z.read(dist.PREFIX+"diagnostic-config.json")),cfg())
                self.assertEqual(len(z.namelist()),6)
                script=z.read(dist.PREFIX+"Start Diagnostics.cmd")
                self.assertIn(b"Get-FileHash",script)
                self.assertIn(b'set "PSModulePath=%SystemRoot%\\System32\\WindowsPowerShell\\v1.0\\Modules"',script)
                self.assertIn(b'"%SystemRoot%\\System32\\WindowsPowerShell\\v1.0\\powershell.exe"',script)
                self.assertIn(b"run --no-project --managed-python",script)
                self.assertIn(b"\r\n",script)
                self.assertNotIn(b"ExecutionPolicy",script)
                self.assertFalse(any("lab-config" in n or "Ranking" in n for n in z.namelist()))
            with self.assertRaises(ValueError):
                dist.build("windows-x64",REPO,COMMIT,path,read_source=source)
            self.assertEqual(digest,sha256(path.read_bytes()).hexdigest())

    def test_mac_package_and_digest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            tools=root/"tools.zip"
            tools.write_bytes(mac_tools())
            path=root/"mac.zip"
            for digest in ("0"*64,sha256(tools.read_bytes()).hexdigest()):
                if digest=="0"*64:
                    with self.assertRaises(ValueError):
                        dist.build("macos-arm64",REPO,COMMIT,path,tools_zip=tools,
                                   tools_sha256=digest,read_source=source)
                    self.assertFalse(path.exists())
                else:
                    dist.build("macos-arm64",REPO,COMMIT,path,tools_zip=tools,
                               tools_sha256=digest,read_source=source)
            with ZipFile(path) as z:
                self.assertEqual(json.loads(z.read(dist.PREFIX+"diagnostic-config.json")),cfg("macos-arm64"))
                for n in ("Start Diagnostics.command","tools/uv/uv","tools/git/bin/git"):
                    self.assertTrue(z.getinfo(dist.PREFIX+n).external_attr>>16&0o111)
                self.assertIn(b"git/prepare.sh",z.read(dist.PREFIX+"Start Diagnostics.command"))

    def test_config_allowlist(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"config.json"
            for data in (cfg(),{**cfg(),"server":"private"},{**cfg(),"repository":"https://user@github.com/a/b.git"},
                         {**cfg(),"measurement_commit":"main"},{**cfg(),"python_version":"3.12"}):
                p.write_text(json.dumps(data),encoding="utf-8")
                if data==cfg():
                    self.assertEqual(launcher.config(p),data)
                else:
                    with self.assertRaises(ValueError):
                        launcher.config(p)


class LauncherTests(unittest.TestCase):
    def fake(self,dirty=False):
        calls=[]
        def execute(args,cwd,*,capture=False):
            calls.append(list(args))
            if args[:2]==["git","clone"]:
                p=Path(args[-1])
                p.mkdir()
                (p/"uv.lock").write_bytes(LOCK)
            elif "rev-parse" in args:
                return COMMIT.encode()+b"\n"
            elif "status" in args:
                return b" M file" if dirty else b""
            elif "show" in args:
                return LOCK
            elif "scripts/run_diagnostics.py" in args:
                output=Path(args[args.index("--output-dir")+1])
                output.mkdir(parents=True)
                (output/"index.html").write_text("fixture",encoding="utf-8")
            return None
        return execute,calls

    def test_cancel_and_start(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"local diagnostics"
            execute,calls=self.fake()
            answers=iter(["machine-a",""])
            self.assertEqual(launcher.workflow(cfg(),root,"uv",execute=execute,
                                               ask=lambda _:next(answers)),0)
            self.assertFalse(root.exists())
            self.assertFalse(calls)
            answers=iter(["machine-a","1","START"])
            opened=[]
            self.assertEqual(launcher.workflow(cfg(),root,"uv",execute=execute,
                         ask=lambda _:next(answers),opener=opened.append),0)
            self.assertEqual(len(opened),1)
            cmd=next(c for c in calls if "scripts/run_diagnostics.py" in c)
            self.assertEqual(cmd[cmd.index("--profile")+1],"focused")
            self.assertEqual(cmd[cmd.index("--commit")+1],COMMIT)
            self.assertEqual(cmd[cmd.index("--python")+1],"3.12.16")
            self.assertEqual(cmd[cmd.index("--alias")+1],"machine-a")
            self.assertFalse((root/"active.lock").exists())
            self.assertTrue(list((root/"runs").glob("*/index.html")))
            # Setup-only may reuse the checkout; never launches measurement.
            calls.clear()
            launcher.workflow(cfg(),root,"uv",execute=execute,setup_only=True)
            self.assertFalse(any("clone" in c or "scripts/run_diagnostics.py" in c for c in calls))

    def test_dirty_and_existing_lock(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"local"
            execute,calls=self.fake(dirty=True)
            with self.assertRaisesRegex(ValueError,"not clean"):
                launcher.workflow(cfg(),root,"uv",execute=execute,setup_only=True)
            self.assertTrue((root/("measurement-"+COMMIT)/"uv.lock").is_file())
            self.assertFalse((root/"active.lock").exists())
            (root/"active.lock").write_text("fixture")
            with self.assertRaisesRegex(ValueError,"stale lock"):
                launcher.workflow(cfg(),root,"uv",execute=execute,setup_only=True)
            self.assertEqual((root/"active.lock").read_text(),"fixture")


if __name__=="__main__":
    unittest.main()
