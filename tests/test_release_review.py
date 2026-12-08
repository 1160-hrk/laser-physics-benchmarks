import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from laserbench.registry import cases
from laserbench.release_review import audit,catalog,PACKAGE_PINS


def fixture():
    env={"git":{"commit":"a"*40,"dirty":False},"python":"3.12.1",
         "packages":dict(PACKAGE_PINS),"system":"Darwin","architecture":"arm64",
         "cpu_model":"fixture","logical_cpus":8,"ram_bytes":16*1024**3,"wsl":False}
    rows=[{"case":c.metadata(),"status":"passed","requested_native_threads":1,
           "requested_repeats":3,"requested_warmup":True,"times_s":[1.,2.,3.],
           "median_s":2.,"checks":[{"passed":True,"warmup":i==0} for i in range(4)]}
          for c in cases() if c.profile=="standard"]
    return {"schema_version":1,"environment":env,"cases":rows}


class ReviewTests(unittest.TestCase):
    def test_catalog_digest(self):
        c=catalog()
        digest=c.pop("catalog_sha256")
        self.assertEqual(digest,hashlib.sha256(json.dumps(c,sort_keys=True,
            separators=(",",":"),allow_nan=False).encode()).hexdigest())
        self.assertEqual(len(c["cases"]),len(cases()))
        self.assertFalse(c["official_scoring_enabled"])

    def test_core_review_is_not_official(self):
        r=audit(fixture(),profile="standard")
        self.assertTrue(r["passes_recorded_review_checks"])
        self.assertEqual(len(r["rows"]),16)
        self.assertEqual(len(r["excluded"]),2)
        self.assertFalse(r["official_eligible"])
        self.assertTrue(r["release_blockers"])
        self.assertTrue(all(not row["official_eligible"] for row in r["rows"]))

    def test_missing_dirty_invalid_and_threads(self):
        for change in ("missing","dirty","invalid","threads","pools","package"):
            with self.subTest(change=change):
                obj=fixture()
                if change=="missing": obj["cases"].pop(0)
                if change=="dirty": obj["environment"]["git"]["dirty"]=True
                if change=="invalid": obj["cases"][0]["checks"][1]["passed"]=False
                if change=="threads": obj["cases"][0]["requested_native_threads"]=4
                if change=="pools": obj["cases"][0]["native_threadpools"]=[{"num_threads":4}]
                if change=="package": obj["environment"]["packages"]["numpy"]="0"
                self.assertFalse(audit(obj,profile="standard")["passes_recorded_review_checks"])

    def test_cli_and_source_hash(self):
        from laserbench.cli import main
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"input.json"
            p.write_text(json.dumps(fixture()),encoding="utf-8")
            out=Path(d)/"review.json"
            self.assertEqual(main(["audit",str(p),"--profile","standard","--output",str(out)]),0)
            r=json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(r["source_sha256"],hashlib.sha256(p.read_bytes()).hexdigest())
            self.assertFalse(r["official_eligible"])
            self.assertEqual(main(["catalog","--output",str(Path(d)/"catalog.json")]),0)
