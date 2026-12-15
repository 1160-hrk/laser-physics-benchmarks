"""Offline explorer is a view of exact validated comparison groups."""
from hashlib import sha256
from base64 import b64encode
from html.parser import HTMLParser
import unittest

from laserbench.advisor_explorer import (
    describe, metric, setting, ordered_members, practical_summary,
    render_explorer, EXPLORER_SCRIPT, EXPLORER_CSP,
)


class Structure(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids=[]
        self.cards=[]
        self.options=[]
        self.links=[]
        self.scripts=[]
        self.in_script=False

    def handle_starttag(self, tag, attrs):
        a=dict(attrs)
        if "id" in a:
            self.ids.append(a["id"])
        if "data-explorer-group" in a:
            self.cards.append(a["data-explorer-group"])
        if tag=="option" and "data-family" in a:
            self.options.append((a["value"],a["data-family"],a["data-objective"]))
        if tag=="a":
            self.links.append(a.get("href"))
        if tag=="script":
            self.in_script=True

    def handle_endtag(self, tag):
        if tag=="script":
            self.in_script=False

    def handle_data(self, data):
        if self.in_script:
            self.scripts.append(data)


def group(*,kind="native-size-map",id="NM01",n=512,higher=False,
          aliases=("a","b"),values=(2.,1.)):
    c={"kind":kind,"workload":{"case":{"id":id,"algorithm":"synthetic",
       "parameters":{"n":n}}},"higher_is_better":higher,
       "metric":"test","unit":"jobs/s" if higher else "s",
       "provenance":{"commit":"a"*40}}
    members=[{"alias":alias,"source_id":i,"provenance":{"commit":"a"*40},
              "preferred":{"value":v,"threads":1},"fastest":{"value":v,"threads":1}}
             for i,(alias,v) in enumerate(zip(aliases,values),1)]
    return {"contract":c,"members":members,
            "best_observed_alias":None if len(set(aliases))!=len(aliases) or len(aliases)<2 else aliases[0] if higher else aliases[1]}


class ExplorerTests(unittest.TestCase):
    def test_exact_shape_and_objective(self):
        fft={"kind":"fft-shape-diagnostic","workload":{"spec":{"shape":[64,16384],"name":"large-batch"},
             "backend":"scipy"},"provenance":{"commit":"a"*40}}
        family,obj,n,size,variant,_=describe(fft)
        self.assertIn("FFT",family)
        self.assertEqual((obj,n,size),("latency",1048576,"64 × 16384"))
        self.assertIn("scipy",variant)
        memory={"kind":"memory-working-set-map","workload":{"spec":{"array_bytes":96*2**20}},
                "provenance":{"commit":"a"*40}}
        self.assertEqual(describe(memory)[1:4],("bandwidth",96*2**20,"96 MiB"))
        tdse={"kind":"quantum-size-map","workload":{"problem":{"n":128,"bandwidth":30.,"duration":4.},
              "requested_threads":1},"provenance":{"commit":"a"*40}}
        self.assertIn("bandwidth = 30",describe(tdse)[3])
        self.assertEqual(describe(tdse)[0],"TDSE time evolution")
        self.assertIn("fixed 1 thread",describe(tdse)[4])
        self.assertEqual(metric(0.001,"s"),"1 ms")
        self.assertEqual(metric(1e9,"bytes/s"),"1 GB/s")
        self.assertIn("no explicit workers",setting({"workers":None}))
        self.assertIn("4 processes × 2 threads",setting({"processes":4,"threads":2}))

    def test_practical_order_and_ambiguity(self):
        for higher in (False,True):
            g=group(higher=higher)
            order=ordered_members(g)
            self.assertEqual(order[0]["alias"],"a" if higher else "b")
            self.assertTrue(practical_summary(order).endswith(order[0]["alias"]))
        g=group(aliases=("a","a"))
        self.assertIn("Duplicate alias",practical_summary(ordered_members(g)))
        self.assertIn("One eligible machine",practical_summary(g["members"][:1]))
        g=group(values=(1.,1.))
        self.assertIn("Equal observed",practical_summary(ordered_members(g)))

    def test_markup_one_card_per_contract_and_safe_script(self):
        g=group(aliases=("<script>alert(1)</script>","b"))
        other=group(kind="hybrid-size-map",higher=True)
        report={"sources":[{"id":i,"machine":{"cpu_model":"<img src=x onerror=alert(1)>",
                 "ram_bytes":2**35}} for i in (1,2)],
                "comparisons":[g,other]}
        out=render_explorer(report)
        parser=Structure()
        parser.feed(out)
        self.assertEqual(sorted(parser.cards),["1","2"])
        self.assertEqual(sorted(v[0] for v in parser.options),["1","2"])
        self.assertEqual({v[2] for v in parser.options},{"latency","throughput"})
        self.assertEqual(set(parser.links),{"#evidence-1","#evidence-2"})
        self.assertEqual(len(set(parser.ids)),len(parser.ids))
        self.assertEqual(parser.scripts,[EXPLORER_SCRIPT])
        self.assertEqual(EXPLORER_CSP,"'sha256-"+b64encode(sha256(EXPLORER_SCRIPT.encode()).digest()).decode()+"'")
        self.assertNotIn("<script>alert(1)</script>",out)
        self.assertNotIn("<img src=x",out)
        self.assertIn("&lt;script&gt;",out)
        self.assertIn("32 GiB reported RAM",out)
        self.assertIn("No eligible measured workload",render_explorer({"sources":[],"comparisons":[]}))


if __name__=="__main__":
    unittest.main()
