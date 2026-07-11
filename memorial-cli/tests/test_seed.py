from memorial.seed import SEED_ITEMS
from memorial.models import SixMinistry

VALID_TOPIC_IDS = {m.ministry_id for m in SixMinistry}
VALID_CONTENT_TYPES = {"web_article", "document", "image_screenshot"}

def test_seed_not_empty():
    assert len(SEED_ITEMS) > 0

def test_all_ids_unique():
    ids = [item.id for item in SEED_ITEMS]
    assert len(ids) == len(set(ids))

def test_all_topic_ids_valid():
    for item in SEED_ITEMS:
        assert item.topic_id in VALID_TOPIC_IDS, f"{item.id} has invalid topic_id: {item.topic_id}"

def test_all_content_types_valid():
    for item in SEED_ITEMS:
        assert item.content_type in VALID_CONTENT_TYPES

def test_all_titles_nonempty():
    for item in SEED_ITEMS:
        assert item.title.strip(), f"{item.id} has empty title"

def test_covers_all_six_ministries():
    covered = {item.topic_id for item in SEED_ITEMS}
    assert covered == VALID_TOPIC_IDS
