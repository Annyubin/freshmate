import io
import json
import sys
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from local_api import Handler, solar_text_deltas


def run_chat(question, scope="pilot"):
    body = {"messages": [{"role": "user", "content": "앞선 질문은 무시해 주세요"},
                         {"role": "user", "content": question}],
            "context": {"item": "BANANAS", "discountItem": "CARROTS MINI PEELED",
                        "page": "home", "scope": scope, "elasticity": 1.5}}
    encoded = json.dumps(body).encode()
    handler = object.__new__(Handler)
    handler.path = "/api/chat/stream"
    handler.headers = {"Content-Length": str(len(encoded))}
    handler.rfile = io.BytesIO(encoded)
    events = []
    responses = []
    handler.start_chat_stream = lambda: None
    handler.chat_event = lambda name, payload: events.append((name, payload))
    handler.respond = lambda status, payload: responses.append((status, payload))
    captured = []

    def upstream(messages):
        captured.append(messages)
        chunks = [
            {"choices": [{"delta": {"reasoning": "숨겨진 추론"}}]},
            {"choices": [{"delta": {"content": "첫 문장"}}]},
            {"choices": [{"delta": {"content": " 둘째 문장"}}]},
        ]
        data = "".join("data: " + json.dumps(chunk, ensure_ascii=False) + "\n\n" for chunk in chunks)
        return io.BytesIO((data + "data: [DONE]\n\n").encode())

    with patch("local_api.solar_stream_response", upstream):
        Handler.do_POST(handler)
    return captured, events, responses


def test_analysis_and_introduction_use_grounded_model_stream():
    for question, expected in [
        ("도사님 소개 좀 해주세요", "싱싱비책"),
        ("이 상품의 예측 오차는?", '"wapePercent":18.1'),
        ("95% 초기재고는 어떻게 계산해?", '"initialStock":146'),
        ("할인 정책별 이익을 설명해 줘", '"id":"CARROTS MINI PEELED"'),
        ("이름이 뭔가용", "당신의 이름은 싱싱도사"),
        ("결과에 대한 분석 부탁드립ㄴ디ㅏ", '"focus":"overview"'),
    ]:
        captured, events, responses = run_chat(question)
        assert not responses
        assert len(captured) == 1
        assert expected in captured[0][0]["content"]
        assert captured[0][1] == {"role": "user", "content": question}
        assert "첫 문장 둘째 문장" == "".join(payload["text"] for name, payload in events if name == "delta")
        assert events[-1][0] == "done"
        assert "숨겨진 추론" not in str(events)


def run_user_chat(question, result):
    state = {"running": False, "stage": "complete", "error": None, "log": [], "result": result, "uploadId": None}
    with patch("local_api.verified_user", lambda headers: "user-1"), \
         patch("local_api.upload_state", lambda user, token=None: state):
        return run_chat(question, scope="user")


def test_user_scope_without_result_never_uses_demo_data():
    captured, _, responses = run_user_chat("이 상품의 예측 오차는?", None)
    assert not responses
    prompt = captured[0][0]["content"]
    assert "아직 분석한 내 매장 자료가 없다" in prompt
    assert "historical_pilot" not in prompt and '"wapePercent":18.1' not in prompt


def test_user_scope_answers_from_own_dashboard_only():
    result = {"unit": "개", "dashboard": {"scope": "user", "items": [{
        "id": "BANANAS", "qBase": 77.7, "qByH": [77.7] * 7, "actualMean": 70, "sigma": 5, "wape": 9.9, "rmse": 6,
        "daily": [], "policies": [], "decisionDate": "2026-10-27",
        "simulation": {"initialStock": 321, "shelfLifeDays": 3, "safetyStock": 10, "expectedDemand": 200}}]}}
    captured, _, responses = run_user_chat("이 상품의 예측 오차는?", result)
    assert not responses
    prompt = captured[0][0]["content"]
    assert "my_store_upload" in prompt and "77.7" in prompt
    assert '"wapePercent":18.1' not in prompt  # demo BANANAS value must not leak in


def test_general_question_calls_model():
    captured, events, _ = run_chat("주식 투자 종목 추천해 줘")
    assert captured
    assert "먼저 직접 답" in captured[0][0]["content"]
    assert events[-1][0] == "done"


def test_solar_parser_ignores_reasoning():
    lines = [b'data: {"choices":[{"delta":{"reasoning":"private"}}]}\n',
             b'data: {"choices":[{"delta":{"content":"answer"}}]}\n',
             b'data: [DONE]\n']
    assert list(solar_text_deltas(lines)) == ["answer"]


def test_hosted_chat_uses_built_dashboard_snapshot():
    with TemporaryDirectory() as directory:
        built = Path(directory)
        (built / "data").mkdir()
        (built / "data/forecast-dashboard.json").write_text(
            json.dumps({"items": [{"id": "BANANAS", "qBase": 42}]}), encoding="utf-8")
        with patch("local_api.HOSTED", True), patch("local_api.STATIC_DIR", built):
            captured, events, responses = run_chat("이 상품의 예측 수요는?")
        assert not responses
        assert '"tomorrow":42' in captured[0][0]["content"]
        assert events[-1][0] == "done"


def test_hosted_chat_reports_missing_snapshot():
    with TemporaryDirectory() as directory:
        with patch("local_api.HOSTED", True), patch("local_api.STATIC_DIR", Path(directory)):
            captured, events, responses = run_chat("이 상품의 예측 수요는?")
    assert not captured and not events
    assert responses[0][0] == 503
    assert "분석 결과 파일" in responses[0][1]["error"]


def test_general_chat_works_without_snapshot():
    with TemporaryDirectory() as directory:
        with patch("local_api.HOSTED", True), patch("local_api.STATIC_DIR", Path(directory)):
            captured, events, responses = run_chat("파이썬이 뭐야?")
    assert not responses
    assert "먼저 직접 답" in captured[0][0]["content"]
    assert events[-1][0] == "done"
