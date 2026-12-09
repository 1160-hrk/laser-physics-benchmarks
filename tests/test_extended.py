"""Extended candidate registry contracts without costly CI workloads."""
import unittest
from unittest.mock import patch
from types import SimpleNamespace

from laserbench.registry import cases,get_case
from laserbench.runner import run_case
from laserbench.comparison import compare


EXPECTED={
    "NM01":("n",4096),"NM02":("n",4096),"NM03":("n",4000000),
    "NM04":("side",2048),"NM05":("n",64000000),
    "QD01":("n",16384),"QD02":("n",4096),"QD03":("n",768),
    "NL01":("n",32768),"NL02":("n",16384),
    "OP01":("n",131072),"OP02":("n",16384),"OP03":("n",8192),
    "LS01":("n",8192),"LS02":("n",16384),"LS03":("n",16384),
}


class ExtendedTests(unittest.TestCase):
    def test_fixed_core_catalog(self):
        ext={c.id:c for c in cases() if c.profile=="extended"}
        std={c.id:c for c in cases() if c.profile=="standard" and c.category!="quantum-chemistry"}
        self.assertEqual(set(ext),set(EXPECTED))
        self.assertEqual(set(ext),set(std))
        for ident,(key,size) in EXPECTED.items():
            with self.subTest(case=ident):
                a,b=std[ident],ext[ident]
                self.assertEqual(b.parameters[key],size)
                self.assertGreater(b.parameters[key],a.parameters[key])
                self.assertGreater(b.estimated_bytes,a.estimated_bytes)
                self.assertEqual(b.revision,2 if ident=="NL02" else a.revision)
                self.assertEqual(a.algorithm,b.algorithm)
                self.assertEqual(a.precision,b.precision)
                self.assertEqual(a.backend,b.backend)
                self.assertEqual(a.timed_scope,b.timed_scope)
                self.assertIs(a.prepare,b.prepare)
                self.assertIs(a.compute,b.compute)
                self.assertIs(a.validate,b.validate)
                self.assertFalse(b.scored)
                self.assertNotEqual(a.metadata()["input_digest"],b.metadata()["input_digest"])
                for k in a.parameters:
                    if k not in ("n","side","steps"):
                        self.assertEqual(a.parameters[k],b.parameters[k],k)

    def test_guard_prevents_large_worker_launch(self):
        case=get_case("NM02","extended")
        with patch("psutil.virtual_memory",return_value=SimpleNamespace(available=1024**3)), patch(
                "laserbench.runner.subprocess.run") as spawn:
            result=run_case(case,repeats=1,warmup=False)
        spawn.assert_not_called()
        self.assertEqual(result["status"],"skipped")
        self.assertEqual(result["case"]["profile"],"extended")

    def test_complete_coverage_required(self):
        rows=[{"case":get_case(i,"extended").metadata(),"status":"passed",
               "requested_repeats":1,"requested_warmup":False,"requested_native_threads":1,
               "times_s":[1.],"median_s":1.,"checks":[{"passed":True,"warmup":False}]}
              for i in EXPECTED]
        def obj(items):
            return {"schema_version":1,"environment":{},"cases":items}
        def overall(items):
            result=compare(obj(rows),obj(items))
            self.assertFalse(any(g["group"]=="overall-with-chemistry" for g in result["aggregates"]))
            return next(g for g in result["aggregates"] if g["group"]=="overall-core")
        full=overall(rows)
        self.assertEqual((full["matched"],full["expected"]),(16,16))
        self.assertAlmostEqual(full["relative_index"],1000.)
        partial=overall(rows[:-1])
        self.assertEqual(partial["matched"],15)
        self.assertIsNone(partial["relative_index"])
