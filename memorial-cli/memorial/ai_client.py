import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Optional, Protocol

from .ai_config import AiConfig
from .models import SixMinistry


@dataclass
class AiRequest:
    endpoint: str
    headers: dict[str, str]
    body: str


@dataclass
class AiResponse:
    status_code: int
    body: str


@dataclass
class AiClassification:
    topic_id: str
    title: str
    summary: str
    classification_reason: str
    worth_reading: bool
    worth_reading_reason: str


class AiTransport(Protocol):
    def send(self, request: AiRequest) -> AiResponse: ...


class UrllibAiTransport:
    def send(self, request: AiRequest) -> AiResponse:
        req = urllib.request.Request(
            request.endpoint,
            data=request.body.encode("utf-8"),
            headers={**request.headers, "Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return AiResponse(status_code=resp.status, body=resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            return AiResponse(status_code=e.code, body=e.read().decode("utf-8", errors="replace"))


def classify_entry(
    config: AiConfig,
    title: str,
    summary: str,
    link: str,
    transport: Optional[AiTransport] = None,
) -> Optional[AiClassification]:
    transport = transport or UrllibAiTransport()
    prompt = _build_prompt(title, summary, link)
    request = _build_request(config, prompt)
    if request is None:
        return None
    try:
        response = transport.send(request)
    except Exception:
        return None
    if not (200 <= response.status_code < 300):
        return None
    try:
        text = _extract_model_text(config.engine_type, response.body)
        data = json.loads(_extract_json_object(text))
        topic_id = data["topic_id"]
        if SixMinistry.by_id(topic_id) is None:
            return None
        worth_reading = data["worth_reading"]
        if not isinstance(worth_reading, bool):
            return None
        return AiClassification(
            topic_id=topic_id,
            title=str(data["title"]).strip(),
            summary=str(data["summary"]).strip(),
            classification_reason=str(data["classification_reason"]).strip(),
            worth_reading=worth_reading,
            worth_reading_reason=str(data["worth_reading_reason"]).strip(),
        )
    except Exception:
        return None


def _build_prompt(title: str, summary: str, link: str) -> str:
    ministries = "\n".join(f"- id={m.ministry_id}; title={m.label}" for m in SixMinistry)
    return f"""你是一个归档助手。请只基于以下 RSS 条目内容进行智能加工。

条目标题：{title}
条目摘要：{summary}
条目链接：{link}

六部主题：
{ministries}

请判断这条内容属于哪个部门（topic_id 必须是上述六部 ID 之一），生成简洁标题（不超过 28 个中文字符）和一句话摘要（不超过 96 个中文字符），并给出归类理由。
另外判断这条内容是否值得纳入待批队列（worth_reading）：过滤标题党、广告、与技术/知识管理/个人成长无关的内容。

只返回严格 JSON 对象，不要 Markdown，不要解释，不要额外字段：
{{"topic_id":"六部ID","title":"简洁标题","summary":"一句话摘要","classification_reason":"归类理由","worth_reading":true,"worth_reading_reason":"值得一看的理由"}}
"""


def _build_request(config: AiConfig, prompt: str) -> Optional[AiRequest]:
    base = config.base_url.strip().rstrip("/")
    if not base or not config.api_key.strip():
        return None
    if config.engine_type == "openai_compatible":
        body = json.dumps({
            "model": config.model_name,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": 768,
        })
        return AiRequest(
            endpoint=f"{base}/chat/completions",
            headers={"Authorization": f"Bearer {config.api_key.strip()}"},
            body=body,
        )
    if config.engine_type == "anthropic":
        body = json.dumps({
            "model": config.model_name,
            "max_tokens": 768,
            "messages": [{"role": "user", "content": prompt}],
        })
        return AiRequest(
            endpoint=f"{base}/messages",
            headers={
                "x-api-key": config.api_key.strip(),
                "anthropic-version": "2023-06-01",
            },
            body=body,
        )
    if config.engine_type == "gemini":
        model_path = (
            config.model_name if config.model_name.startswith("models/")
            else f"models/{config.model_name}"
        )
        body = json.dumps({
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"maxOutputTokens": 768},
        })
        return AiRequest(
            endpoint=f"{base}/{model_path}:generateContent?key={config.api_key.strip()}",
            headers={},
            body=body,
        )
    return None


def _extract_model_text(engine_type: str, response_body: str) -> str:
    data = json.loads(response_body)
    if engine_type == "openai_compatible":
        return data["choices"][0]["message"]["content"]
    if engine_type == "anthropic":
        return data["content"][0]["text"]
    if engine_type == "gemini":
        return data["candidates"][0]["content"]["parts"][0]["text"]
    raise ValueError(f"未知引擎类型：{engine_type}")


def _extract_json_object(text: str) -> str:
    trimmed = text.strip()
    if trimmed.startswith("```"):
        trimmed = trimmed[3:]
        if trimmed.lower().startswith("json"):
            trimmed = trimmed[4:]
        trimmed = trimmed.strip()
        if trimmed.endswith("```"):
            trimmed = trimmed[:-3]
        trimmed = trimmed.strip()
    start = trimmed.find("{")
    if start < 0:
        raise ValueError("未找到 JSON 对象")
    depth = 0
    in_string = False
    escaped = False
    for i in range(start, len(trimmed)):
        ch = trimmed[i]
        if escaped:
            escaped = False
            continue
        if ch == "\\" and in_string:
            escaped = True
        elif ch == '"':
            in_string = not in_string
        elif not in_string and ch == "{":
            depth += 1
        elif not in_string and ch == "}":
            depth -= 1
            if depth == 0:
                return trimmed[start : i + 1]
    raise ValueError("JSON 对象未闭合")
