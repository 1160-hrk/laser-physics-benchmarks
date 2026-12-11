"""Synthetic packaging and Windows PowerShell tests; no actual downloads."""
import importlib.util
import json
from hashlib import sha256
from pathlib import Path
import os
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from test_lab_distribution import zipped, file

SCRIPTS=Path(__file__).resolve().parents[1]/"scripts"
sys.path.insert(0,str(SCRIPTS))
try:
    spec=importlib.util.spec_from_file_location("build_windows_pilot",SCRIPTS/"build_windows_pilot.py")
    pilot=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pilot)
finally:
    sys.path.pop(0)


class WindowsPilotTests(unittest.TestCase):
    def test_wrappers(self):
        start=pilot.wrapper().decode()
        view=pilot.wrapper(True).decode()
        self.assertIn("--ranking-only --config",view)
        self.assertNotIn("--ranking-only",start)
        for name in ("lab-config.json", "lab-cert.pem", "launcher\\uv.lock",
                     "launcher\\scripts\\lab_measure.py", "launcher\\pyproject.toml"):
            self.assertLess(start.index(name),start.index("powershell.exe"))
        self.assertIn("Failed path:",start)
        self.assertIn("Extract All",start)
        self.assertLess(start.index("Get-FileHash"),start.index("Expand-Archive"))
        self.assertNotIn("ExecutionPolicy",start)
        self.assertNotIn("Invoke-Expression",start)
        self.assertNotIn("latest",start)
        for _,url,digest,_ in pilot.TOOLS:
            self.assertIn(url,start)
            self.assertIn(digest,start)
        self.assertLess(max(map(len,start.splitlines())),8000)

    @unittest.skipUnless(sys.platform=="win32","Windows cmd required")
    def test_incomplete_package_stops_before_tool_setup(self):
        with TemporaryDirectory(prefix="pilot missing config ") as d:
            root=Path(d)
            (root/"start-test.cmd").write_bytes(pilot.wrapper())
            result=subprocess.run(["cmd.exe","/d","/c","start-test.cmd"],cwd=root,
                                  input="\n",capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,2,result.stdout+result.stderr)
            self.assertIn("Failed path:",result.stdout)
            self.assertIn("lab-config.json",result.stdout)
            self.assertIn("Extract All",result.stdout)
            self.assertFalse((root/"tools").exists())

    def test_private_package(self):
        with TemporaryDirectory() as d:
            root=Path(d)
            cert=root/"cert.pem"
            cert.write_bytes(b"-----BEGIN CERTIFICATE-----\nfixture\n-----END CERTIFICATE-----\n")
            config=root/"config.json"
            cfg={"certificate":str(cert),"certificate_sha256":sha256(cert.read_bytes()).hexdigest(),
                 "measurement_commit":"a"*40}
            source=zipped([file(n) for n in ("scripts/lab_measure.py","pyproject.toml","uv.lock",
                     "LICENSE","src/laserbench/ranking_snapshot.py")])
            out=root/"pilot.zip"
            with patch.object(pilot,"load_config",return_value=(cfg,None)):
                digest=pilot.build(config,"b"*40,out,source_archive=lambda *args:source)
                with self.assertRaises(ValueError):
                    pilot.build(config,"b"*40,out,source_archive=lambda *args:source)
            self.assertEqual(digest,sha256(out.read_bytes()).hexdigest())
            with ZipFile(out) as archive:
                self.assertIn("LaserBench/Start LaserBench.cmd",archive.namelist())
                self.assertIn("LaserBench/View Rankings.cmd",archive.namelist())
                self.assertFalse(any(n.endswith(".exe") for n in archive.namelist()))
                packaged=json.loads(archive.read("LaserBench/lab-config.json"))
                self.assertEqual(packaged["certificate"],"lab-cert.pem")
                self.assertEqual(archive.read("LaserBench/lab-cert.pem"),cert.read_bytes())

    def test_participant_package_has_three_separate_actions(self):
        with TemporaryDirectory() as d:
            root=Path(d)
            cert=root/"cert.pem"
            cert.write_bytes(b"-----BEGIN CERTIFICATE-----\nfixture\n-----END CERTIFICATE-----\n")
            cfg={"certificate":str(cert),"certificate_sha256":sha256(cert.read_bytes()).hexdigest(),
                 "measurement_commit":"a"*40,"reference_archive_sha256":"c"*64,
                 "ranking_kind":"participant-ranking"}
            from build_lab_distribution import ADAPTIVE_SOURCE, PARTICIPANT_SOURCE
            names=set(("scripts/lab_measure.py","pyproject.toml","uv.lock","LICENSE",
                       "src/laserbench/ranking_snapshot.py")+ADAPTIVE_SOURCE+PARTICIPANT_SOURCE)
            source=zipped([file(n) for n in sorted(names)])
            out=root/"pilot.zip"
            with patch.object(pilot,"load_config",return_value=(cfg,None)):
                pilot.build(root/"config.json","b"*40,out,source_archive=lambda *args:source)
            with ZipFile(out) as archive:
                start=archive.read("LaserBench/Start LaserBench.cmd").decode()
                view=archive.read("LaserBench/View Rankings.cmd").decode()
                retry=archive.read("LaserBench/Register Saved Results.cmd").decode()
                self.assertNotIn("--register-saved",start)
                self.assertNotIn("--ranking-only",start)
                self.assertIn("--ranking-only --config",view)
                self.assertIn("--register-saved --config",retry)
                self.assertNotIn("--ranking-only",retry)
                self.assertIn("Get-FileHash",retry)
                self.assertEqual(json.loads(archive.read("LaserBench/distribution.json"))["protocol"],
                                 "participant-v3")
                self.assertIn(b"REGISTER",archive.read("LaserBench/READ ME.txt"))
                self.assertFalse(any(n.endswith(".exe") for n in archive.namelist()))
        with self.assertRaises(ValueError):
            pilot.wrapper(True,register_saved=True)

    @unittest.skipUnless(sys.platform=="win32","Windows PowerShell required")
    def test_existing_tools_no_download(self):
        with TemporaryDirectory(prefix="pilot fixture ") as d:
            root=Path(d)
            for name,_,_,exe in pilot.TOOLS:
                path=root/"tools"/name/exe
                path.parent.mkdir(parents=True)
                path.write_bytes(b"not executed")
            env={**os.environ,"ROOT":str(root)}
            # The existing-tool path runs the exact PowerShell setup command.
            # Fixture files are never executed or sent to the server.
            result=subprocess.run(["powershell.exe","-NoProfile","-NonInteractive","-Command",pilot.tool_setup()],
                                  env=env,capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)
            (root/"tools"/"uv"/"uv.exe").unlink()
            result=subprocess.run(["powershell.exe","-NoProfile","-NonInteractive","-Command",pilot.tool_setup()],
                                  env=env,capture_output=True,text=True,timeout=30)
            self.assertNotEqual(result.returncode,0)


if __name__=="__main__":
    unittest.main()
