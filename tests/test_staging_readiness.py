"""Linux staging readiness checks on disposable managed databases."""
from importlib.util import spec_from_file_location,module_from_spec
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from test_leaderboard import make_bundle
from laserbench import ranking_store as store, participant_store as members

SPEC=spec_from_file_location("check_staging",Path(__file__).resolve().parents[1]/"scripts"/"check_staging.py")
check=module_from_spec(SPEC)
SPEC.loader.exec_module(check)


@unittest.skipUnless(sys.platform=="linux" and hasattr(os,"geteuid") and os.geteuid()!=0,
                     "requires Linux non-root fixture")
class StagingReadinessTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve()
        self.root.chmod(0o700)
        self.db=self.root/"rank.sqlite3"
        ref=self.root/"ref.zip"
        digest=make_bundle(ref)
        store.initialize(self.db,ref,digest,"Reference")
        members.enable(self.db)
        self.db.chmod(0o600)
        self.cert=self.root/"cert.pem"
        self.key=self.root/"key.pem"
        subprocess.run(["openssl","req","-x509","-newkey","rsa:2048","-nodes","-days","1",
                        "-subj","/CN=127.0.0.1","-addext","subjectAltName=IP:127.0.0.1",
                        "-keyout",str(self.key),"-out",str(self.cert)],
                       check=True,capture_output=True,timeout=30)
        self.key.chmod(0o600)
        self.cert.chmod(0o600)
        self.env={"LASERBENCH_RANKING_DB":str(self.db),"LASERBENCH_RANKING_HOST":"127.0.0.1:8443",
                  "LASERBENCH_STAGING_CERT":str(self.cert),"LASERBENCH_STAGING_KEY":str(self.key)}
        self.uid=os.geteuid()

    def runtime(self,name):
        return "27.0.1" if name=="gunicorn" else check.PACKAGE_PINS[name]

    def test_valid_and_private_output(self):
        result=check.run(self.env,self.uid,runtime=self.runtime)
        self.assertTrue(result["passed"],result)
        self.assertFalse(result["production_ready"])
        self.assertNotIn(str(self.root),str(result))
        self.assertFalse(list(self.root.glob(".ranking-health-*")))

    def test_unsafe_config(self):
        for env in ({**self.env,"GUNICORN_CMD_ARGS":"--workers 2"},
                    {**self.env,"LASERBENCH_RANKING_HOST":"0.0.0.0:8443"}):
            self.assertFalse(check.run(env,self.uid,runtime=self.runtime)["checks"]["configuration_and_permissions"])
        self.key.chmod(0o644)
        self.assertFalse(check.run(self.env,self.uid,runtime=self.runtime)["passed"])

    def test_symlink_key(self):
        link=self.root/"link.pem"
        link.symlink_to(self.key)
        result=check.run({**self.env,"LASERBENCH_STAGING_KEY":str(link)},self.uid,runtime=self.runtime)
        self.assertFalse(result["passed"])

    def test_bad_key_and_unmanaged_database(self):
        self.key.write_text("not a key")
        result=check.run(self.env,self.uid,runtime=self.runtime)
        self.assertFalse(result["checks"]["certificate_key_and_expiry"])
        self.assertTrue(result["checks"]["verified_database_snapshot"])
        # An ordinary local database is not a managed service database.
        p=self.root/"local.sqlite3"
        ref=self.root/"ref.zip"
        from hashlib import sha256
        store.initialize(p,ref,sha256(ref.read_bytes()).hexdigest(),"Reference")
        p.chmod(0o600)
        result=check.run({**self.env,"LASERBENCH_RANKING_DB":str(p)},self.uid,runtime=self.runtime)
        self.assertFalse(result["checks"]["verified_database_snapshot"])

    def test_pilot_requires_exact_mode_and_certificate_identity(self):
        pilot={**self.env,"LASERBENCH_RANKING_MODE":"open-lab",
               "LASERBENCH_RANKING_PILOT_HOST":"192.0.2.10:18443"}
        missing=check.run(pilot,self.uid,runtime=self.runtime)
        self.assertTrue(missing["checks"]["configuration_and_permissions"])
        self.assertFalse(missing["checks"]["certificate_key_and_expiry"])
        for invalid in ({**pilot,"LASERBENCH_RANKING_MODE":"managed"},
                        {**pilot,"LASERBENCH_RANKING_PILOT_HOST":"0.0.0.0:18443"},
                        {**pilot,"LASERBENCH_RANKING_PILOT_HOST":"example.invalid:18443"},
                        {**pilot,"LASERBENCH_RANKING_PILOT_HOST":"192.0.2.10:443"}):
            result=check.run(invalid,self.uid,runtime=self.runtime)
            self.assertFalse(result["checks"]["configuration_and_permissions"])
        subprocess.run(["openssl","req","-x509","-newkey","rsa:2048","-nodes","-days","1",
                        "-subj","/CN=127.0.0.1","-addext","subjectAltName=IP:127.0.0.1,IP:192.0.2.10",
                        "-keyout",str(self.key),"-out",str(self.cert)],
                       check=True,capture_output=True,timeout=30)
        self.key.chmod(0o600)
        self.cert.chmod(0o600)
        self.assertTrue(check.run(pilot,self.uid,runtime=self.runtime)["passed"])

    def test_dns_mode_requires_exact_san(self):
        dns={**self.env,"LASERBENCH_RANKING_MODE":"open-lab",
             "LASERBENCH_RANKING_DNS_HOST":"bench.example.invalid"}
        result=check.run(dns,self.uid,runtime=self.runtime)
        self.assertTrue(result["checks"]["configuration_and_permissions"])
        self.assertFalse(result["checks"]["certificate_key_and_expiry"])
        for invalid in ({**dns,"LASERBENCH_RANKING_MODE":"managed"},
                        {**dns,"LASERBENCH_RANKING_PILOT_HOST":"192.0.2.10:18443"},
                        {**dns,"LASERBENCH_RANKING_DNS_HOST":"192.0.2.10"},
                        {**dns,"LASERBENCH_RANKING_DNS_HOST":"*.example.invalid"}):
            result=check.run(invalid,self.uid,runtime=self.runtime)
            self.assertFalse(result["checks"]["configuration_and_permissions"])
        subprocess.run(["openssl","req","-x509","-newkey","rsa:2048","-nodes","-days","1",
                        "-subj","/CN=bench.example.invalid","-addext","subjectAltName=DNS:bench.example.invalid",
                        "-keyout",str(self.key),"-out",str(self.cert)],
                       check=True,capture_output=True,timeout=30)
        self.key.chmod(0o600)
        self.cert.chmod(0o600)
        self.assertTrue(check.run(dns,self.uid,runtime=self.runtime)["passed"])
        wrong={**dns,"LASERBENCH_RANKING_DNS_HOST":"wrong.example.invalid"}
        self.assertFalse(check.run(wrong,self.uid,runtime=self.runtime)["checks"]["certificate_key_and_expiry"])

    def test_root_rejected(self):
        self.assertFalse(check.run(self.env,0,runtime=self.runtime)["passed"])


if __name__=="__main__":
    unittest.main()
