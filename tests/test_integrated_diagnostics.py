"""Integrated suite allocation, failure handling and raw advisor integration."""
from pathlib import Path
import tempfile
import unittest

from laserbench import native_map
from laserbench.integrated_diagnostics import allocate, make_plan, run_suite
from test_workload_advisor import env, opts, PROVENANCE
from test_native_map import fixture


class IntegratedDiagnosticsTests(unittest.TestCase):
    def test_fixed_plan_and_allocation(self):
        plan=make_plan("focused")
        self.assertEqual([p["stage"] for p in plan],["native","fft","memory"])
        self.assertEqual(allocate(885,plan),354)
        self.assertEqual(allocate(3585,make_plan("full")),1091)
        self.assertEqual(allocate(90,plan),30)
        self.assertEqual(allocate(29.9,plan),None)
        self.assertEqual(allocate(8000,make_plan("focused",["fft"])),3600)
        self.assertEqual([p["stage"] for p in make_plan("full",["hybrid","fft"])],
                         ["fft","hybrid"])
        self.assertTrue(make_plan("focused",["fft"],True)[0]["options"]["include_fftw"])
        for stages in ([],["fft","fft"],["quantum"]):
            with self.assertRaises(ValueError):
                make_plan("focused",stages)
        with self.assertRaises(ValueError):
            make_plan("focused",["native"],True)

    def test_actual_advisor_integration(self):
        def runner(root,*,budget_s,provenance,**options):
            return native_map.characterize(root,budget_s=budget_s,
                execute=lambda c,*,threads,**kw:fixture(c,threads),**opts(),**options)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"suite"
            r=run_suite(root,alias="machine-a",provenance=PROVENANCE,
                        stages=["native"],runners={"native":runner},
                        environment=env,scope=lambda:{"search_cpu_limit":2})
            self.assertEqual(r["state"],"completed")
            self.assertEqual(r["stages"][0]["eligible_points"],6)
            self.assertEqual(r["advisor"]["comparison_groups"],6)
            self.assertTrue((root/"advisor"/"workload-advisor.json").is_file())
            html=(root/"index.html").read_text(encoding="utf-8")
            self.assertIn("advisor/workload-advisor.html",html)
            self.assertNotIn(str(root),html)

    def test_budget_reallocation_and_failures(self):
        t=[0.]
        calls=[]
        def runner(root,*,budget_s,**kw):
            calls.append((root.name,budget_s))
            t[0]+=10
            if root.name=="native":
                raise RuntimeError("private path must not be exported")
            return {"state":"partial"}
        def inspect(alias,root,index):
            return {"coverage":[{"state":"eligible"},{"state":"excluded"}]},[{}]
        def writer(inputs,root):
            self.assertEqual([p.name for _,p in inputs],["fft","memory"])
            return {"sources":[{},{}],"comparisons":[{}]}
        with tempfile.TemporaryDirectory() as tmp:
            r=run_suite(Path(tmp)/"suite",alias="a",provenance=PROVENANCE,
                budget_s=180,runners={k:runner for k in ("native","fft","memory")},
                inspect=inspect,advisor_writer=writer,environment=env,scope=lambda:{},
                clock=lambda:t[0])
            self.assertEqual(calls,[("native",66),("fft",103),("memory",145)])
            self.assertEqual(r["state"],"partial")
            self.assertEqual(r["stages"][0]["reason"],"RuntimeError")
            self.assertEqual(r["advisor"]["state"],"written")

    def test_budget_exhaustion(self):
        t=[0.]
        calls=[]
        def runner(root,*,budget_s,**kw):
            calls.append(root.name)
            t[0]+=60
            return {"state":"partial"}
        with tempfile.TemporaryDirectory() as tmp:
            r=run_suite(Path(tmp)/"suite",alias="a",provenance=PROVENANCE,
                budget_s=60,runners={"native":runner},environment=env,scope=lambda:{},
                clock=lambda:t[0],inspect=lambda *a:({"coverage":[]},[]),
                advisor_writer=lambda *a:{"sources":[],"comparisons":[]})
            self.assertEqual(calls,["native"])
            self.assertEqual([s["state"] for s in r["stages"]],["partial","skipped","skipped"])
            self.assertEqual(r["state"],"partial")

    def test_interrupt_and_scope_drift(self):
        for interrupted in (True,False):
            scopes=iter([{},{"changed":not interrupted}])
            calls=[]
            def runner(root,**kw):
                calls.append(root.name)
                return {"state":"interrupted" if interrupted else "completed"}
            def writer(*a):
                self.fail("advisor must not be written")
            with tempfile.TemporaryDirectory() as tmp:
                r=run_suite(Path(tmp)/"suite",alias="a",provenance=PROVENANCE,
                    runners={k:runner for k in ("native","fft","memory")},
                    environment=env,scope=lambda:next(scopes),advisor_writer=writer,
                    inspect=lambda *a:({"coverage":[{"state":"eligible"}]},[{}]))
                self.assertEqual(r["state"],"interrupted" if interrupted else "partial")
                self.assertEqual(r["advisor"]["reason"],"operator_interrupt" if interrupted else "suite_environment_drift")
                self.assertEqual(calls,["native"] if interrupted else ["native","fft","memory"])


if __name__=="__main__":
    unittest.main()
