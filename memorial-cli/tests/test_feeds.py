import pytest
from pathlib import Path
from memorial.feeds import feeds_file_exists, ensure_feeds_template, load_feeds, Feed
import memorial.feeds as feeds_module


@pytest.fixture(autouse=True)
def temp_feeds_path(tmp_path, monkeypatch):
    feeds_file = str(tmp_path / "feeds.toml")
    monkeypatch.setattr(feeds_module, "_feeds_path", lambda: Path(feeds_file))
    yield


def test_feeds_file_does_not_exist_initially():
    assert feeds_file_exists() is False


def test_ensure_feeds_template_creates_file():
    ensure_feeds_template()
    assert feeds_file_exists() is True


def test_ensure_feeds_template_is_idempotent():
    ensure_feeds_template()
    content_first = feeds_module._feeds_path().read_text()
    ensure_feeds_template()
    content_second = feeds_module._feeds_path().read_text()
    assert content_first == content_second


def test_load_feeds_on_template_returns_empty():
    ensure_feeds_template()
    assert load_feeds() == []


def test_load_feeds_parses_configured_feeds():
    feeds_module._feeds_path().write_text(
        '[[feeds]]\nname = "阮一峰周刊"\nurl = "https://example.com/weekly.xml"\n'
    )
    result = load_feeds()
    assert result == [Feed(name="阮一峰周刊", url="https://example.com/weekly.xml")]


def test_load_feeds_parses_multiple_feeds():
    feeds_module._feeds_path().write_text(
        '[[feeds]]\nname = "A"\nurl = "https://a.com/rss"\n\n'
        '[[feeds]]\nname = "B"\nurl = "https://b.com/rss"\n'
    )
    result = load_feeds()
    assert [f.name for f in result] == ["A", "B"]
