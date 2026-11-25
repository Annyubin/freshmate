import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from chat_guard import classify_question, fixed_reply, pilot_context, system_prompt


def test_chat_scope_and_neutral_decision():
    assert classify_question("이 상품의 예측 오차는?") == "analysis"
    assert classify_question("주식 투자 종목 추천해줘") == "general"
    assert classify_question("발주를 넣어야 할까요?") == "decision"
    reply = fixed_reply("decision", {"id": "BANANAS", "qBase": 45.4,
                                      "simulation": {"initialStock": 227}})
    assert "45.4개" in reply and "227개" in reply
    assert "직접 판단하시오" in reply
    assert "발주하시오" not in reply


def test_context_excludes_unneeded_history_and_prompt_is_grounded():
    facts = pilot_context({"id": "BANANAS", "qBase": 45.4, "daily": [1, 2]})
    assert "daily" not in facts
    prompt = system_prompt(facts)
    assert "싱싱도사" in prompt and "먼저 직접 답" in prompt
    assert "하오체" in prompt
    assert "지어내지 마시오" in prompt


def test_introduction_and_common_questions_are_analysis_scope():
    assert classify_question("도사님 소개 좀 해주세요") == "intro"
    assert classify_question("이름이 뭔가용") == "intro"
    assert classify_question("결과에 대한 분석 부탁드립ㄴ디ㅏ") == "analysis"
    assert classify_question("95% 초기재고는 어떻게 계산해?") == "analysis"
    assert classify_question("할인 정책별 이익을 설명해 줘") == "analysis"
    assert classify_question("오늘 날씨 어때?") == "general"
    assert classify_question("파이썬이 뭐야?") == "general"
    assert "먼저 직접 답" in system_prompt({"available": False})


def test_forecast_context_keeps_only_readable_relevant_values():
    facts = pilot_context({"id": "BANANAS", "qBase": 45.377,
                           "qByH": [45.377, 42.095, 48.161],
                           "quantiles": {"q95": [57.875, 56.451]},
                           "wape": 18.087620017457084, "rmse": 12.394787270980375,
                           "simulation": {"initialStock": 227}}, "수요예측 분석 부탁들여용")
    assert facts["forecast"]["tomorrow"] == 45.4
    assert facts["pastEvaluation"]["wapePercent"] == 18.1
    assert "dailyForecast" not in facts["forecast"]
    assert "inventoryPlan" not in facts
    assert "과거 평가" in facts["pastEvaluation"]["meaning"]
