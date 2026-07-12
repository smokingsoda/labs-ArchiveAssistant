import time
import uuid
from typing import Callable, Optional

from . import ai_config as ai_config_module
from . import feeds as feeds_module
from . import pending_storage
from .ai_client import AiClassification, classify_entry
from .models import PendingItem
from .rss_fetcher import FeedEntry, fetch_feed


def run_fetch(
    fetch_feed_fn: Callable[[str], list[FeedEntry]] = fetch_feed,
    classify_fn: Callable[..., Optional[AiClassification]] = classify_entry,
) -> str:
    pending_storage.init_pending_db()

    if not feeds_module.feeds_file_exists():
        feeds_module.ensure_feeds_template()
        return "未找到订阅源配置，已生成模板：~/.memorial/feeds.toml，请编辑后重新运行 memorial fetch"

    feed_list = feeds_module.load_feeds()
    if not feed_list:
        return "订阅源列表为空，请编辑 ~/.memorial/feeds.toml 添加订阅源"

    ai_config = ai_config_module.load_ai_config()

    new_pending_count = 0
    for feed in feed_list:
        try:
            entries = fetch_feed_fn(feed.url)
        except Exception:
            continue

        for entry in entries:
            if pending_storage.is_entry_seen(feed.url, entry.link):
                continue

            now = int(time.time() * 1000)
            classification = (
                classify_fn(ai_config, entry.title, entry.summary, entry.link)
                if ai_config is not None
                else None
            )

            if classification is None:
                pending_storage.insert_pending_item(PendingItem(
                    id=str(uuid.uuid4()),
                    source_feed_name=feed.name,
                    source_url=entry.link,
                    suggested_topic_id=None,
                    title=entry.title,
                    summary="",
                    full_text=entry.summary,
                    classification_reason=None,
                    worth_reading_reason=None,
                    ai_status="failed",
                    fetched_at=now,
                ))
                pending_storage.mark_entry_seen(feed.url, entry.link, now)
                new_pending_count += 1
                continue

            pending_storage.mark_entry_seen(feed.url, entry.link, now)

            if not classification.worth_reading:
                continue

            pending_storage.insert_pending_item(PendingItem(
                id=str(uuid.uuid4()),
                source_feed_name=feed.name,
                source_url=entry.link,
                suggested_topic_id=classification.topic_id,
                title=classification.title,
                summary=classification.summary,
                full_text=entry.summary,
                classification_reason=classification.classification_reason,
                worth_reading_reason=classification.worth_reading_reason,
                ai_status="ok",
                fetched_at=now,
            ))
            new_pending_count += 1

    return f"新增 {new_pending_count} 条待批奏章"
