from memorial.models import SixMinistry, KnowledgeItem, CONTENT_TYPE_LABELS

def test_six_ministry_ids():
    ids = {m.ministry_id for m in SixMinistry}
    assert ids == {"officials", "treasury", "rites", "military", "justice", "works"}

def test_six_ministry_labels_are_set():
    for m in SixMinistry:
        assert "·" in m.label

def test_by_id_found():
    assert SixMinistry.by_id("rites") is SixMinistry.RITES

def test_by_id_not_found():
    assert SixMinistry.by_id("unknown") is None

def test_knowledge_item_fields():
    item = KnowledgeItem(
        id="test-1",
        topic_id="rites",
        content_type="web_article",
        title="测试条目",
        summary="一句话摘要",
        full_text="详细内容",
        source_url="https://example.com",
        document_format=None,
        file_name=None,
        created_at=1_720_000_000_000,
    )
    assert item.id == "test-1"
    assert item.topic_id == "rites"
    assert item.source_url == "https://example.com"

def test_content_type_labels():
    assert CONTENT_TYPE_LABELS["web_article"] == "网页"
    assert CONTENT_TYPE_LABELS["document"] == "文档"
    assert CONTENT_TYPE_LABELS["image_screenshot"] == "图像"
