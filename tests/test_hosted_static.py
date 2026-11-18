import io
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import local_api


def test_hosted_server_serves_built_frontend_without_exposing_other_files(tmp_path):
    (tmp_path / "index.html").write_text("<h1>FreshMate</h1>", encoding="utf-8")
    handler = object.__new__(local_api.Handler)
    handler.path = "/"
    handler.wfile = io.BytesIO()
    statuses, headers = [], []
    handler.send_response = statuses.append
    handler.send_header = lambda key, value: headers.append((key, value))
    handler.end_headers = lambda: None
    with patch.object(local_api, "STATIC_DIR", tmp_path):
        handler.serve_static()
    assert statuses == [200]
    assert handler.wfile.getvalue() == b"<h1>FreshMate</h1>"
    assert ("Content-Type", "text/html") in headers
