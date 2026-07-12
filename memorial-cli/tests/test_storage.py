import os
import pytest
from memorial.models import KnowledgeItem
import memorial.storage as storage


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    db_file = str(tmp_path / "test.db")
    monkeypatch.setenv("MEMORIAL_DB_PATH", db_file)
    # Force module to re-read env var each call by patching _db_path
    monkeypatch.setattr(storage, "_db_path", lambda: __import__("pathlib").Path(db_file))
    storage.init_db()
    yield


def _item(id="i1", topic_id="rites", title="测试") -> KnowledgeItem:
    return KnowledgeItem(
        id=id, topic_id=topic_id, content_type="web_article",
        title=title, summary="摘要", full_text="正文",
        source_url=None, document_format=None, file_name=None,
        created_at=1_720_000_000_000,
    )


def test_init_db_is_idempotent():
    storage.init_db()  # second call must not raise


def test_empty_on_fresh_db():
    assert storage.is_empty() is True


def test_insert_and_retrieve_by_ministry():
    item = _item()
    storage.insert_item(item)
    assert storage.is_empty() is False
    results = storage.get_items_by_ministry("rites")
    assert len(results) == 1
    assert results[0].title == "测试"


def test_get_items_by_ministry_filters_correctly():
    storage.insert_item(_item(id="i1", topic_id="rites"))
    storage.insert_item(_item(id="i2", topic_id="treasury"))
    assert len(storage.get_items_by_ministry("rites")) == 1
    assert len(storage.get_items_by_ministry("treasury")) == 1


def test_get_all_items():
    storage.insert_item(_item(id="i1", topic_id="rites"))
    storage.insert_item(_item(id="i2", topic_id="treasury"))
    assert len(storage.get_all_items()) == 2


def test_update_item():
    item = _item()
    storage.insert_item(item)
    item.title = "已更新"
    storage.update_item(item)
    assert storage.get_items_by_ministry("rites")[0].title == "已更新"


def test_delete_item():
    item = _item()
    storage.insert_item(item)
    storage.delete_item(item.id)
    assert storage.get_items_by_ministry("rites") == []


def test_search_by_title():
    storage.insert_item(_item(id="i1", title="深度学习"))
    storage.insert_item(_item(id="i2", title="账单分析"))
    results = storage.search_items("深度")
    assert len(results) == 1
    assert results[0].title == "深度学习"


def test_search_returns_empty_on_no_match():
    storage.insert_item(_item())
    assert storage.search_items("不存在的词") == []


def test_approve_pending_item_is_transactional():
    from memorial.pending_storage import init_pending_db

    init_pending_db()
    item = _item(id="shared-id", topic_id="rites", title="批准的条目")
    storage.approve_pending_item(item, pending_id="shared-id")
    assert len(storage.get_items_by_ministry("rites")) == 1
