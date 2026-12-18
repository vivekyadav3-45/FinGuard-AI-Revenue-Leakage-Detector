"""Runs with the standard unittest runner; uses temp DB, no live credentials."""
import csv,os,tempfile,unittest
from decimal import Decimal
from pathlib import Path
from fastapi.testclient import TestClient
import database
from main import app
from reconciliation import clean_data,reconcile
from insights import analyze
def sample_data():
    root=Path(__file__).parent/"samples"
    data={}
    for k in ("orders","shipments","remittances"):
        with (root/(k+".csv")).open(encoding="utf-8-sig",newline="") as f:
            data[k]=list(csv.DictReader(f))
        for r in data[k]:
            if "amount" in r:r["amount_cents"]=int(Decimal(r["amount"])*100)
    return data
class Tests(unittest.TestCase):
    def test_reconcile(self):
        d=clean_data(sample_data())
        a=reconcile(d,"2026-12-18",7)
        self.assertEqual((a["expected"],a["received"],a["risk"],a["eligible"],a["duplicates"]),(17174700,15322400,1700100,66,3))
        i=analyze(a,"2026-12-18")
        self.assertGreater(len(i["anomalies"]),0)
        self.assertIsNotNone(i["forecast"])
    def test_api_persistence_and_isolation(self):
        with tempfile.TemporaryDirectory() as tmp:
            old_path,old_url=database.DB_PATH,database.DB_URL
            old_model=os.environ.pop("OLLAMA_MODEL",None)
            database.DB_PATH=Path(tmp)/"test.db";database.DB_URL=""
            try:
                with TestClient(app) as c:
                    self.assertEqual(c.get("/api/health").json()["status"],"ok")
                    self.assertEqual(c.get("/").status_code,200)
                    self.assertEqual(c.get("/app.js").status_code,200)
                    a=c.post("/api/workspaces",json={"name":"Company A"}).json()["id"]
                    b=c.post("/api/workspaces",json={"name":"Company B"}).json()["id"]
                    self.assertIsNone(c.get(f"/api/workspaces/{b}/audit").json())
                    payload={"data":sample_data(),"as_of":"2026-12-18","grace":7}
                    r=c.post(f"/api/workspaces/{a}/audit",json=payload)
                    self.assertEqual(r.status_code,200,r.text)
                    self.assertEqual(r.json()["summary"]["risk"],1700100)
                    self.assertEqual(c.get(f"/api/workspaces/{a}/audit").json()["summary"]["expected"],17174700)
                    self.assertIsNone(c.get(f"/api/workspaces/{b}/audit").json())
                    ask=c.post(f"/api/workspaces/{a}/ask",json={"question":"top discrepancies"})
                    self.assertIn("17,001.00",ask.json()["answer"])
                    payload["grace"]=-1
                    self.assertEqual(c.post(f"/api/workspaces/{a}/audit",json=payload).status_code,422)
                    self.assertEqual(c.get(f"/api/workspaces/{a}/audit").json()["grace"],7)
                    self.assertEqual(c.get("/api/workspaces/not-real/audit").status_code,404)
            finally:
                database.DB_PATH,database.DB_URL=old_path,old_url
                if old_model is not None:os.environ["OLLAMA_MODEL"]=old_model
if __name__=="__main__":unittest.main()
