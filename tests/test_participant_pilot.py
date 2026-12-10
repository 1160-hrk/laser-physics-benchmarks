"""Synthetic timing tests for bounded participant calibration; not speed evidence."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from laserbench.participant_pilot import grid,search,run_pilot,CORE,NATIVE
from laserbench.measurement_policy import FFT_CASES
from laserbench.memory_capacity import logical_bytes


class ParticipantPilotTests(unittest.TestCase):
    def test_grid(self):
        for n in (1,2,14,64,192,1024):
            points=grid(n,n//2)
            self.assertEqual(points[0],1)
            self.assertIn(n,points)
            self.assertLessEqual(len(points),5)
            self.assertEqual(len(set(points)),len(points))
        self.assertEqual(grid(0,None),[])

    def test_confirmation_and_deadline(self):
        now=[0.]
        def run(n,phase,i,until):
            self.assertGreaterEqual(until-now[0],1)
            now[0]+=1
            return float(n)
        r=search([1,8,4],run,higher=True,deadline=20,clock=lambda:now[0])
        self.assertTrue(r["search_complete"])
        self.assertEqual(r["choice"]["fastest"]["parallelism"],8)
        self.assertEqual(r["finalists"],[8,4])
        self.assertEqual(len(r["confirmed"][0]["samples"]),3)
        now[0]=0.
        r=search([1,8,4],run,higher=True,deadline=5,clock=lambda:now[0])
        self.assertFalse(r["search_complete"])
        self.assertTrue(all(len(x["samples"])==3 for x in r["confirmed"]))

    def test_full_synthetic_run(self):
        def serial(c,*,repeats,threads,timeout,warmup):
            elapsed=1/threads
            return {"case":c.metadata(),"status":"passed","requested_native_threads":threads,
                    "requested_repeats":repeats,"requested_warmup":warmup,
                    "requested_fft_workers":threads if c.id in FFT_CASES else None,
                    "times_s":[elapsed]*repeats,"median_s":elapsed,
                    "checks":[{"passed":True,"warmup":i==0} for i in range(repeats+1)]}
        def parallel(mode,c,options,target,timeout,path,**kw):
            return {"configurations":[{"n":int(options[0])}]}
        def bandwidth(n,it,k,*,timeout):
            return {"status":"passed","validation_passed":True,"elements":n,
                    "iterations":it,"workers":k,"logical_bytes":logical_bytes(n,it),
                    "elapsed_s":1/k,"bandwidth_bytes_s":logical_bytes(n,it)*k}
        with TemporaryDirectory() as d,patch("laserbench.participant_pilot.process_metric",
                  side_effect=lambda raw,row:(float(row["n"]),row["n"],None)):
            root=Path(d)/"pilot"
            r=run_pilot(root,serial=serial,parallel=parallel,bandwidth=bandwidth,
                        environment=lambda:{"physical_cpus":4,"cpu_model":"test"},
                        scope=lambda:{},available=lambda:4,admit=lambda *a:{"workers":4})
            self.assertEqual(r["expected"],len(CORE)+len(NATIVE)+2)
            self.assertEqual(r["valid"],r["expected"])
            self.assertEqual(r["state"],"complete")
            self.assertFalse(r["scored"])
            self.assertTrue((root/"results.html").is_file())
            self.assertTrue((root/"participant-pilot.json").is_file())
