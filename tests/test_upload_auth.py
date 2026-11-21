import json
import sys
from pathlib import Path
from unittest.mock import patch
from urllib.request import Request
from urllib.error import HTTPError
from io import BytesIO

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import local_api


def test_missing_private_object_is_first_login_not_storage_failure(tmp_path):
    missing = HTTPError("https://example.supabase.co/storage/v1/object/authenticated/x", 400,
                        "Bad Request", {}, BytesIO(b'{"code":"NoSuchKey","message":"Object not found"}'))
    with (patch.object(local_api, "HOSTED", True), patch.object(local_api, "RUN_DIR", tmp_path),
          patch.dict(local_api.os.environ, {"VITE_SUPABASE_URL": "https://example.supabase.co",
                                             "VITE_SUPABASE_PUBLISHABLE_KEY": "public"}),
          patch.object(local_api, "urlopen", side_effect=missing)):
        assert local_api.load_preferences("new-user", "Bearer token") == {
            "configured": False, "disposalCostRate": .05}


def test_other_storage_errors_are_not_hidden(tmp_path):
    denied = HTTPError("https://example.supabase.co/storage/v1/object/authenticated/x", 400,
                       "Bad Request", {}, BytesIO(b'{"code":"AccessDenied","message":"Permission denied"}'))
    with (patch.object(local_api, "HOSTED", True), patch.object(local_api, "RUN_DIR", tmp_path),
          patch.dict(local_api.os.environ, {"VITE_SUPABASE_URL": "https://example.supabase.co",
                                             "VITE_SUPABASE_PUBLISHABLE_KEY": "public"}),
          patch.object(local_api, "urlopen", side_effect=denied)):
        with pytest.raises(ValueError, match="파일 저장소 오류"):
            local_api.load_preferences("new-user", "Bearer token")


def test_private_storage_uses_authenticated_download_path():
    class Response:
        def __enter__(self): return self
        def __exit__(self, *_): return False
        def read(self): return b"saved"

    with (patch.dict(local_api.os.environ, {"VITE_SUPABASE_URL": "https://example.supabase.co",
                                             "VITE_SUPABASE_PUBLISHABLE_KEY": "public"}),
          patch.object(local_api, "urlopen", return_value=Response()) as open_url):
        assert local_api.storage_request("user-a", "Bearer token", "latest.json") == b"saved"
        request = open_url.call_args.args[0]
        assert request.full_url.endswith("/storage/v1/object/authenticated/freshmate-data/user-a/latest.json")
        assert request.get_method() == "GET"
        local_api.storage_request("user-a", "Bearer token", "latest.json", b"saved")
        request = open_url.call_args.args[0]
        assert request.full_url.endswith("/storage/v1/object/freshmate-data/user-a/latest.json")
        assert request.get_method() == "POST"


def test_upload_ownership_is_scoped_to_verified_user(tmp_path):
    upload_id = "11111111-1111-1111-1111-111111111111"
    (tmp_path / f"{upload_id}.owner").write_text("user-a", encoding="utf-8")
    with patch.object(local_api, "UPLOAD_DIR", tmp_path):
        local_api.require_upload_owner(upload_id, "user-a")
        with pytest.raises(PermissionError):
            local_api.require_upload_owner(upload_id, "user-b")


def test_saved_upload_state_is_scoped_to_user(tmp_path):
    with patch.object(local_api, "RUN_DIR", tmp_path), patch.dict(local_api.UPLOAD_STATES, {}, clear=True):
        a = local_api.upload_state("user-a")
        a.update(stage="complete", uploadId="a", result={"forecasts": [1]})
        local_api.save_upload_state("user-a", a)
        assert local_api.upload_state("user-b")["result"] is None


def test_hosted_state_restores_from_private_storage(tmp_path):
    class Response:
        def __enter__(self): return self
        def __exit__(self, *_): return False
        def read(self): return json.dumps({"stage": "complete", "uploadId": "a", "result": {"forecasts": [1]}}).encode()

    with (patch.object(local_api, "RUN_DIR", tmp_path),
          patch.object(local_api, "HOSTED", True),
          patch.object(local_api, "storage_request", return_value=Response().read()) as request,
          patch.dict(local_api.UPLOAD_STATES, {}, clear=True)):
        state = local_api.upload_state("user-a", "Bearer token")
        assert state["result"] == {"forecasts": [1]}
        request.assert_called_once_with("user-a", "Bearer token", "latest.json")
        local_api.UPLOAD_STATES.clear()
        assert local_api.upload_state("user-a")["result"] == {"forecasts": [1]}
        assert local_api.upload_state("user-b")["result"] is None


def test_disposal_preferences_are_scoped_and_validated(tmp_path):
    with patch.object(local_api, "RUN_DIR", tmp_path), patch.object(local_api, "HOSTED", False):
        assert local_api.load_preferences("user-a")["disposalCostRate"] == .05
        assert local_api.save_preferences("user-a", None, .02)["configured"] is True
        assert local_api.load_preferences("user-a")["disposalCostRate"] == .02
        assert local_api.load_preferences("user-b")["configured"] is False
        with pytest.raises(ValueError, match="0%, 2%, 5%, 10%"):
            local_api.save_preferences("user-a", None, .27)
