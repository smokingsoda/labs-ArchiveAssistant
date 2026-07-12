import os
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


@dataclass
class AiConfig:
    engine_type: str
    base_url: str
    model_name: str
    api_key: str


_TEMPLATE = """engine_type = "openai_compatible"   # openai_compatible / anthropic / gemini
base_url = "https://api.openai.com/v1"
model_name = "gpt-4o-mini"
api_key = ""
"""


def _ai_config_path() -> Path:
    env = os.environ.get("MEMORIAL_AI_CONFIG_PATH")
    if env:
        return Path(env)
    return Path.home() / ".memorial" / "ai_config.toml"


def ai_config_file_exists() -> bool:
    return _ai_config_path().exists()


def ensure_ai_config_template() -> None:
    path = _ai_config_path()
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_TEMPLATE, encoding="utf-8")


def load_ai_config() -> Optional[AiConfig]:
    path = _ai_config_path()
    if not path.exists():
        return None
    with path.open("rb") as f:
        data = tomllib.load(f)
    api_key = str(data.get("api_key", "")).strip()
    if not api_key:
        return None
    return AiConfig(
        engine_type=data.get("engine_type", "openai_compatible"),
        base_url=data.get("base_url", ""),
        model_name=data.get("model_name", ""),
        api_key=api_key,
    )
