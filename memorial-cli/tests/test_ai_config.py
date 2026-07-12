import pytest
from pathlib import Path
from memorial.ai_config import (
    ai_config_file_exists,
    ensure_ai_config_template,
    load_ai_config,
    AiConfig,
)
import memorial.ai_config as ai_config_module


@pytest.fixture(autouse=True)
def temp_ai_config_path(tmp_path, monkeypatch):
    config_file = str(tmp_path / "ai_config.toml")
    monkeypatch.setattr(ai_config_module, "_ai_config_path", lambda: Path(config_file))
    yield


def test_ai_config_file_does_not_exist_initially():
    assert ai_config_file_exists() is False


def test_ensure_ai_config_template_creates_file():
    ensure_ai_config_template()
    assert ai_config_file_exists() is True


def test_load_ai_config_returns_none_when_missing():
    assert load_ai_config() is None


def test_load_ai_config_returns_none_when_api_key_blank():
    ensure_ai_config_template()
    assert load_ai_config() is None


def test_load_ai_config_parses_filled_config():
    ai_config_module._ai_config_path().parent.mkdir(parents=True, exist_ok=True)
    ai_config_module._ai_config_path().write_text(
        'engine_type = "openai_compatible"\n'
        'base_url = "https://api.openai.com/v1"\n'
        'model_name = "gpt-4o-mini"\n'
        'api_key = "sk-test123"\n'
    )
    config = load_ai_config()
    assert config == AiConfig(
        engine_type="openai_compatible",
        base_url="https://api.openai.com/v1",
        model_name="gpt-4o-mini",
        api_key="sk-test123",
    )
