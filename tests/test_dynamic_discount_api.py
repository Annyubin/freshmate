import io
import json
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import local_api


def test_uploaded_forecast_beta_and_manual_inputs_reach_sdp():
    upload_id = "11111111-1111-1111-1111-111111111111"
    forecast = [{"store": "A", "item": "CARROT", "targetDate": f"2026-11-{day:02d}",
                 "h": h, "forecast": 3.0} for h, day in enumerate(range(13, 20), 1)]
    analysis = {"forecasts": forecast, "discount": {
        "betaTable": [{"commodity": "PRODUCE", "sub_commodity": "CARROT",
                       "final_beta": 1.5, "beta_source": "sub_direct"}],
        "betaItems": [{"store": "A", "item": "CARROT", "commodity": "PRODUCE",
                       "sub_commodity": "CARROT"}], "decisions": []}}
    old = dict(local_api.UPLOAD_STATE)
    local_api.UPLOAD_STATE.update(uploadId=upload_id, result=analysis)
    try:
        body = {"uploadId": upload_id, "store": "A", "item": "CARROT",
                "currentInventory": 20, "remainingShelfLifeDays": 3, "price": 1000}
        encoded = json.dumps(body).encode()
        handler = object.__new__(local_api.Handler)
        handler.path = "/api/upload/discount"
        handler.headers = {"Content-Length": str(len(encoded))}
        handler.rfile = io.BytesIO(encoded)
        responses = []
        handler.respond = lambda status, payload: responses.append((status, payload))
        with patch.object(local_api, "auth_enabled", return_value=False):
            local_api.Handler.do_POST(handler)
        assert responses[0][0] == 200
        decision = responses[0][1]["decision"]
        assert decision["final_beta"] == 1.5
        assert decision["q_base"] == 3.0
        assert decision["current_inventory"] == 20
        assert len(decision["value_by_discount"]) == 6
        assert local_api.UPLOAD_STATE["result"]["discount"]["decisions"][0] == decision
    finally:
        local_api.UPLOAD_STATE.clear()
        local_api.UPLOAD_STATE.update(old)
