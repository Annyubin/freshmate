"""Exercise the local review endpoints without calling the external LLM."""

import json
import os
import sys
import tempfile
import threading
import unittest
from uuid import uuid4
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import local_api


class ShelfLifeAPITests(unittest.TestCase):
    def test_upload_with_only_product_names_can_be_reviewed(self):
        with tempfile.TemporaryDirectory() as directory:
            upload_id = str(uuid4())
            (Path(directory) / f"{upload_id}.csv").write_text(
                "date,product,quantity\n2026-01-01,바나나 한 송이,3\n2026-01-02,바나나 한 송이,4\n"
                "2026-01-01,감자,2\n", encoding="utf-8")
            with patch.object(local_api, "UPLOAD_DIR", Path(directory)):
                names = local_api.uploaded_item_names(upload_id, "product")
            self.assertEqual(names, ["바나나 한 송이", "감자"])

    def test_llm_response_only_selects_real_catalog_rows(self):
        reference = local_api.catalog()
        with patch.object(local_api, "call_solar", return_value='{"candidate":"TROPICAL FRUIT - OTHER","reason":"바나나 묶음 후보"}'):
            proposed = local_api.suggest_shelf_life("BANANAS", reference)
        self.assertEqual(proposed["candidate"]["rawDays"], 3.0)
        with patch.object(local_api, "call_solar", return_value='{"candidate":"ORGANIC TROPICAL FRUIT","reason":"같은 중분류"}'):
            proposed = local_api.suggest_shelf_life("BANANAS", reference)
        self.assertIn("TROPICAL FRUIT - OTHER", {entry["name"] for entry in proposed["alternatives"]})
        with patch.object(local_api, "call_solar", return_value='{"candidate":"invented banana","reason":"3일"}'):
            proposed = local_api.suggest_shelf_life("BANANAS", reference)
        self.assertIsNone(proposed["candidate"])

    def test_review_approve_and_revoke(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(local_api, "verified_user", return_value="test-user"), \
                    patch.object(local_api, "approvals_path", return_value=Path(directory) / "approvals.json"):
                server = ThreadingHTTPServer(("127.0.0.1", 0), local_api.Handler)
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                base = f"http://127.0.0.1:{server.server_port}"

                def get():
                    try:
                        with urlopen(base + "/api/shelf-life/review") as response:
                            return json.load(response)
                    except HTTPError as exc:
                        raise AssertionError(exc.read().decode("utf-8")) from exc

                def post(action, body):
                    request = Request(base + "/api/shelf-life/" + action,
                                      data=json.dumps(body).encode("utf-8"),
                                      headers={"Content-Type": "application/json"}, method="POST")
                    with urlopen(request) as response:
                        return json.load(response)

                try:
                    before = get()
                    self.assertEqual(next(row for row in before["items"] if row["item"] == "AEROSOL TOPPINGS")["status"], "missing")
                    candidate = next(row for row in before["catalog"] if row["name"] == "TROPICAL FRUIT - OTHER")
                    self.assertEqual(candidate["rawDays"], 3.0)
                    post("approve", {"scope": "demo", "item": "AEROSOL TOPPINGS", "target": candidate["name"]})
                    after = get()
                    self.assertEqual(next(row for row in after["items"] if row["item"] == "AEROSOL TOPPINGS")["status"], "approved")
                    post("revoke", {"scope": "demo", "item": "AEROSOL TOPPINGS"})
                    self.assertEqual(next(row for row in get()["items"] if row["item"] == "AEROSOL TOPPINGS")["status"], "missing")
                    post("owner-days", {"scope": "upload", "item": "AEROSOL TOPPINGS", "days": 4})
                    saved = json.loads((Path(directory) / "approvals.json").read_text(encoding="utf-8"))
                    self.assertEqual(saved["upload"]["aerosol toppings"]["ownerDays"], 4)
                finally:
                    server.shutdown()
                    server.server_close()
                    thread.join(timeout=3)


if __name__ == "__main__":
    unittest.main()
