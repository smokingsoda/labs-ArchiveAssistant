import json
from memorial.ai_client import classify_entry, AiRequest, AiResponse, AiClassification
from memorial.ai_config import AiConfig


class FakeTransport:
    def __init__(self, response: AiResponse):
        self._response = response
        self.last_request: AiRequest | None = None

    def send(self, request: AiRequest) -> AiResponse:
        self.last_request = request
        return self._response


def _config(engine_type="openai_compatible") -> AiConfig:
    return AiConfig(
        engine_type=engine_type,
        base_url="https://api.example.com/v1",
        model_name="gpt-4o-mini",
        api_key="sk-test",
    )


VALID_PAYLOAD = {
    "topic_id": "rites",
    "title": "测试标题",
    "summary": "测试摘要",
    "classification_reason": "技术内容",
    "worth_reading": True,
    "worth_reading_reason": "有价值",
}


def _openai_response(payload: dict) -> AiResponse:
    body = json.dumps({"choices": [{"message": {"content": json.dumps(payload)}}]})
    return AiResponse(status_code=200, body=body)


def test_classify_entry_success():
    transport = FakeTransport(_openai_response(VALID_PAYLOAD))
    result = classify_entry(_config(), "原标题", "原摘要", "https://a.com", transport=transport)
    assert result == AiClassification(
        topic_id="rites",
        title="测试标题",
        summary="测试摘要",
        classification_reason="技术内容",
        worth_reading=True,
        worth_reading_reason="有价值",
    )


def test_classify_entry_sends_bearer_auth_for_openai_compatible():
    transport = FakeTransport(_openai_response(VALID_PAYLOAD))
    classify_entry(_config(), "t", "s", "https://a.com", transport=transport)
    assert transport.last_request.headers["Authorization"] == "Bearer sk-test"
    assert transport.last_request.endpoint == "https://api.example.com/v1/chat/completions"


def test_classify_entry_returns_none_on_http_error():
    transport = FakeTransport(AiResponse(status_code=500, body="server error"))
    result = classify_entry(_config(), "t", "s", "https://a.com", transport=transport)
    assert result is None


def test_classify_entry_returns_none_on_invalid_json():
    transport = FakeTransport(_openai_response({"not": "matching schema"}))
    result = classify_entry(_config(), "t", "s", "https://a.com", transport=transport)
    assert result is None


def test_classify_entry_returns_none_on_hallucinated_topic_id():
    payload = dict(VALID_PAYLOAD, topic_id="not-a-real-ministry")
    transport = FakeTransport(_openai_response(payload))
    result = classify_entry(_config(), "t", "s", "https://a.com", transport=transport)
    assert result is None


def test_classify_entry_strips_markdown_code_fence():
    body = json.dumps({
        "choices": [{"message": {"content": "```json\n" + json.dumps(VALID_PAYLOAD) + "\n```"}}]
    })
    transport = FakeTransport(AiResponse(status_code=200, body=body))
    result = classify_entry(_config(), "t", "s", "https://a.com", transport=transport)
    assert result is not None
    assert result.topic_id == "rites"


def test_classify_entry_anthropic_endpoint_and_headers():
    body = json.dumps({"content": [{"text": json.dumps(VALID_PAYLOAD)}]})
    transport = FakeTransport(AiResponse(status_code=200, body=body))
    classify_entry(_config(engine_type="anthropic"), "t", "s", "https://a.com", transport=transport)
    assert transport.last_request.endpoint == "https://api.example.com/v1/messages"
    assert transport.last_request.headers["x-api-key"] == "sk-test"
    assert transport.last_request.headers["anthropic-version"] == "2023-06-01"


def test_classify_entry_returns_none_on_empty_choices_array():
    body = json.dumps({"choices": []})
    transport = FakeTransport(AiResponse(status_code=200, body=body))
    result = classify_entry(_config(), "t", "s", "https://a.com", transport=transport)
    assert result is None


def test_classify_entry_returns_none_on_null_content():
    body = json.dumps({"choices": [{"message": {"content": None}}]})
    transport = FakeTransport(AiResponse(status_code=200, body=body))
    result = classify_entry(_config(), "t", "s", "https://a.com", transport=transport)
    assert result is None


def test_classify_entry_returns_none_on_empty_gemini_candidates():
    body = json.dumps({"candidates": []})
    transport = FakeTransport(AiResponse(status_code=200, body=body))
    result = classify_entry(_config(engine_type="gemini"), "t", "s", "https://a.com", transport=transport)
    assert result is None


def test_classify_entry_returns_none_on_non_bool_worth_reading():
    payload = dict(VALID_PAYLOAD, worth_reading="false")
    transport = FakeTransport(_openai_response(payload))
    result = classify_entry(_config(), "t", "s", "https://a.com", transport=transport)
    assert result is None


def test_classify_entry_gemini_endpoint_and_query_param():
    body = json.dumps({
        "candidates": [{"content": {"parts": [{"text": json.dumps(VALID_PAYLOAD)}]}}]
    })
    transport = FakeTransport(AiResponse(status_code=200, body=body))
    result = classify_entry(_config(engine_type="gemini"), "t", "s", "https://a.com", transport=transport)
    assert result is not None
    assert transport.last_request.endpoint == (
        "https://api.example.com/v1/models/gpt-4o-mini:generateContent?key=sk-test"
    )
    assert transport.last_request.headers == {}
