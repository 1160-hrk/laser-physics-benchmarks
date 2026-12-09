"""Synthetic fixtures exercise intake and ranking, never hardware performance."""
import copy
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile, ZIP_DEFLATED

from laserbench.cli import main
from laserbench.leaderboard import build, inspect_bundle, read_bundle, render_html
from test_release_review import fixture
from test_benchmark_suite import sweep
from laserbench.registry import get_case


def make_bundle(path,scale=1.,mutation=None):
    core=fixture()
    core["cases"]=[r for r in core["cases"] if r["case"]["category"]!="quantum-chemistry"]
    for row in core["cases"]:
        row["times_s"]=[x*scale for x in row["times_s"]]
        row["median_s"]*=scale
    env=core["environment"]
    env["physical_cpus"]=8
    # Use a genuine protocol-shaped synthetic sweep and its exact environment.
    par=sweep("sweep",get_case("QD02","quick"),["1","auto"],32,1800,
              path.with_suffix(".scratch.json"),"warm")
    par["environment"]=copy.deepcopy(env)
    for row in par["configurations"]:
        if row["requested_workers"]=="auto":
            row["segments"][0]["admission"].update(workers=8,resolved_requested_workers=8)
            row["segments"][0]["admission"]["warm_pool_startup"]["workers"]=row["segments"][0]["admission"]["warm_pool_startup"]["workers"][:8]
        row["elapsed_s"]*=scale
        row["segments"][0]["elapsed_s"]*=scale
        row["valid_jobs_per_s"]/=scale
    m={"schema_version":1,"kind":"benchmark-suite","suite_revision":1,
       "profile":"standard","state":"completed","scored":False,
       "environment":copy.deepcopy(env),"environment_after":copy.deepcopy(env),
       "lock_sha256":"b"*64,"conditions_self_reported":{"ac":"yes","power_mode":"normal"}}
    objects={"core.json":core,"parallel.json":par,
             "guidance.json":{"schema_version":1,"kind":"operating-guidance","revision":1}}
    if mutation:
        mutation(m,objects)
    data={k:json.dumps(v,allow_nan=False).encode() for k,v in objects.items()}
    m["files"]={k:sha256(v).hexdigest() for k,v in data.items()}
    with ZipFile(path,"w",compression=ZIP_DEFLATED) as z:
        z.writestr("manifest.json",json.dumps(m))
        for k,v in data.items():
            z.writestr(k,v)
    return sha256(path.read_bytes()).hexdigest()


class RankingTests(unittest.TestCase):
    def test_reference_and_independent_scores(self):
        with tempfile.TemporaryDirectory() as d:
            ref,candidate=Path(d)/"ref.zip",Path(d)/"candidate.zip"
            digest=make_bundle(ref)
            make_bundle(candidate,2.)
            board=build(ref,digest,"Reference",[("Other",candidate)])
            self.assertFalse(board["official"])
            self.assertTrue(board["self_reported"])
            self.assertEqual(board["excluded"],[])
            self.assertEqual([r["alias"] for r in board["entries"]],["Reference","Other"])
            a,b=board["entries"]
            self.assertAlmostEqual(a["core_index"],1000.)
            self.assertAlmostEqual(b["core_index"],500.)
            self.assertAlmostEqual(b["auto_index"],500.)
            self.assertEqual(b["core_rank"],2)
            self.assertEqual(len(b["category_indices"]),5)
            self.assertEqual(len(b["case_indices"]),16)
            self.assertIn("Reference",render_html(board))
            with self.assertRaises(ValueError):
                build(ref,"0"*64,"Reference",[])
            output=Path(d)/"board.json"
            argv=["leaderboard","--reference",str(ref),"--reference-sha256",digest,
                  "--reference-alias","Reference","--entry","Other",str(candidate),
                  "--format","json","--output",str(output)]
            self.assertEqual(main(argv),0)
            self.assertEqual(json.loads(output.read_text())["reference_bundle_sha256"],digest)
            with self.assertRaises(SystemExit):
                main(argv)

    def test_exclusions_and_separate_parallel_metric(self):
        with tempfile.TemporaryDirectory() as d:
            ref=Path(d)/"ref.zip"
            digest=make_bundle(ref)
            for name,mutate in (
                ("missing",lambda m,o:o["core.json"]["cases"].pop()),
                ("invalid",lambda m,o:o["core.json"]["cases"][0].update(status="invalid")),
                ("lock",lambda m,o:m.update(lock_sha256="c"*64)),
                ("dirty",lambda m,o:m["environment"]["git"].update(dirty=True)),
                ("extra",lambda m,o:o.update({"../bad.json":{"schema_version":1}})),
                ("mismatch",lambda m,o:o["core.json"]["cases"][0].update(requested_native_threads=4))):
                with self.subTest(name=name):
                    p=Path(d)/(name+".zip")
                    make_bundle(p,2.,mutate)
                    board=build(ref,digest,"Reference",[(name,p)])
                    self.assertEqual(len(board["entries"]),1)
                    self.assertEqual(board["excluded"][0]["alias"],name)
            p=Path(d)/"capped.zip"
            def cap(m,o):
                o["parallel.json"]["configurations"][-1]["uninterrupted_uncapped_valid"]=False
            make_bundle(p,2.,cap)
            board=build(ref,digest,"Reference",[("Capped",p)])
            self.assertAlmostEqual(board["entries"][1]["core_index"],500.)
            self.assertIsNone(board["entries"][1]["auto_index"])

    def test_hash_and_archive_allowlist(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"input.zip"
            make_bundle(p)
            with ZipFile(p,"a") as z:
                z.writestr("../bad.json","{}")
            with self.assertRaises(ValueError):
                read_bundle(p)
            make_bundle(p)
            with ZipFile(p) as z:
                data={n:z.read(n) for n in z.namelist()}
            data["core.json"]+=b" "
            with ZipFile(p,"w") as z:
                for k,v in data.items():
                    z.writestr(k,v)
            with self.assertRaises(ValueError):
                read_bundle(p)

    def test_no_untrusted_guidance_in_output(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"input.zip"
            digest=make_bundle(p,mutation=lambda m,o:o["guidance.json"].update(text="<script>alert(1)</script>"))
            board=build(p,digest,"Test",[])
            self.assertNotIn("<script>",render_html(board))
            self.assertNotIn("alert(1)",json.dumps(board))
            with self.assertRaises(ValueError):
                inspect_bundle(p,"<script>")


    def test_explicit_cross_commit_series(self):
        with tempfile.TemporaryDirectory() as d:
            ref,candidate,policy=map(lambda n:Path(d)/n,("ref.zip","other.zip","series.json"))
            digest=make_bundle(ref)
            def new_commit(m,o):
                for env in (m["environment"],m["environment_after"],
                            o["core.json"]["environment"],o["parallel.json"]["environment"]):
                    env["git"]["commit"]="c"*40
            make_bundle(candidate,2.,new_commit)
            entries=[("Other",candidate)]
            self.assertEqual(len(build(ref,digest,"Reference",entries)["excluded"]),1)
            data={"schema_version":1,"kind":"leaderboard-series","series_id":"standard-preview-v1",
                  "reference_bundle_sha256":digest,"lock_sha256":"b"*64,
                  "approved_commits":["a"*40,"c"*40]}
            def write_policy():
                policy.write_text(json.dumps(data),encoding="utf-8")
                return sha256(policy.read_bytes()).hexdigest()
            h=write_policy()
            board=build(ref,digest,"Reference",entries,series_path=policy,series_sha256=h)
            self.assertEqual(board["excluded"],[])
            self.assertAlmostEqual(board["entries"][1]["core_index"],500.)
            self.assertEqual(board["series_sha256"],h)
            self.assertEqual(board["entries"][1]["commit"],"c"*40)
            self.assertIn("standard-preview-v1",render_html(board))
            with self.assertRaises(ValueError):
                build(ref,digest,"Reference",entries,series_path=policy)
            with self.assertRaises(ValueError):
                build(ref,digest,"Reference",entries,series_path=policy,series_sha256="0"*64)
            data["approved_commits"]=["a"*40]
            board=build(ref,digest,"Reference",entries,series_path=policy,series_sha256=write_policy())
            self.assertEqual(len(board["excluded"]),1)
            data["approved_commits"]=["a"*40,"c"*40]
            data["lock_sha256"]="d"*64
            with self.assertRaises(ValueError):
                build(ref,digest,"Reference",entries,series_path=policy,series_sha256=write_policy())
            data["lock_sha256"]="b"*64
            data["reference_bundle_sha256"]="e"*64
            with self.assertRaises(ValueError):
                build(ref,digest,"Reference",entries,series_path=policy,series_sha256=write_policy())
