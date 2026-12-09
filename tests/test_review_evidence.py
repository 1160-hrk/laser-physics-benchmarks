"""Coverage, provenance and tamper tests; no numerical integration here."""
from importlib.util import spec_from_file_location,module_from_spec
from pathlib import Path
import copy
import unittest

SPEC=spec_from_file_location("review_evidence",Path(__file__).resolve().parents[1]/"scripts"/"review_evidence.py")
review=module_from_spec(SPEC)
SPEC.loader.exec_module(review)


class EvidenceTests(unittest.TestCase):
    def fixture(self):
        provenance={"commit":"a"*40,"lock_sha256":"b"*64,"catalog_sha256":"c"*64,"packages":{}}
        inputs={}
        for group,(_,kind,ids) in review.GROUPS.items():
            rows=[]
            for ident in ids:
                for profile,scale in ([("standard",1.),("quick",1.),("quick",.1)]
                                      if group=="quantum" else [("standard",1.)]):
                    case=review.get_case(ident,profile)
                    rows.append({"id":ident,"profile":profile,"solver_tolerance_scale":scale,
                                 "passed":True,"production_validator_passed":True,
                                 "validation_tol":case.parameters.get("validation_tol",1e-10)})
            report={"kind":kind,"schema_version":1,"official":False,"passed":True,"rows":rows}
            envelope={"schema_version":1,"kind":"scientific-review-evidence","group":group,
                      "provenance":provenance,"standard_identities":review.validate_report(group,report),
                      "report":report,"report_sha256":review.digest(review.canonical(report))}
            inputs[group]=review.canonical(envelope)
        return inputs,provenance

    def test_complete(self):
        inputs,p=self.fixture()
        result=review.combine(inputs,p)
        self.assertEqual(len(result["standard_cases"]),16)
        self.assertFalse(result["official"])

    def test_missing_group(self):
        inputs,p=self.fixture()
        del inputs["optical"]
        with self.assertRaises(ValueError):
            review.combine(inputs,p)

    def test_mixed_provenance(self):
        inputs,p=self.fixture()
        with self.assertRaises(ValueError):
            review.combine(inputs,{**p,"commit":"d"*40})

    def test_digest_and_duplicate_coverage(self):
        inputs,p=self.fixture()
        obj=review.read_json(inputs["quantum"])
        obj["report"]["rows"][0]["passed"]=False
        inputs["quantum"]=review.canonical(obj)
        with self.assertRaises(ValueError):
            review.combine(inputs,p)
        obj["report"]["rows"][0]["passed"]=True
        obj["report"]["rows"].append(copy.deepcopy(obj["report"]["rows"][0]))
        obj["report_sha256"]=review.digest(review.canonical(obj["report"]))
        inputs["quantum"]=review.canonical(obj)
        with self.assertRaises(ValueError):
            review.combine(inputs,p)

    def test_invalid_numbers(self):
        with self.assertRaises(ValueError):
            review.read_json(b'{"x":NaN}')
        with self.assertRaises(ValueError):
            review.read_json(b'{"x":1,"x":2}')
