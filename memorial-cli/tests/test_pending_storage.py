import pytest
from pathlib import Path
from memorial.models import PendingItem
import memorial.pending_storage as pending_storage
import memorial.storage as storage


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    db_file = str(tmp_path / "test.db")
    monkeypatch.setenv("MEMORIAL_DB_PATH", db_file)
    monkeypatch.setattr(storage, "_db_path", lambda: Path(db_file))
    pending_storage.init_pending_db()
    yield


def _pending(id="p1", source_url="https://example.com/a") -> PendingItem:
    return PendingItem(
        id=id,
        source_feed_name="Example Feed",
        source_url=source_url,
        suggested_topic_id="rites",
        title="测试标题",
        summary="测试摘要",
        full_text="正文内容",
        classification_reason="技术内容",
        worth_reading_reason="有价值",
        ai_status="ok",
        fetched_at=1_720_000_000_000,
    )


def test_init_pending_db_is_idempotent():
    pending_storage.init_pending_db()


def test_count_pending_zero_on_fresh_db():
    assert pending_storage.count_pending() == 0


def test_insert_and_count():
    pending_storage.insert_pending_item(_pending())
    assert pending_storage.count_pending() == 1


def test_get_pending_items_ordered_newest_first():
    item1 = _pending(id="p1", source_url="https://a")
    item1.fetched_at = 1_000
    item2 = _pending(id="p2", source_url="https://b")
    item2.fetched_at = 2_000
    pending_storage.insert_pending_item(item1)
    pending_storage.insert_pending_item(item2)
    items = pending_storage.get_pending_items()
    assert [i.id for i in items] == ["p2", "p1"]


def test_get_pending_item_by_id():
    pending_storage.insert_pending_item(_pending())
    item = pending_storage.get_pending_item("p1")
    assert item is not None
    assert item.title == "测试标题"


def test_get_pending_item_missing_returns_none():
    assert pending_storage.get_pending_item("nope") is None


def test_delete_pending_item():
    pending_storage.insert_pending_item(_pending())
    pending_storage.delete_pending_item("p1")
    assert pending_storage.count_pending() == 0


def test_seen_entry_not_seen_initially():
    assert pending_storage.is_entry_seen("https://feed.com/rss", "https://feed.com/a") is False


def test_mark_and_check_seen_entry():
    pending_storage.mark_entry_seen("https://feed.com/rss", "https://feed.com/a", 1_720_000_000_000)
    assert pending_storage.is_entry_seen("https://feed.com/rss", "https://feed.com/a") is True


def test_seen_entry_scoped_by_feed_url():
    pending_storage.mark_entry_seen("https://feed-a.com/rss", "https://shared-link.com/x", 1_720_000_000_000)
    assert pending_storage.is_entry_seen("https://feed-b.com/rss", "https://shared-link.com/x") is False


def test_nullable_suggested_topic_id_for_failed_items():
    item = _pending(id="p-failed", source_url="https://fail")
    item.suggested_topic_id = None
    item.ai_status = "failed"
    item.summary = ""
    item.classification_reason = None
    item.worth_reading_reason = None
    pending_storage.insert_pending_item(item)
    fetched = pending_storage.get_pending_item("p-failed")
    assert fetched.suggested_topic_id is None
    assert fetched.ai_status == "failed"
