"""External JSON Schema checks in a dedicated test-only CI environment."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

from laserbench.registry import get_case
from laserbench.runner import run
from laserbench.parallel import run_parallel
from laserbench.comparison import compare
from laserbench.release_review import audit


@unittest.skipUnless(importlib.util.find_spec("jsonschema"),"optional schema test validator")
class SchemaTests(unittest.TestCase):
    def test_real_smoke_outputs(self):
        from jsonschema import Draft202012Validator
        schema=json.loads((Path(__file__).resolve().parents[1]/"schemas"/
                           "results-v1.schema.json").read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        validator=Draft202012Validator(schema)
        single=run([get_case("SM01","smoke")],repeats=1,warmup=False)
        validator.validate(single)
        validator.validate(compare(single,single))
        validator.validate(audit(single,profile="standard"))
        with tempfile.TemporaryDirectory() as d:
            result=run_parallel("sweep",get_case("QD01","smoke"),["1"],4,60,
                                Path(d)/"sweep.json",engine="warm")
            validator.validate(result)
            validator.validate(compare(result,result))
            validator.validate(audit(result))
            result["timed_scope"]="cold-job-batch-wall-v1"
            self.assertFalse(validator.is_valid(result))
        single["cases"][0]["median_s"]=-1
        self.assertFalse(validator.is_valid(single))

    def test_revision3_chemistry_path_schema(self):
        from jsonschema import Draft202012Validator
        from copy import deepcopy
        schema=json.loads((Path(__file__).resolve().parents[1]/"schemas"/
                           "results-v1.schema.json").read_text(encoding="utf-8"))
        validator=Draft202012Validator(schema)
        data=run([get_case("SM01","smoke")],repeats=1,warmup=False)
        row=data["cases"][0]
        for ident,extra in (("CH01",{"rks":{"jk_cache_bytes":[123]}}),
                            ("CH02",{"mp2_ovov_storage":["numpy.ndarray"]})):
            row["case"]=get_case(ident,"standard").metadata()
            path={"rhf":{"jk_cache_bytes":[123]},**extra}
            row["checks"][0]["chemistry_path"]=path
            validator.validate(data)
            bad=deepcopy(data)
            bad["cases"][0]["checks"][0].pop("chemistry_path")
            self.assertFalse(validator.is_valid(bad))
            bad["cases"][0]["case"]["revision"]=2
            validator.validate(bad)
            path["rhf"]["jk_cache_bytes"]=[True]
            self.assertFalse(validator.is_valid(data))
