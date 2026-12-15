"""Real short-pilot orchestration to archive replay and transactional storage."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from participant_fixture import make_archive,COMMIT
from laserbench import participant_ranking_store as store
from laserbench.participant_validation import pack
from laserbench.runner import save_json
import json


class ParticipantPipelineTests(unittest.TestCase):
    def test_full_pipeline_and_mutation(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            ref,lock,rp=make_archive(root/"reference")
            candidate,_,cp=make_archive(root/"candidate",partial=True,factor=2.)
            db=root/"participant.sqlite3"
            store.initialize(db,ref.read_bytes(),"Reference",commit=COMMIT,lock=lock,
                             expected_digest=rp["archive_sha256"])
            p=store.preview(db,candidate.read_bytes(),"Candidate")
            self.assertEqual(p["projection"]["valid"],10)
            self.assertTrue(store.confirm_checked(db,p)["added"])
            entry=store.board(db)["entries"][1]
            self.assertIsNone(entry["groups"]["overall"]["index"])
            self.assertAlmostEqual(entry["groups"]["core"]["index"],500)
            # Change one process error above tolerance in a finalist's evidence.
            path=candidate.parent/"process-QD02-quick"/"confirm-2-1.json"
            raw=json.loads(path.read_text())
            raw["configurations"][0]["job_evidence"]["batches"][0]["jobs"][0][2]=1.
            save_json(raw,path)
            changed=root/"changed.zip"
            pack(candidate.parent,changed)
            projected=store.project(changed.read_bytes(),COMMIT,lock)
            self.assertEqual(projected["valid"],9)
            self.assertIsNone(projected["metrics"]["process/QD02-quick"]["value"])
