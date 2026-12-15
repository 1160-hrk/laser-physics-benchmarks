"""Private assembly tests: no real configuration, network or tool execution."""
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile
import unittest
from zipfile import ZipFile

SCRIPTS=Path(__file__).resolve().parents[1]/"scripts"
sys.path.insert(0,str(SCRIPTS))
try:
    import build_lab_release_kit as kit
finally:
    sys.path.pop(0)
from test_lab_distribution import file,zipped


def encode(obj):
    return json.dumps(obj).encode()


def participant_files(target):
    ext=kit.TARGETS[target]
    cert=b"-----BEGIN CERTIFICATE-----\nfixture\n-----END CERTIFICATE-----\n"
    cfg={"server":"https://192.0.2.1:443","certificate":"lab-cert.pem",
         "certificate_sha256":sha256(cert).hexdigest(),"network_name":"Fixture",
         "source_networks":["192.0.2.0/24"],"repository":"https://github.com/example/bench.git",
         "measurement_commit":"a"*40,"lock_sha256":"c"*64,
         "reference_archive_sha256":"d"*64,"series_sha256":"e"*64,
         "ranking_kind":"participant-ranking"}
    m={"schema_version":1,"target":target,"protocol":"participant-v4",
       "launcher_commit":"b"*40,"measurement_commit":cfg["measurement_commit"],
       "certificate_sha256":cfg["certificate_sha256"]}
    names=["Start LaserBench"+ext,"View Rankings"+ext,"Register Saved Results"+ext]
    tools=["tools/uv/uv","tools/git/bin/git"] if target=="macos-arm64" else []
    return [file(kit.P+n,executable=True) for n in names+tools]+[
        file(kit.P+n) for n in ("launcher/uv.lock","launcher/pyproject.toml",
        "launcher/scripts/lab_measure.py","READ ME.txt")]+[
        file(kit.P+"distribution.json",encode(m)),
        file(kit.P+"lab-config.json",encode(cfg)),file(kit.P+"lab-cert.pem",cert)]


def diagnostic_files(target):
    c={"schema_version":1,"protocol":"integrated-diagnostics-v1","target":target,
       "repository":"https://github.com/example/bench.git","measurement_commit":"f"*40,
       "python_version":"3.12.16","lock_sha256":"c"*64}
    names=["Start Diagnostics"+kit.TARGETS[target]]
    if target=="macos-arm64":
        names+=["tools/uv/uv","tools/git/bin/git"]
    return [file(kit.D+n,executable=True) for n in names]+[
        file(kit.D+"diagnostic-config.json",encode(c)),
        file(kit.D+"distribution.json",encode({**c,"tools_sha256":None})),
        file(kit.D+"diagnostic_launcher.py"),file(kit.D+"READ ME.txt")]


class KitTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.p=self.root/"p.zip"
        self.d=self.root/"d.zip"
        self.out=self.root/"candidate.zip"

    def inputs(self,target,pfiles=None,dfiles=None):
        self.p.write_bytes(zipped(participant_files(target) if pfiles is None else pfiles))
        self.d.write_bytes(zipped(diagnostic_files(target) if dfiles is None else dfiles))
        return sha256(self.p.read_bytes()).hexdigest(),sha256(self.d.read_bytes()).hexdigest()

    def assemble(self,target,hashes):
        return kit.build(target,self.p,hashes[0],self.d,hashes[1],self.out)

    def test_both_platforms_preserve_every_original_member(self):
        for target in kit.TARGETS:
            with self.subTest(target=target):
                h=self.inputs(target)
                result=self.assemble(target,h)
                self.assertEqual(result,sha256(self.out.read_bytes()).hexdigest())
                with ZipFile(self.out) as z:
                    self.assertIsNone(z.testzip())
                    for path in (self.p,self.d):
                        with ZipFile(path) as orig:
                            for name in orig.namelist():
                                self.assertEqual(z.read(name),orig.read(name))
                                self.assertEqual(z.getinfo(name).external_attr,
                                                 orig.getinfo(name).external_attr)
                    m=json.loads(z.read("release-kit.json"))
                    self.assertFalse(m["approved_for_release"])
                    self.assertEqual(m["default"],"participant")
                    self.assertEqual(m["participant"]["input_zip_sha256"],h[0])
                    self.assertEqual(m["diagnostics"]["input_zip_sha256"],h[1])
                    self.assertNotEqual(m["participant"]["measurement_commit"],
                                        m["diagnostics"]["measurement_commit"])
                    self.assertNotIn("192.0.2.1",json.dumps(m))
                    text=z.read("READ FIRST.txt").decode()
                    self.assertIn("REGISTER only if you consent",text)
                    self.assertIn("No submission or leaderboard score",text)
                with self.assertRaises(ValueError):
                    self.assemble(target,h)
                self.assertEqual(result,sha256(self.out.read_bytes()).hexdigest())
                self.out.unlink()

    def test_wrong_hash_and_target(self):
        h=self.inputs("windows-x64")
        for target,hashes in (("windows-x64",("0"*64,h[1])),("macos-arm64",h)):
            with self.assertRaises((ValueError,KeyError)):
                self.assemble(target,hashes)
            self.assertFalse(self.out.exists())

    def test_reject_unsafe_member_and_nonlocal_diagnostic(self):
        for extra in (file("../escape"),file(kit.D+"lab-config.json"),
                      file(kit.D+"View Rankings.cmd")):
            h=self.inputs("windows-x64",dfiles=diagnostic_files("windows-x64")+[extra])
            with self.assertRaises(ValueError):
                self.assemble("windows-x64",h)
            self.assertFalse(self.out.exists())

    def test_invalid_protocol_and_certificate(self):
        p=participant_files("windows-x64")
        for name,change in (("distribution.json",{"protocol":"participant-v3"}),
                            ("lab-config.json",{"certificate_sha256":"0"*64})):
            edited=[]
            for n,b,mode in p:
                if n==kit.P+name:
                    b=encode({**json.loads(b),**change})
                edited.append((n,b,mode))
            h=self.inputs("windows-x64",pfiles=edited)
            with self.assertRaises(ValueError):
                self.assemble("windows-x64",h)
            self.assertFalse(self.out.exists())

    def test_missing_macos_executable_and_saved_retry(self):
        p=participant_files("macos-arm64")
        broken=[file(n,b,False) if n.endswith("Start LaserBench.command")
                else (n,b,mode) for n,b,mode in p]
        for files in (broken,[v for v in p if "Register Saved Results" not in v[0]]):
            h=self.inputs("macos-arm64",pfiles=files)
            with self.assertRaises((ValueError,KeyError)):
                self.assemble("macos-arm64",h)
            self.assertFalse(self.out.exists())


if __name__=="__main__":
    unittest.main()
