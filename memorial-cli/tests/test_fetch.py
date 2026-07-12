import pytest
from pathlib import Path
from memorial.fetch import run_fetch
from memorial.rss_fetcher import FeedEntry
from memorial.ai_client import AiClassification
from memorial import feeds as feeds_module, ai_config as ai_config_module, pending_storage
import memorial.storage as storage


@pytest.fixture(autouse=True)
def temp_env(tmp_path, monkeypatch):
    db_file = str(tmp_path / "test.db")
    feeds_file = str(tmp_path / "feeds.toml")
    ai_config_file = str(tmp_path / "ai_config.toml")
    monkeypatch.setattr(storage, "_db_path", lambda: Path(db_file))
    monkeypatch.setattr(feeds_module, "_feeds_path", lambda: Path(feeds_file))
    monkeypatch.setattr(ai_config_module, "_ai_config_path", lambda: Path(ai_config_file))
    pending_storage.init_pending_db()
    yield


def _write_feeds(content: str):
    feeds_module._feeds_path().parent.mkdir(parents=True, exist_ok=True)
    feeds_module._feeds_path().write_text(content)


def _write_ai_config():
    ai_config_module._ai_config_path().parent.mkdir(parents=True, exist_ok=True)
    ai_config_module._ai_config_path().write_text(
        'engine_type = "openai_compatible"\n'
        'base_url = "https://api.example.com/v1"\n'
        'model_name = "gpt-4o-mini"\n'
        'api_key = "sk-test"\n'
    )


def test_run_fetch_generates_template_when_missing():
    message = run_fetch()
    assert "已生成模板" in message
    assert feeds_module.feeds_file_exists()


def test_run_fetch_reports_empty_feed_list():
    feeds_module.ensure_feeds_template()
    message = run_fetch()
    assert "为空" in message


def test_run_fetch_skips_source_on_fetch_failure():
    _write_feeds('[[feeds]]\nname = "A"\nurl = "https://a.com/rss"\n')

    def failing_fetch(url: str) -> list[FeedEntry]:
        raise ConnectionError("network down")

    message = run_fetch(fetch_feed_fn=failing_fetch)
    assert message == "新增 0 条待批奏章"
    assert pending_storage.count_pending() == 0


def test_run_fetch_no_ai_config_marks_failed_and_stores():
    _write_feeds('[[feeds]]\nname = "A"\nurl = "https://a.com/rss"\n')

    def fake_fetch(url: str) -> list[FeedEntry]:
        return [FeedEntry(title="标题", link="https://a.com/p1", summary="摘要", published=None)]

    message = run_fetch(fetch_feed_fn=fake_fetch)
    assert message == "新增 1 条待批奏章"
    items = pending_storage.get_pending_items()
    assert len(items) == 1
    assert items[0].ai_status == "failed"
    assert items[0].suggested_topic_id is None


def test_run_fetch_worth_reading_false_excluded_but_marked_seen():
    _write_feeds('[[feeds]]\nname = "A"\nurl = "https://a.com/rss"\n')
    _write_ai_config()

    def fake_fetch(url: str) -> list[FeedEntry]:
        return [FeedEntry(title="标题", link="https://a.com/p1", summary="摘要", published=None)]

    def fake_classify(config, title, summary, link) -> AiClassification:
        return AiClassification(
            topic_id="rites", title="t", summary="s",
            classification_reason="r", worth_reading=False, worth_reading_reason="不值得",
        )

    message = run_fetch(fetch_feed_fn=fake_fetch, classify_fn=fake_classify)
    assert message == "新增 0 条待批奏章"
    assert pending_storage.count_pending() == 0
    assert pending_storage.is_entry_seen("https://a.com/rss", "https://a.com/p1") is True


def test_run_fetch_worth_reading_true_stored_in_pending():
    _write_feeds('[[feeds]]\nname = "A"\nurl = "https://a.com/rss"\n')
    _write_ai_config()

    def fake_fetch(url: str) -> list[FeedEntry]:
        return [FeedEntry(title="标题", link="https://a.com/p1", summary="摘要", published=None)]

    def fake_classify(config, title, summary, link) -> AiClassification:
        return AiClassification(
            topic_id="rites", title="AI标题", summary="AI摘要",
            classification_reason="理由", worth_reading=True, worth_reading_reason="值得",
        )

    message = run_fetch(fetch_feed_fn=fake_fetch, classify_fn=fake_classify)
    assert message == "新增 1 条待批奏章"
    items = pending_storage.get_pending_items()
    assert items[0].ai_status == "ok"
    assert items[0].suggested_topic_id == "rites"
    assert items[0].title == "AI标题"


def test_run_fetch_dedup_skips_already_seen_entry():
    _write_feeds('[[feeds]]\nname = "A"\nurl = "https://a.com/rss"\n')

    def fake_fetch(url: str) -> list[FeedEntry]:
        return [FeedEntry(title="标题", link="https://a.com/p1", summary="摘要", published=None)]

    run_fetch(fetch_feed_fn=fake_fetch)
    message = run_fetch(fetch_feed_fn=fake_fetch)
    assert message == "新增 0 条待批奏章"
    assert pending_storage.count_pending() == 1
