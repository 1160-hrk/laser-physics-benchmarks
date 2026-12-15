"""Observed ranges must not masquerade as confidence or alter choices."""
import unittest

from laserbench.diagnostic_repeatability import repeatability, group_separation


class RepeatabilityTests(unittest.TestCase):
    def test_latency_and_rate_direction(self):
        settings=[{"threads":1,"value":1.0},{"threads":4,"value":0.98},
                  {"threads":8,"value":1.5}]
        samples=[[.95,1.,1.05],[.90,.98,1.08],[1.4,1.5,1.6]]
        r=repeatability(settings,settings[0],False,samples,"fresh-confirmation")
        self.assertEqual(r["preferred_status"],"sensitive_to_observed_variation")
        self.assertTrue(r["settings"][0]["median_near_best"])
        self.assertEqual(r["settings"][2]["observed_status"],"outside_95_across_observed_ranges")
        self.assertAlmostEqual(r["preferred_relative_spread"],.1)
        rates=[{"workers":1,"value":100.},{"workers":4,"value":80.}]
        r=repeatability(rates,rates[0],True,[[99.,100.,101.],[79.,80.,81.]],"fresh-confirmation")
        self.assertEqual(r["preferred_status"],"within_95_across_observed_ranges")
        self.assertEqual(r["settings"][1]["observed_status"],"outside_95_across_observed_ranges")

    def test_single_setting_fft_launch_medians_and_validation(self):
        s={"backend":"numpy","workers":None,"value":1.1,"cpu_equivalent":.8}
        r=repeatability([s],s,False,[[1.,1.4]],"independent-launch-median")
        self.assertEqual(r["preferred_status"],"only_setting")
        self.assertEqual(r["independent_repeats"],2)
        self.assertEqual(r["settings"][0]["value"],1.1)
        with self.assertRaises(ValueError):
            repeatability([s],s,False,[[1.,1.4,1.1]],"independent-launch-median")
        with self.assertRaises(ValueError):
            repeatability([s],s,False,[[1.,1.,1.]],"fresh-confirmation")
        with self.assertRaises(ValueError):
            repeatability([s],s,False,[[1.,float("nan")]],"independent-launch-median")
        with self.assertRaises(ValueError):
            repeatability([s,s],s,False,[[1.,1.4],[1.,1.4]],"independent-launch-median")

    def test_observed_machine_separation(self):
        def member(alias,vals):
            s={"threads":1,"value":vals[1]}
            return {"alias":alias,"fastest":s,
                    "repeatability":repeatability([s],s,False,[vals],"fresh-confirmation")}
        a=member("a",[1.,1.1,1.2])
        b=member("b",[1.3,1.4,1.5])
        c=member("c",[1.1,1.4,1.5])
        self.assertEqual(group_separation([a,b],"a",False),"observed_fastest_ranges_separated")
        self.assertEqual(group_separation([a,c],"a",False),"observed_fastest_ranges_not_separated")
        self.assertEqual(group_separation([a,b],None,False),"not_assigned")


if __name__=="__main__":
    unittest.main()
