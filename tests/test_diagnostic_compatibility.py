"""Review boundaries, raw replay and safe integrated suite selection."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from laserbench import native_map, hybrid_map
from laserbench.diagnostic_compatibility import (
    POLICY, STAGE87, STAGE88, LOCK, comparison_contract,
)
from laserbench.integrated_diagnostics import run_suite
from laserbench.workload_advisor import assemble, write, suite_sources
from test_workload_advisor import env, PINS
import test_native_map as native_test
import test_hybrid_map as hybrid_test


def opts(commit, *, cpu=2, model="fixture", python="3.12.16", lock=LOCK):
    def environment():
        return {**env(), "cpu_model":model, "physical_cpus":cpu,
                "logical_cpus":cpu, "python":python,
                "git":{"commit":commit,"dirty":False}}
    return {"environment":environment, "scope":lambda:{"search_cpu_limit":cpu},
            "available":lambda:cpu,
            "provenance":{"commit":commit,"lock_sha256":lock,"packages":PINS}}


def native(root, commit, n=4096, **kw):
    return native_map.characterize(root,tiers=3,cases=("NM01",),dimensions=[n],
        execute=lambda c,threads,**k:native_test.fixture(c,threads),**opts(commit,**kw))


class ReviewedComparisonTests(unittest.TestCase):
    def test_exact_scope_and_provenance(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            native(root/"old", STAGE87)
            native(root/"new", STAGE88)
            inputs=[("old",root/"old"),("new",root/"new")]
            self.assertEqual(len(assemble(inputs)["comparisons"]),2)
            result=write(inputs,root/"out",compatibility=POLICY)
            self.assertEqual(len(result["comparisons"]),1)
            group=result["comparisons"][0]
            self.assertEqual(len(group["members"]),2)
            self.assertEqual(group["contract"]["reviewed_source_set"]["commits"],[STAGE87,STAGE88])
            self.assertNotIn("commit",group["contract"]["provenance"])
            self.assertEqual([m["provenance"]["commit"] for m in group["members"]],[STAGE87,STAGE88])
            self.assertEqual(result["sources"][1]["provenance"]["commit"],STAGE88)
            html=(root/"out"/"workload-advisor.html").read_text(encoding="utf-8")
            self.assertIn(STAGE87[:12],html)
            self.assertIn(STAGE88[:12],html)
            self.assertIn(POLICY,html)
            self.assertNotIn(str(root),html)
            for name, changes in [
                ("unknown-commit", {"commit":"c"*40}),
                ("unknown-lock", {"lock_sha256":"d"*64}),
                ("other-python", {"python":"3.12.15"}),
                ("other-profile", {"runtime_profile":"custom"}),
            ]:
                row=deepcopy(group["members"][1])
                row["provenance"].update(changes)
                self.assertNotIn("reviewed_source_set",comparison_contract(row,POLICY),name)
            row=deepcopy(group["members"][1])
            row["provenance"]["packages"]={"numpy":"different"}
            self.assertNotEqual(comparison_contract(row,POLICY),group["contract"])
            with self.assertRaises(ValueError):
                assemble(inputs,compatibility="arbitrary")

    def test_outside_scope_and_duplicate_alias(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for tag,commit in (("old",STAGE87),("new",STAGE88)):
                native(root/tag,commit,n=512)
            r=assemble([("a",root/"old"),("b",root/"new")],compatibility=POLICY)
            self.assertEqual(len(r["comparisons"]),2)
            native(root/"a",STAGE87)
            native(root/"b",STAGE88)
            r=assemble([("same",root/"a"),("same",root/"b")],compatibility=POLICY)
            self.assertIsNone(r["comparisons"][0]["best_observed_alias"])
            native(root/"c",STAGE88,model="different")
            with self.assertRaisesRegex(ValueError,"inconsistent machine"):
                assemble([("same",root/"a"),("same",root/"c")],compatibility=POLICY)

    def test_hybrid_revision_replay_and_invalid_repair(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            # Use unchanged successful jobs as a historical revision-1
            # fixture, and an observed cap in the revision-2 fixture.
            old=hybrid_map.characterize(root/"old",tiers=1,kinds=("gemm","eigh","tdse","fft"),
                execute=hybrid_test.fixture,memory=lambda:64*2**30,**opts(STAGE87))
            old["revision"]=1
            (root/"old"/"hybrid-map.json").write_text(json.dumps(old),encoding="utf-8")
            new=hybrid_map.characterize(root/"new",tiers=1,kinds=("gemm","eigh","tdse","fft"),
                execute=hybrid_test.clamped_fixture,memory=lambda:64*2**30,
                **opts(STAGE88,cpu=36))
            inputs=[("old",root/"old"),("new",root/"new")]
            r=assemble(inputs,compatibility=POLICY)
            self.assertEqual(len(r["comparisons"]),5)
            self.assertEqual(sum(len(g["members"])==2 for g in r["comparisons"]),3)
            # Reject a claimed repair if its original numerical evidence
            # fails; the compatible source policy never bypasses ingest.
            trial=new["points"][0]["trials"][0]
            journal=root/"new"/trial["journal"]
            obj=json.loads(journal.read_text(encoding="utf-8"))
            obj["jobs"][0]["checks"][0]["passed"]=False
            journal.write_text(json.dumps(obj)+"\n",encoding="utf-8")
            r=assemble(inputs,compatibility=POLICY)
            self.assertEqual(sum(len(g["members"])==2 for g in r["comparisons"]),2)
            self.assertEqual(r["sources"][1]["coverage"][0]["state"],"excluded")

    def test_suite_expansion_and_report_digest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"suite"
            o=opts(STAGE87)
            def runner(path,*,budget_s,provenance,**kw):
                return native_map.characterize(path,budget_s=budget_s,provenance=provenance,
                    execute=lambda c,threads,**k:native_test.fixture(c,threads),
                    **{k:v for k,v in o.items() if k!="provenance"},**kw)
            result=run_suite(root,alias="machine-a",provenance=o["provenance"],
                stages=["native"],runners={"native":runner},
                environment=o["environment"],scope=o["scope"])
            self.assertEqual(result["state"],"completed")
            self.assertEqual(suite_sources(root),[("machine-a",root/"native")])
            path=root/"native"/"native-map.json"
            path.write_text(path.read_text(encoding="utf-8")+"\n",encoding="utf-8")
            with self.assertRaisesRegex(ValueError,"digest"):
                suite_sources(root)


if __name__=="__main__":
    unittest.main()
