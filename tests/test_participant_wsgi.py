"""Short-series API/browser integration with real SQLite and synthetic inspection."""
from functools import partial
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import json
import unittest

from laserbench import adaptive_store,participant_ranking_store as store
from laserbench.adaptive_wsgi import Application
from laserbench.participant_wsgi import create_app
from laserbench.participant_client import check_board
from laserbench.adaptive_client import check_board as check_adaptive
from laserbench.adaptive_snapshot import render_snapshot
import test_adaptive_wsgi
from test_participant_ranking_store import projection,COMMIT,LOCK


class ParticipantWSGITests(unittest.TestCase):
    request=test_adaptive_wsgi.AdaptiveWSGITests.request

    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db=Path(tmp.name)/"participant.sqlite3"
        def inspect(raw,**kw):
            p=projection(raw,**kw)
            for key,r in p["metrics"].items():
                if not key.startswith("core/") and r["state"]=="valid":
                    r["parallelism"]=4
                    r["recommended_parallelism"]=2
                    r["choice"]={"fastest":{"parallelism":4,"value":r["value"]},
                                 "recommended":{"parallelism":2,"value":r["value"]},
                                 "near_best_settings":[2,4]}
            return p
        contract=adaptive_store.StoreContract(store.APPLICATION_ID,"participant-ranking",12,
                                               inspect,store.compare_projections)
        self.backend=SimpleNamespace(config=adaptive_store.config,**{
            name:partial(getattr(adaptive_store,name),contract=contract)
            for name in ("database","initialize","preview","confirm_checked","board")})
        self.backend.initialize(self.db,b"reference","Reference",commit=COMMIT,lock=LOCK,
                                expected_digest=sha256(b"reference").hexdigest())
        self.app=Application(self.db,"bench.example.invalid",backend=self.backend,default_metric="overall")

    def test_flow_and_views(self):
        status,data,_=self.request("GET","/v2/board")
        self.assertEqual(status,200)
        board=json.loads(data)
        cfg={"reference_archive_sha256":board["reference_archive_sha256"],
             "series_sha256":board["series_sha256"],"measurement_commit":COMMIT,"lock_sha256":LOCK}
        check_board(board,cfg)
        with self.assertRaises(ValueError):
            check_adaptive(board,cfg)
        for raw,alias in ((b"candidate","Machine"),(b"partial","Partial")):
            status,data,_=self.request("POST","/v2/preview","alias="+alias,raw,"application/zip")
            self.assertEqual(status,200)
            ticket=json.loads(data)["ticket"]
            body=json.dumps({"ticket":ticket,"consent":False}).encode()
            self.assertEqual(self.request("POST","/v2/confirm",body=body,kind="application/json")[0],400)
            body=json.dumps({"ticket":ticket,"consent":True}).encode()
            self.assertEqual(self.request("POST","/v2/confirm",body=body,kind="application/json")[0],200)
            self.assertEqual(self.request("POST","/v2/confirm",body=body,kind="application/json")[0],400)
        status,body,_=self.request("GET","/")
        self.assertEqual(status,200)
        self.assertIn("Overall",body)
        self.assertIn("Not ranked",body)
        self.assertIn("Participant series",body)
        status,body,_=self.request("GET","/machine","alias=Machine")
        self.assertEqual(status,200)
        self.assertIn("Measured operating guidance",body)
        self.assertIn("2 requested threads",body)
        self.assertEqual(self.request("GET","/compare","a=Reference&b=Machine")[0],200)
        self.assertEqual(self.request("GET","/","metric=native")[0],200)
        self.assertEqual(self.request("GET","/v2/board",HTTP_HOST="wrong.invalid")[0],403)
        self.assertIn("participant ranking",render_snapshot(self.backend.board(self.db),"test"))
        # Production factory accepts the participant DB and rejects adaptive-only DB types.
        self.assertIsNotNone(create_app(self.db,"bench.example.invalid"))
