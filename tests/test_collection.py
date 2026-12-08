from contextlib import closing
import hashlib
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from laserbench.collection import add,list_records,compare_records,export_record
from laserbench.cli import main
from test_comparison import single,result,parallel


class CollectionTests(unittest.TestCase):
    def test_roundtrip_deduplication_and_comparison(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            db=root/"local.sqlite3"
            a,b=root/"a.json",root/"b.json"
            a.write_text(json.dumps(result([single(time=2.)]),indent=2),encoding="utf-8")
            b.write_text(json.dumps(result([single(time=4.)])),encoding="utf-8")
            raw=a.read_bytes()
            ra=add(a,"Mac",db)
            rb=add(b,"Windows",db)
            self.assertTrue(ra["added"])
            self.assertEqual(ra["sha256"],hashlib.sha256(raw).hexdigest())
            self.assertFalse(add(a,"Mac",db)["added"])
            with self.assertRaises(ValueError):
                add(a,"Other",db)
            self.assertEqual(len(list_records(db)),2)
            self.assertEqual(len(list_records(db,"Mac")),1)
            a.unlink()
            out=root/"original.json"
            export_record(ra["sha256"],out,db)
            self.assertEqual(out.read_bytes(),raw)
            with self.assertRaises(FileExistsError):
                export_record(ra["sha256"],out,db)
            comp=compare_records(ra["sha256"],rb["sha256"],db)
            self.assertEqual(comp["rows"][0]["relative_index"],500.)
            self.assertFalse(comp["scored"])
            self.assertEqual(comp["collection_aliases"],{"reference":"Mac","candidate":"Windows"})

    def test_bad_inputs_and_corrupted_storage(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            db=root/"archive.sqlite3"
            p=root/"x.json"
            p.write_text('{"schema_version":1,"schema_version":1}',encoding="utf-8")
            with self.assertRaises(ValueError):
                add(p,"Machine",db)
            self.assertFalse(db.exists())
            p.write_text(json.dumps(result([single()])),encoding="utf-8")
            with self.assertRaises(ValueError):
                add(p,"../private",db)
            r=add(p,"Machine",db)
            with closing(sqlite3.connect(db)) as conn, conn:
                conn.execute("UPDATE records SET raw=?",(b"x"*p.stat().st_size,))
            with self.assertRaises(ValueError):
                export_record(r["sha256"],root/"out.json",db)
            other=root/"unrelated.sqlite3"
            with closing(sqlite3.connect(other)) as conn, conn:
                conn.execute("CREATE TABLE unrelated (x INT)")
            with self.assertRaises(ValueError):
                add(p,"Machine",other)

    def test_ineligible_is_preserved_not_ranked(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            db=root/"db.sqlite3"
            a,b=root/"a.json",root/"b.json"
            row=single()
            row["checks"][0]["passed"]=False
            a.write_text(json.dumps(result([row])),encoding="utf-8")
            b.write_text(json.dumps(result([single()])),encoding="utf-8")
            x,y=add(a,"A",db),add(b,"B",db)
            self.assertIsNone(compare_records(x["sha256"],y["sha256"],db)["rows"][0]["relative_index"])
            p=root/"parallel.json"
            p.write_text(json.dumps(parallel()),encoding="utf-8")
            z=add(p,"A",db)
            with self.assertRaises(ValueError):
                compare_records(x["sha256"],z["sha256"],db)

    def test_cli(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            p=root/"x.json"
            p.write_text(json.dumps(result([single()])),encoding="utf-8")
            db=root/"db.sqlite3"
            cmd=["collection","--db",str(db)]
            self.assertEqual(main(cmd+["add",str(p),"--alias","Local"]),0)
            self.assertEqual(main(cmd+["list"]),0)
            digest=hashlib.sha256(p.read_bytes()).hexdigest()
            out=root/"comparison.json"
            self.assertEqual(main(cmd+["compare",digest,digest,"--output",str(out)]),0)
            self.assertEqual(json.loads(out.read_text(encoding="utf-8"))["rows"][0]["relative_index"],1000.)
