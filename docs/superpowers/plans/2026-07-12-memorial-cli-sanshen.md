# 聚合拾遗 CLI 三省自动化 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add an automated RSS ingestion pipeline (中书省) that AI-classifies new content into a review queue (门下省待批), which the user approves/rejects/edits into the existing six-ministry archive (尚书省, already implemented).

**Architecture:** Two new SQLite tables (`pending_items`, `seen_feed_entries`) alongside the existing `knowledge_items` table. A non-interactive `memorial fetch` subcommand runs the pipeline: read RSS feeds from a TOML config → dedupe against a seen-entries ledger → classify via a configurable LLM (OpenAI-compatible / Anthropic / Gemini) → store in the pending queue (or skip if AI marks it not worth reading). The interactive `memorial` TUI gains a "门下待批" panel with y/n/e review actions.

**Tech Stack:** Python ≥ 3.11 stdlib only — `xml.etree.ElementTree` for RSS/Atom parsing, `urllib.request` for HTTP, `tomllib` for config reading. No new third-party dependencies.

## Global Constraints

- All code lives under `memorial-cli/` in the repo root.
- No new third-party dependencies — stdlib only (`xml.etree.ElementTree`, `urllib.request`, `tomllib`, `uuid`, `time`).
- Config files: `~/.memorial/feeds.toml` and `~/.memorial/ai_config.toml`, each overridable via env vars (`MEMORIAL_FEEDS_PATH`, `MEMORIAL_AI_CONFIG_PATH`) for test isolation — same pattern as the existing `MEMORIAL_DB_PATH`.
- `pending_items` and `seen_feed_entries` are new tables in the same SQLite file (`~/.memorial/data.db`), independent of the existing `knowledge_items` table and its `storage.py` interface — do not modify `storage.py`'s existing public functions.
- AI failure (network/HTTP/JSON error) or a hallucinated (invalid) `topic_id` both resolve to `ai_status="failed"`, `suggested_topic_id=NULL` — never trust an unvalidated topic_id from the model.
- Entries are recorded in `seen_feed_entries` regardless of outcome (approved, rejected, worth_reading=false, or AI failure) — failed entries are never automatically retried on a later `memorial fetch` run.
- `memorial fetch` is a non-interactive subcommand dispatched via `sys.argv` in `__main__.py` — no `click` or `argparse` dependency for this single subcommand.
- Six-ministry `topic_id` values remain: `officials`, `treasury`, `rites`, `military`, `justice`, `works` (validated via existing `SixMinistry.by_id()`).

---

## File Map

| File | Responsibility |
|------|----------------|
| `memorial-cli/memorial/models.py` (modify) | Add `PendingItem` dataclass |
| `memorial-cli/memorial/pending_storage.py` (create) | CRUD for `pending_items` + `seen_feed_entries` tables |
| `memorial-cli/memorial/feeds.py` (create) | Read/generate `~/.memorial/feeds.toml` |
| `memorial-cli/memorial/ai_config.py` (create) | Read/generate `~/.memorial/ai_config.toml` |
| `memorial-cli/memorial/rss_fetcher.py` (create) | Fetch and parse RSS/Atom feeds |
| `memorial-cli/memorial/ai_client.py` (create) | LLM request building, Prompt, JSON parsing, topic_id validation |
| `memorial-cli/memorial/fetch.py` (create) | Orchestrates the full 中书省 pipeline |
| `memorial-cli/memorial/__main__.py` (modify) | Add `fetch` subcommand dispatch |
| `memorial-cli/memorial/app.py` (modify) | Add 门下待批 panel (read) + y/n/e review actions (write) |

---

### Task 1: PendingItem Model + Pending Storage Layer

**Files:**
- Modify: `memorial-cli/memorial/models.py`
- Create: `memorial-cli/memorial/pending_storage.py`
- Test: `memorial-cli/tests/test_pending_storage.py`

**Interfaces:**
- Consumes: nothing new (only stdlib)
- Produces:
  - `PendingItem(id, source_feed_name, source_url, suggested_topic_id, title, summary, full_text, classification_reason, worth_reading_reason, ai_status, fetched_at)` dataclass in `memorial.models`
  - `pending_storage.init_pending_db() -> None`
  - `pending_storage.count_pending() -> int`
  - `pending_storage.get_pending_items() -> list[PendingItem]` (newest first)
  - `pending_storage.get_pending_item(item_id: str) -> Optional[PendingItem]`
  - `pending_storage.insert_pending_item(item: PendingItem) -> None`
  - `pending_storage.delete_pending_item(item_id: str) -> None`
  - `pending_storage.is_entry_seen(feed_url: str, entry_link: str) -> bool`
  - `pending_storage.mark_entry_seen(feed_url: str, entry_link: str, first_seen_at: int) -> None`

- [ ] **Step 1: Add `PendingItem` to `models.py`**

Append to `memorial-cli/memorial/models.py`:

```python
@dataclass
class PendingItem:
    id: str
    source_feed_name: str
    source_url: str
    suggested_topic_id: Optional[str]
    title: str
    summary: str
    full_text: str
    classification_reason: Optional[str]
    worth_reading_reason: Optional[str]
    ai_status: str  # "ok" | "failed"
    fetched_at: int  # epoch milliseconds
```

- [ ] **Step 2: Write failing tests for pending storage**

```python
# memorial-cli/tests/test_pending_storage.py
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
```

- [ ] **Step 3: Run tests — expect failure**

```bash
cd memorial-cli && pytest tests/test_pending_storage.py -v
```

Expected: `ModuleNotFoundError: No module named 'memorial.pending_storage'`

- [ ] **Step 4: Implement `pending_storage.py`**

```python
# memorial-cli/memorial/pending_storage.py
import sqlite3
from typing import Optional
from .models import PendingItem
from .storage import _connect


def init_pending_db() -> None:
    with _connect() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS pending_items (
                id                     TEXT PRIMARY KEY,
                source_feed_name       TEXT NOT NULL,
                source_url             TEXT NOT NULL,
                suggested_topic_id     TEXT,
                title                  TEXT NOT NULL,
                summary                TEXT NOT NULL,
                full_text              TEXT NOT NULL,
                classification_reason  TEXT,
                worth_reading_reason   TEXT,
                ai_status              TEXT NOT NULL,
                fetched_at             INTEGER NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS seen_feed_entries (
                feed_url       TEXT NOT NULL,
                entry_link     TEXT NOT NULL,
                first_seen_at  INTEGER NOT NULL,
                PRIMARY KEY (feed_url, entry_link)
            )
        """)


def count_pending() -> int:
    with _connect() as conn:
        return conn.execute("SELECT COUNT(*) FROM pending_items").fetchone()[0]


def get_pending_items() -> list[PendingItem]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM pending_items ORDER BY fetched_at DESC"
        ).fetchall()
    return [_row_to_pending_item(r) for r in rows]


def get_pending_item(item_id: str) -> Optional[PendingItem]:
    with _connect() as conn:
        row = conn.execute(
            "SELECT * FROM pending_items WHERE id = ?", (item_id,)
        ).fetchone()
    return _row_to_pending_item(row) if row else None


def insert_pending_item(item: PendingItem) -> None:
    with _connect() as conn:
        conn.execute(
            """INSERT INTO pending_items
               (id, source_feed_name, source_url, suggested_topic_id, title,
                summary, full_text, classification_reason, worth_reading_reason,
                ai_status, fetched_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (item.id, item.source_feed_name, item.source_url, item.suggested_topic_id,
             item.title, item.summary, item.full_text, item.classification_reason,
             item.worth_reading_reason, item.ai_status, item.fetched_at),
        )


def delete_pending_item(item_id: str) -> None:
    with _connect() as conn:
        conn.execute("DELETE FROM pending_items WHERE id = ?", (item_id,))


def is_entry_seen(feed_url: str, entry_link: str) -> bool:
    with _connect() as conn:
        row = conn.execute(
            "SELECT 1 FROM seen_feed_entries WHERE feed_url = ? AND entry_link = ?",
            (feed_url, entry_link),
        ).fetchone()
    return row is not None


def mark_entry_seen(feed_url: str, entry_link: str, first_seen_at: int) -> None:
    with _connect() as conn:
        conn.execute(
            """INSERT OR IGNORE INTO seen_feed_entries (feed_url, entry_link, first_seen_at)
               VALUES (?, ?, ?)""",
            (feed_url, entry_link, first_seen_at),
        )


def _row_to_pending_item(row: sqlite3.Row) -> PendingItem:
    return PendingItem(
        id=row["id"],
        source_feed_name=row["source_feed_name"],
        source_url=row["source_url"],
        suggested_topic_id=row["suggested_topic_id"],
        title=row["title"],
        summary=row["summary"],
        full_text=row["full_text"],
        classification_reason=row["classification_reason"],
        worth_reading_reason=row["worth_reading_reason"],
        ai_status=row["ai_status"],
        fetched_at=row["fetched_at"],
    )
```

`_connect` is imported from `memorial.storage` (a private function, reused within the same package) so both tables live in the same SQLite file and connection-handling logic isn't duplicated.

- [ ] **Step 5: Run tests — expect pass**

```bash
pytest tests/test_pending_storage.py -v
```

Expected: 11 tests PASSED

- [ ] **Step 6: Commit**

```bash
git add memorial-cli/memorial/models.py memorial-cli/memorial/pending_storage.py memorial-cli/tests/test_pending_storage.py
git commit -m "feat(cli): add PendingItem model and pending storage layer"
```

---

### Task 2: Feeds Config + AI Config Modules

**Files:**
- Create: `memorial-cli/memorial/feeds.py`
- Create: `memorial-cli/memorial/ai_config.py`
- Test: `memorial-cli/tests/test_feeds.py`
- Test: `memorial-cli/tests/test_ai_config.py`

**Interfaces:**
- Consumes: nothing (stdlib `tomllib` only)
- Produces:
  - `Feed(name: str, url: str)` dataclass in `memorial.feeds`
  - `feeds.feeds_file_exists() -> bool`
  - `feeds.ensure_feeds_template() -> None`
  - `feeds.load_feeds() -> list[Feed]`
  - `AiConfig(engine_type: str, base_url: str, model_name: str, api_key: str)` dataclass in `memorial.ai_config`
  - `ai_config.ai_config_file_exists() -> bool`
  - `ai_config.ensure_ai_config_template() -> None`
  - `ai_config.load_ai_config() -> Optional[AiConfig]` (returns `None` if file missing or `api_key` blank)

- [ ] **Step 1: Write failing tests for `feeds.py`**

```python
# memorial-cli/tests/test_feeds.py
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
```

- [ ] **Step 2: Write failing tests for `ai_config.py`**

```python
# memorial-cli/tests/test_ai_config.py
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
```

- [ ] **Step 3: Run tests — expect failure**

```bash
pytest tests/test_feeds.py tests/test_ai_config.py -v
```

Expected: `ModuleNotFoundError` for both `memorial.feeds` and `memorial.ai_config`

- [ ] **Step 4: Implement `feeds.py`**

```python
# memorial-cli/memorial/feeds.py
import os
import tomllib
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Feed:
    name: str
    url: str


_TEMPLATE = """# 聚合拾遗订阅源配置
# 取消下面的注释并替换为你想关注的订阅源，可以有多个 [[feeds]] 块
#
# [[feeds]]
# name = "订阅源名称"
# url = "https://example.com/feed.xml"
"""


def _feeds_path() -> Path:
    env = os.environ.get("MEMORIAL_FEEDS_PATH")
    if env:
        return Path(env)
    return Path.home() / ".memorial" / "feeds.toml"


def feeds_file_exists() -> bool:
    return _feeds_path().exists()


def ensure_feeds_template() -> None:
    path = _feeds_path()
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_TEMPLATE, encoding="utf-8")


def load_feeds() -> list[Feed]:
    path = _feeds_path()
    with path.open("rb") as f:
        data = tomllib.load(f)
    return [Feed(name=entry["name"], url=entry["url"]) for entry in data.get("feeds", [])]
```

- [ ] **Step 5: Implement `ai_config.py`**

```python
# memorial-cli/memorial/ai_config.py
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
```

- [ ] **Step 6: Run tests — expect pass**

```bash
pytest tests/test_feeds.py tests/test_ai_config.py -v
```

Expected: 6 + 5 tests PASSED

- [ ] **Step 7: Commit**

```bash
git add memorial-cli/memorial/feeds.py memorial-cli/memorial/ai_config.py memorial-cli/tests/test_feeds.py memorial-cli/tests/test_ai_config.py
git commit -m "feat(cli): add feeds and AI config file modules"
```

---

### Task 3: RSS/Atom Fetcher

**Files:**
- Create: `memorial-cli/memorial/rss_fetcher.py`
- Test: `memorial-cli/tests/test_rss_fetcher.py`

**Interfaces:**
- Consumes: nothing (stdlib `xml.etree.ElementTree`, `urllib.request`)
- Produces:
  - `FeedEntry(title: str, link: str, summary: str, published: Optional[str])` dataclass
  - `rss_fetcher.parse_feed(xml_text: str) -> list[FeedEntry]` — supports RSS 2.0 and Atom
  - `rss_fetcher.fetch_feed(url: str) -> list[FeedEntry]` — HTTP GET + `parse_feed`, raises on network failure (caller catches)

- [ ] **Step 1: Write failing tests**

```python
# memorial-cli/tests/test_rss_fetcher.py
import pytest
from memorial.rss_fetcher import parse_feed, FeedEntry

RSS_FIXTURE = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>Example Blog</title>
    <item>
      <title>第一篇文章</title>
      <link>https://example.com/post-1</link>
      <description>这是第一篇文章的摘要</description>
      <pubDate>Mon, 01 Jan 2024 08:00:00 GMT</pubDate>
    </item>
    <item>
      <title>第二篇文章</title>
      <link>https://example.com/post-2</link>
      <description>这是第二篇文章的摘要</description>
      <pubDate>Tue, 02 Jan 2024 08:00:00 GMT</pubDate>
    </item>
  </channel>
</rss>
"""

ATOM_FIXTURE = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Example Atom Feed</title>
  <entry>
    <title>Atom 文章一</title>
    <link href="https://example.com/atom-1"/>
    <summary>Atom 摘要一</summary>
    <updated>2024-01-01T08:00:00Z</updated>
  </entry>
  <entry>
    <title>Atom 文章二</title>
    <link href="https://example.com/atom-2"/>
    <summary>Atom 摘要二</summary>
    <updated>2024-01-02T08:00:00Z</updated>
  </entry>
</feed>
"""


def test_parse_rss_returns_two_entries():
    entries = parse_feed(RSS_FIXTURE)
    assert len(entries) == 2


def test_parse_rss_first_entry_fields():
    entries = parse_feed(RSS_FIXTURE)
    assert entries[0] == FeedEntry(
        title="第一篇文章",
        link="https://example.com/post-1",
        summary="这是第一篇文章的摘要",
        published="Mon, 01 Jan 2024 08:00:00 GMT",
    )


def test_parse_atom_returns_two_entries():
    entries = parse_feed(ATOM_FIXTURE)
    assert len(entries) == 2


def test_parse_atom_first_entry_fields():
    entries = parse_feed(ATOM_FIXTURE)
    assert entries[0] == FeedEntry(
        title="Atom 文章一",
        link="https://example.com/atom-1",
        summary="Atom 摘要一",
        published="2024-01-01T08:00:00Z",
    )


def test_parse_feed_rejects_unknown_format():
    with pytest.raises(ValueError):
        parse_feed("<unknown><foo/></unknown>")


def test_parse_rss_skips_items_missing_title_or_link():
    xml = """<rss version="2.0"><channel>
      <item><description>无标题</description></item>
      <item><title>正常</title><link>https://example.com/ok</link></item>
    </channel></rss>"""
    entries = parse_feed(xml)
    assert len(entries) == 1
    assert entries[0].title == "正常"
```

- [ ] **Step 2: Run tests — expect failure**

```bash
pytest tests/test_rss_fetcher.py -v
```

Expected: `ModuleNotFoundError: No module named 'memorial.rss_fetcher'`

- [ ] **Step 3: Implement `rss_fetcher.py`**

```python
# memorial-cli/memorial/rss_fetcher.py
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Optional

ATOM_NS = "{http://www.w3.org/2005/Atom}"


@dataclass
class FeedEntry:
    title: str
    link: str
    summary: str
    published: Optional[str]


def fetch_feed(url: str) -> list[FeedEntry]:
    with urllib.request.urlopen(url, timeout=15) as response:
        raw = response.read()
    return parse_feed(raw.decode("utf-8", errors="replace"))


def parse_feed(xml_text: str) -> list[FeedEntry]:
    root = ET.fromstring(xml_text)
    if root.tag == "rss":
        return _parse_rss(root)
    if root.tag == f"{ATOM_NS}feed":
        return _parse_atom(root)
    raise ValueError(f"不支持的 feed 格式：根标签 {root.tag}")


def _parse_rss(root: ET.Element) -> list[FeedEntry]:
    channel = root.find("channel")
    if channel is None:
        return []
    entries = []
    for item in channel.findall("item"):
        title = _text(item, "title")
        link = _text(item, "link")
        summary = _text(item, "description")
        published = _text(item, "pubDate") or None
        if title and link:
            entries.append(FeedEntry(title=title, link=link, summary=summary, published=published))
    return entries


def _parse_atom(root: ET.Element) -> list[FeedEntry]:
    entries = []
    for entry in root.findall(f"{ATOM_NS}entry"):
        title = _text(entry, f"{ATOM_NS}title")
        link_el = entry.find(f"{ATOM_NS}link")
        link = link_el.get("href", "") if link_el is not None else ""
        summary = _text(entry, f"{ATOM_NS}summary")
        published = _text(entry, f"{ATOM_NS}updated") or None
        if title and link:
            entries.append(FeedEntry(title=title, link=link, summary=summary, published=published))
    return entries


def _text(el: ET.Element, tag: str) -> str:
    child = el.find(tag)
    return (child.text or "").strip() if child is not None else ""
```

- [ ] **Step 4: Run tests — expect pass**

```bash
pytest tests/test_rss_fetcher.py -v
```

Expected: 6 tests PASSED

- [ ] **Step 5: Commit**

```bash
git add memorial-cli/memorial/rss_fetcher.py memorial-cli/tests/test_rss_fetcher.py
git commit -m "feat(cli): add RSS/Atom fetcher and parser"
```

---

### Task 4: AI Client

**Files:**
- Create: `memorial-cli/memorial/ai_client.py`
- Test: `memorial-cli/tests/test_ai_client.py`

**Interfaces:**
- Consumes: `AiConfig` from `memorial.ai_config`; `SixMinistry` from `memorial.models`
- Produces:
  - `AiRequest(endpoint: str, headers: dict[str, str], body: str)` dataclass
  - `AiResponse(status_code: int, body: str)` dataclass
  - `AiClassification(topic_id: str, title: str, summary: str, classification_reason: str, worth_reading: bool, worth_reading_reason: str)` dataclass
  - `UrllibAiTransport` class with `.send(request: AiRequest) -> AiResponse`
  - `classify_entry(config: AiConfig, title: str, summary: str, link: str, transport: Optional[object] = None) -> Optional[AiClassification]` — returns `None` on any failure (network, HTTP non-2xx, JSON parse error, invalid `topic_id`)

- [ ] **Step 1: Write failing tests**

```python
# memorial-cli/tests/test_ai_client.py
import json
from memorial.ai_client import classify_entry, AiRequest, AiResponse, AiClassification
from memorial.ai_config import AiConfig


class FakeTransport:
    def __init__(self, response: AiResponse):
        self._response = response
        self.last_request: AiRequest | None = None

    def send(self, request: AiRequest) -> AiResponse:
        self.last_request = request
        return self._response


def _config(engine_type="openai_compatible") -> AiConfig:
    return AiConfig(
        engine_type=engine_type,
        base_url="https://api.example.com/v1",
        model_name="gpt-4o-mini",
        api_key="sk-test",
    )


VALID_PAYLOAD = {
    "topic_id": "rites",
    "title": "测试标题",
    "summary": "测试摘要",
    "classification_reason": "技术内容",
    "worth_reading": True,
    "worth_reading_reason": "有价值",
}


def _openai_response(payload: dict) -> AiResponse:
    body = json.dumps({"choices": [{"message": {"content": json.dumps(payload)}}]})
    return AiResponse(status_code=200, body=body)


def test_classify_entry_success():
    transport = FakeTransport(_openai_response(VALID_PAYLOAD))
    result = classify_entry(_config(), "原标题", "原摘要", "https://a.com", transport=transport)
    assert result == AiClassification(
        topic_id="rites",
        title="测试标题",
        summary="测试摘要",
        classification_reason="技术内容",
        worth_reading=True,
        worth_reading_reason="有价值",
    )


def test_classify_entry_sends_bearer_auth_for_openai_compatible():
    transport = FakeTransport(_openai_response(VALID_PAYLOAD))
    classify_entry(_config(), "t", "s", "https://a.com", transport=transport)
    assert transport.last_request.headers["Authorization"] == "Bearer sk-test"
    assert transport.last_request.endpoint == "https://api.example.com/v1/chat/completions"


def test_classify_entry_returns_none_on_http_error():
    transport = FakeTransport(AiResponse(status_code=500, body="server error"))
    result = classify_entry(_config(), "t", "s", "https://a.com", transport=transport)
    assert result is None


def test_classify_entry_returns_none_on_invalid_json():
    transport = FakeTransport(_openai_response({"not": "matching schema"}))
    result = classify_entry(_config(), "t", "s", "https://a.com", transport=transport)
    assert result is None


def test_classify_entry_returns_none_on_hallucinated_topic_id():
    payload = dict(VALID_PAYLOAD, topic_id="not-a-real-ministry")
    transport = FakeTransport(_openai_response(payload))
    result = classify_entry(_config(), "t", "s", "https://a.com", transport=transport)
    assert result is None


def test_classify_entry_strips_markdown_code_fence():
    body = json.dumps({
        "choices": [{"message": {"content": "```json\n" + json.dumps(VALID_PAYLOAD) + "\n```"}}]
    })
    transport = FakeTransport(AiResponse(status_code=200, body=body))
    result = classify_entry(_config(), "t", "s", "https://a.com", transport=transport)
    assert result is not None
    assert result.topic_id == "rites"


def test_classify_entry_anthropic_endpoint_and_headers():
    body = json.dumps({"content": [{"text": json.dumps(VALID_PAYLOAD)}]})
    transport = FakeTransport(AiResponse(status_code=200, body=body))
    classify_entry(_config(engine_type="anthropic"), "t", "s", "https://a.com", transport=transport)
    assert transport.last_request.endpoint == "https://api.example.com/v1/messages"
    assert transport.last_request.headers["x-api-key"] == "sk-test"
    assert transport.last_request.headers["anthropic-version"] == "2023-06-01"
```

- [ ] **Step 2: Run tests — expect failure**

```bash
pytest tests/test_ai_client.py -v
```

Expected: `ModuleNotFoundError: No module named 'memorial.ai_client'`

- [ ] **Step 3: Implement `ai_client.py`**

```python
# memorial-cli/memorial/ai_client.py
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
        return AiClassification(
            topic_id=topic_id,
            title=str(data["title"]).strip(),
            summary=str(data["summary"]).strip(),
            classification_reason=str(data["classification_reason"]).strip(),
            worth_reading=bool(data["worth_reading"]),
            worth_reading_reason=str(data["worth_reading_reason"]).strip(),
        )
    except (KeyError, ValueError, TypeError, json.JSONDecodeError):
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
```

- [ ] **Step 4: Run tests — expect pass**

```bash
pytest tests/test_ai_client.py -v
```

Expected: 7 tests PASSED

- [ ] **Step 5: Commit**

```bash
git add memorial-cli/memorial/ai_client.py memorial-cli/tests/test_ai_client.py
git commit -m "feat(cli): add AI client with OpenAI-compatible/Anthropic/Gemini support"
```

---

### Task 5: Fetch Orchestration + `memorial fetch` Subcommand

**Files:**
- Create: `memorial-cli/memorial/fetch.py`
- Modify: `memorial-cli/memorial/__main__.py`
- Test: `memorial-cli/tests/test_fetch.py`

**Interfaces:**
- Consumes:
  - `feeds.feeds_file_exists()`, `feeds.ensure_feeds_template()`, `feeds.load_feeds() -> list[Feed]`
  - `ai_config.load_ai_config() -> Optional[AiConfig]`
  - `rss_fetcher.fetch_feed(url) -> list[FeedEntry]`
  - `ai_client.classify_entry(config, title, summary, link) -> Optional[AiClassification]`
  - `pending_storage.init_pending_db()`, `.is_entry_seen()`, `.mark_entry_seen()`, `.insert_pending_item()`
- Produces: `fetch.run_fetch(fetch_feed_fn=fetch_feed, classify_fn=classify_entry) -> str` — returns a human-readable summary message; `__main__.py` prints it

- [ ] **Step 1: Write failing tests**

```python
# memorial-cli/tests/test_fetch.py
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
```

- [ ] **Step 2: Run tests — expect failure**

```bash
pytest tests/test_fetch.py -v
```

Expected: `ModuleNotFoundError: No module named 'memorial.fetch'`

- [ ] **Step 3: Implement `fetch.py`**

```python
# memorial-cli/memorial/fetch.py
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
```

- [ ] **Step 4: Run tests — expect pass**

```bash
pytest tests/test_fetch.py -v
```

Expected: 7 tests PASSED

- [ ] **Step 5: Add `fetch` subcommand to `__main__.py`**

Replace the full contents of `memorial-cli/memorial/__main__.py`:

```python
# memorial-cli/memorial/__main__.py
import sys

from .app import MemorialApp
from .fetch import run_fetch
from .pending_storage import init_pending_db
from .seed import SEED_ITEMS
from .storage import init_db, insert_item, is_empty


def main() -> None:
    init_db()
    init_pending_db()
    if is_empty():
        for item in SEED_ITEMS:
            insert_item(item)

    if len(sys.argv) > 1 and sys.argv[1] == "fetch":
        print(run_fetch())
        return

    app = MemorialApp()
    app.run()


if __name__ == "__main__":
    main()
```

- [ ] **Step 6: Run full test suite — expect pass**

```bash
pytest tests/ -v
```

Expected: all tests (39 from Tasks 1-4 + 7 new = 46) PASSED

- [ ] **Step 7: Manual smoke test of `memorial fetch`**

```bash
cd memorial-cli && pip install -e .
MEMORIAL_DB_PATH=/tmp/memorial-smoke-test.db \
MEMORIAL_FEEDS_PATH=/tmp/memorial-smoke-feeds.toml \
MEMORIAL_AI_CONFIG_PATH=/tmp/memorial-smoke-ai.toml \
memorial fetch
```

Expected output: `未找到订阅源配置，已生成模板：~/.memorial/feeds.toml，请编辑后重新运行 memorial fetch`

Verify the template file was created:

```bash
cat /tmp/memorial-smoke-feeds.toml
rm -f /tmp/memorial-smoke-test.db /tmp/memorial-smoke-feeds.toml /tmp/memorial-smoke-ai.toml
```

- [ ] **Step 8: Commit**

```bash
git add memorial-cli/memorial/fetch.py memorial-cli/memorial/__main__.py memorial-cli/tests/test_fetch.py
git commit -m "feat(cli): add fetch pipeline orchestration and memorial fetch subcommand"
```

---

### Task 6: 门下待批 TUI Panel (Read-Only Display)

**Files:**
- Modify: `memorial-cli/memorial/app.py`

**Interfaces:**
- Consumes: `pending_storage.count_pending()`, `pending_storage.get_pending_items() -> list[PendingItem]`; `PendingItem` from `memorial.models`
- Produces: `MemorialApp._viewing_pending: bool`, `MemorialApp._pending_items: list[PendingItem]`, `MemorialApp._current_pending_item: Optional[PendingItem]` — new instance state that Task 7 reads and mutates

No automated tests — Textual UI verified manually per the checklist in Step 3. This mirrors the approach used for the original three-panel TUI (Task 4 of the base plan).

- [ ] **Step 1: Add imports and new instance state**

In `memorial-cli/memorial/app.py`, update the imports block:

```python
from .models import KnowledgeItem, PendingItem, SixMinistry, CONTENT_TYPE_LABELS
from .pending_storage import count_pending, get_pending_items
from .storage import (
    delete_item,
    get_items_by_ministry,
    insert_item,
    search_items,
    update_item,
)
```

In `MemorialApp.__init__`, add after the existing `self._search_active: bool = False` line:

```python
        self._viewing_pending: bool = False
        self._pending_items: list[PendingItem] = []
        self._current_pending_item: Optional[PendingItem] = None
```

- [ ] **Step 2: Add pending entry to ministry list and a pending-list populate method**

Replace `_populate_ministry_list`:

```python
    def _populate_ministry_list(self) -> None:
        ml = self.query_one("#ministry-list", ListView)
        ml.clear()
        for m in SixMinistry:
            ml.append(ListItem(Label(m.label), id=f"m-{m.ministry_id}"))
        ml.append(ListItem(Label(f"门下待批 ({count_pending()})"), id="pending"))
```

Add a new method right after `_populate_item_list`:

```python
    def _populate_pending_list(self) -> None:
        items = get_pending_items()
        self._pending_items = items
        il = self.query_one("#item-list", ListView)
        il.clear()
        for item in items:
            badge = "AI 加工失败" if item.ai_status == "failed" else "待批"
            il.append(ListItem(Label(f"{item.title}  [{badge}]")))
        self._current_pending_item = items[0] if items else None
        if items:
            il.index = 0
        self._refresh_detail()

    def _refresh_pending_ministry_label(self) -> None:
        ml = self.query_one("#ministry-list", ListView)
        pending_list_item = ml.query_one("#pending", ListItem)
        label = pending_list_item.query_one(Label)
        label.update(f"门下待批 ({count_pending()})")
```

- [ ] **Step 3: Branch ministry/item highlight handling on the pending entry**

Replace `on_list_view_highlighted`:

```python
    def on_list_view_highlighted(self, event: ListView.Highlighted) -> None:
        if event.list_view.id == "ministry-list" and event.item is not None:
            raw_id = event.item.id or ""
            if raw_id == "pending":
                if not self._viewing_pending:
                    self._viewing_pending = True
                    self.action_clear_search()
                    self._populate_pending_list()
            elif raw_id.startswith("m-"):
                ministry_id = raw_id[2:]
                m = SixMinistry.by_id(ministry_id)
                if m and (m != self._current_ministry or self._viewing_pending):
                    self._current_ministry = m
                    self._viewing_pending = False
                    self.action_clear_search()
                    self._populate_item_list()
        elif event.list_view.id == "item-list":
            il = self.query_one("#item-list", ListView)
            idx = il.index
            if self._viewing_pending:
                if idx is not None and 0 <= idx < len(self._pending_items):
                    self._current_pending_item = self._pending_items[idx]
                else:
                    self._current_pending_item = None
            else:
                if idx is not None and 0 <= idx < len(self._items):
                    self._current_item = self._items[idx]
                else:
                    self._current_item = None
            self._refresh_detail()
```

- [ ] **Step 4: Branch detail pane rendering on `_viewing_pending`**

Replace `_refresh_detail`:

```python
    def _refresh_detail(self) -> None:
        pane = self.query_one("#detail-pane", VerticalScroll)
        pane.remove_children()

        if self._viewing_pending:
            item = self._current_pending_item
            if item is None:
                pane.mount(Static("（暂无待批奏章）"))
                return
            date = _fmt_date(item.fetched_at)
            if item.ai_status == "failed":
                pane.mount(
                    Static(item.title, classes="detail-title"),
                    Static(f"来源：{item.source_feed_name}  ·  {date}  ·  AI 加工失败", classes="detail-meta"),
                    Static("以下为原始抓取内容：", classes="detail-summary"),
                    Static("─" * 40, classes="detail-divider"),
                    Static(item.full_text or "（无正文）", classes="detail-body"),
                )
            else:
                ministry = SixMinistry.by_id(item.suggested_topic_id) if item.suggested_topic_id else None
                label = ministry.label if ministry else "未分类"
                pane.mount(
                    Static(item.title, classes="detail-title"),
                    Static(f"来源：{item.source_feed_name}  ·  建议归入：{label}  ·  {date}", classes="detail-meta"),
                    Static(item.summary, classes="detail-summary"),
                    Static(f"归类理由：{item.classification_reason}", classes="detail-reason"),
                    Static(f"值得一看：{item.worth_reading_reason}", classes="detail-reason"),
                    Static("─" * 40, classes="detail-divider"),
                    Static(item.full_text or "（无正文）", classes="detail-body"),
                )
            return

        item = self._current_item
        if item is None:
            pane.mount(Static("（此部门暂无条目）"))
            return
        ministry = SixMinistry.by_id(item.topic_id)
        label = ministry.label if ministry else item.topic_id
        ct = _ct_badge(item.content_type)
        date = _fmt_date(item.created_at)
        pane.mount(
            Static(item.title, classes="detail-title"),
            Static(f"{label}  ·  {ct}  ·  {date}", classes="detail-meta"),
            Static(item.summary, classes="detail-summary"),
            Static("─" * 40, classes="detail-divider"),
            Static(item.full_text or "（无正文）", classes="detail-body"),
        )
        if item.source_url:
            pane.mount(Static(f"\n来源：{item.source_url}", classes="detail-url"))
```

- [ ] **Step 5: Add `.detail-reason` CSS rule**

In `MemorialApp.CSS`, add after the `.detail-divider` rule:

```
    .detail-reason { color: $text-muted; margin-bottom: 1; }
```

- [ ] **Step 6: Guard add/delete/search actions while viewing pending**

In `action_add_item`, add a guard as the first lines of the method body:

```python
    def action_add_item(self) -> None:
        if self._viewing_pending:
            self.notify("门下待批列表不支持新增，请先切换到六部", severity="warning")
            return
        def _on_result(result: Optional[KnowledgeItem]) -> None:
```

(Keep the rest of the existing method body unchanged below this guard.)

In `action_delete_item`, add the same style of guard as the first lines:

```python
    def action_delete_item(self) -> None:
        if self._viewing_pending:
            self.notify("待批奏章请用 [n] 驳回", severity="warning")
            return
        if self._current_item is None:
```

(Keep the rest of the existing method body unchanged below this guard.)

In `action_toggle_search`, add a guard as the first lines:

```python
    def action_toggle_search(self) -> None:
        if self._viewing_pending:
            return
        si = self.query_one("#search-input", Input)
```

- [ ] **Step 7: Make `action_open_url` work for both views**

Replace `action_open_url`:

```python
    def action_open_url(self) -> None:
        if self._viewing_pending:
            url = self._current_pending_item.source_url if self._current_pending_item else None
        else:
            url = self._current_item.source_url if self._current_item else None
        if not url:
            self.notify("此条目无来源链接", severity="warning")
            return
        webbrowser.open(url)
```

- [ ] **Step 8: Manual smoke test**

```bash
cd memorial-cli && pip install -e .
memorial
```

Verify:
1. Left ministry list shows "门下待批 (0)" as a 7th entry below the six ministries
2. Selecting it shows an empty item list and "（暂无待批奏章）" in the detail pane
3. Pressing `/` while on 门下待批 does nothing (search stays disabled)
4. Pressing `a` while on 门下待批 shows the "不支持新增" warning
5. Pressing `d` while on 门下待批 shows the "请用 [n] 驳回" warning
6. Switching back to any of the six ministries restores normal browsing (search, add, delete all work again)

To see real pending data rendered, manually insert a row via Python before launching:

```bash
python3 -c "
import os
os.environ['MEMORIAL_DB_PATH'] = os.path.expanduser('~/.memorial/data.db')
from memorial.pending_storage import init_pending_db, insert_pending_item
from memorial.models import PendingItem
init_pending_db()
insert_pending_item(PendingItem(
    id='smoke-test-1', source_feed_name='测试订阅源', source_url='https://example.com/x',
    suggested_topic_id='rites', title='手动插入的待批奏章', summary='用于验证 UI 渲染',
    full_text='这是正文内容，用于人工验证门下待批面板的展示效果。',
    classification_reason='涉及技术内容', worth_reading_reason='测试用途',
    ai_status='ok', fetched_at=1720000000000,
))
"
memorial
```

Verify the ministry list shows "门下待批 (1)", selecting it shows the item with a "待批" badge, and the detail pane shows title/来源/建议归入/摘要/归类理由/值得一看/正文.

Clean up the smoke-test row afterward:

```bash
python3 -c "
import os
os.environ['MEMORIAL_DB_PATH'] = os.path.expanduser('~/.memorial/data.db')
from memorial.pending_storage import init_pending_db, delete_pending_item
init_pending_db()
delete_pending_item('smoke-test-1')
"
```

- [ ] **Step 9: Commit**

```bash
git add memorial-cli/memorial/app.py
git commit -m "feat(cli): add read-only 门下待批 panel to TUI"
```

---

### Task 7: 审阅动作 — 准奏 / 驳回 / 编辑后准奏 (y/n/e)

**Files:**
- Modify: `memorial-cli/memorial/app.py`

**Interfaces:**
- Consumes: `pending_storage.delete_pending_item(item_id)`; `storage.insert_item(item)`; `ItemFormScreen` (modified in Step 1 below); `self._viewing_pending`, `self._current_pending_item`, `self._refresh_pending_ministry_label()`, `self._populate_pending_list()` from Task 6
- Produces: `MemorialApp.action_approve_pending()`, `MemorialApp.action_reject_pending()`; `ItemFormScreen.__init__(item=None, force_blank_topic=False)`

No automated tests — manual verification per Step 6 checklist, consistent with the rest of the interactive TUI surface.

- [ ] **Step 1: Add `force_blank_topic` support to `ItemFormScreen`**

Replace `ItemFormScreen.__init__` and the `topic_id` `Select` line inside `compose`:

```python
    def __init__(self, item: Optional[KnowledgeItem] = None, force_blank_topic: bool = False) -> None:
        super().__init__()
        self._item = item
        self._force_blank_topic = force_blank_topic

    def compose(self) -> ComposeResult:
        item = self._item
        with Vertical(id="form"):
            yield Label("标题 *")
            yield Input(value=item.title if item else "", placeholder="条目标题", id="title")
            yield Label("所属部门 *")
            topic_default = (
                Select.BLANK if self._force_blank_topic
                else (item.topic_id if item else "rites")
            )
            yield Select(
                self.MINISTRY_OPTIONS,
                value=topic_default,
                id="topic_id",
            )
```

(Keep the remaining lines of `compose` — `content_type` Select through the buttons — unchanged.)

- [ ] **Step 2: Add pending-aware bindings**

In `MemorialApp.BINDINGS`, add two new entries after the `delete_item` binding:

```python
    BINDINGS = [
        Binding("a", "add_item", "新增"),
        Binding("e", "edit_item", "编辑"),
        Binding("d", "delete_item", "删除"),
        Binding("y", "approve_pending", "准奏", show=False),
        Binding("n", "reject_pending", "驳回", show=False),
        Binding("slash", "toggle_search", "搜索"),
        Binding("escape", "clear_search", "清除搜索", show=False),
        Binding("o", "open_url", "打开来源"),
        Binding("q", "quit", "退出"),
    ]
```

- [ ] **Step 3: Branch `action_edit_item` on `_viewing_pending`**

Replace `action_edit_item`:

```python
    def action_edit_item(self) -> None:
        if self._viewing_pending:
            self._edit_pending_item()
            return

        if self._current_item is None:
            self.notify("没有选中的条目", severity="warning")
            return

        item = self._current_item

        def _on_result(result: Optional[KnowledgeItem]) -> None:
            if result is not None:
                update_item(result)
                self.action_clear_search()
                self._populate_item_list()

        self.push_screen(ItemFormScreen(item), _on_result)

    def _edit_pending_item(self) -> None:
        pending = self._current_pending_item
        if pending is None:
            self.notify("没有选中的待批奏章", severity="warning")
            return

        prefill = KnowledgeItem(
            id=pending.id,
            topic_id=pending.suggested_topic_id or "rites",
            content_type="web_article",
            title=pending.title,
            summary=pending.summary,
            full_text=pending.full_text,
            source_url=pending.source_url,
            document_format=None,
            file_name=None,
            created_at=pending.fetched_at,
        )
        force_blank = pending.suggested_topic_id is None

        def _on_result(result: Optional[KnowledgeItem]) -> None:
            if result is not None:
                insert_item(result)
                delete_pending_item(pending.id)
                self._refresh_pending_ministry_label()
                self._populate_pending_list()
                ministry = SixMinistry.by_id(result.topic_id)
                self.notify(f"已准奏，归入「{ministry.label if ministry else result.topic_id}」")

        self.push_screen(ItemFormScreen(prefill, force_blank_topic=force_blank), _on_result)
```

- [ ] **Step 4: Add `action_approve_pending` (y)**

Add this method after `_edit_pending_item`:

```python
    def action_approve_pending(self) -> None:
        if not self._viewing_pending:
            return
        pending = self._current_pending_item
        if pending is None:
            self.notify("没有选中的待批奏章", severity="warning")
            return
        if pending.suggested_topic_id is None or SixMinistry.by_id(pending.suggested_topic_id) is None:
            self.notify("请先编辑指定部门", severity="warning")
            return

        knowledge_item = KnowledgeItem(
            id=pending.id,
            topic_id=pending.suggested_topic_id,
            content_type="web_article",
            title=pending.title,
            summary=pending.summary,
            full_text=pending.full_text,
            source_url=pending.source_url,
            document_format=None,
            file_name=None,
            created_at=pending.fetched_at,
        )
        insert_item(knowledge_item)
        delete_pending_item(pending.id)
        self._refresh_pending_ministry_label()
        self._populate_pending_list()
        ministry = SixMinistry.by_id(pending.suggested_topic_id)
        self.notify(f"已准奏，归入「{ministry.label}」")
```

- [ ] **Step 5: Add `action_reject_pending` (n)**

Add this method after `action_approve_pending`:

```python
    def action_reject_pending(self) -> None:
        if not self._viewing_pending:
            return
        pending = self._current_pending_item
        if pending is None:
            self.notify("没有选中的待批奏章", severity="warning")
            return
        delete_pending_item(pending.id)
        self._refresh_pending_ministry_label()
        self._populate_pending_list()
        self.notify(f"已驳回「{pending.title}」")
```

Update the import line to include `delete_pending_item`:

```python
from .pending_storage import count_pending, delete_pending_item, get_pending_items
```

- [ ] **Step 6: Manual smoke test**

```bash
cd memorial-cli
python3 -c "
import os
os.environ['MEMORIAL_DB_PATH'] = os.path.expanduser('~/.memorial/data.db')
from memorial.pending_storage import init_pending_db, insert_pending_item
from memorial.models import PendingItem
init_pending_db()
insert_pending_item(PendingItem(
    id='smoke-approve', source_feed_name='测试源', source_url='https://example.com/1',
    suggested_topic_id='rites', title='待准奏条目', summary='摘要',
    full_text='正文', classification_reason='理由', worth_reading_reason='值得',
    ai_status='ok', fetched_at=1720000000000,
))
insert_pending_item(PendingItem(
    id='smoke-reject', source_feed_name='测试源', source_url='https://example.com/2',
    suggested_topic_id='treasury', title='待驳回条目', summary='摘要',
    full_text='正文', classification_reason='理由', worth_reading_reason='值得',
    ai_status='ok', fetched_at=1720000001000,
))
insert_pending_item(PendingItem(
    id='smoke-failed', source_feed_name='测试源', source_url='https://example.com/3',
    suggested_topic_id=None, title='AI失败条目', summary='',
    full_text='原始正文', classification_reason=None, worth_reading_reason=None,
    ai_status='failed', fetched_at=1720000002000,
))
"
memorial
```

Verify:
1. 门下待批 shows "(3)"
2. Select "待准奏条目", press `y` → notification "已准奏，归入「礼·典章」", item disappears from pending list, count drops to (2)
3. Switch to 礼·典章 ministry → the approved item now appears there
4. Switch back to 门下待批, select "待驳回条目", press `n` → notification "已驳回「待驳回条目」", item disappears, count drops to (1)
5. Select "AI失败条目" (badge shows "AI 加工失败"), press `y` → notification "请先编辑指定部门" (item stays in queue)
6. Press `e` on the same item → form opens with 所属部门 showing no default selection; pick "户·府库", save → notification "已准奏，归入「户·府库」", count drops to (0)
7. Switch to 户·府库 ministry → the item appears there with the manually chosen ministry

```bash
python3 -c "
import os
os.environ['MEMORIAL_DB_PATH'] = os.path.expanduser('~/.memorial/data.db')
from memorial.storage import init_db, delete_item
init_db()
delete_item('smoke-approve')
delete_item('smoke-failed')
"
```

(`smoke-reject` was deleted by the `n` action in step 4 above; no cleanup needed for it.)

- [ ] **Step 7: Run full test suite — confirm no regressions**

```bash
pytest tests/ -v
```

Expected: all 46 tests still PASSED (Task 7 adds no new automated tests, only TUI code)

- [ ] **Step 8: Commit**

```bash
git add memorial-cli/memorial/app.py
git commit -m "feat(cli): add 门下待批 review actions — approve/reject/edit-approve"
```

---

## Self-Review

**Spec coverage:**

| Spec requirement | Task |
|---|---|
| `PendingItem` model, `pending_items` + `seen_feed_entries` tables | Task 1 |
| `feeds.toml` read/template generation | Task 2 |
| `ai_config.toml` read/template generation | Task 2 |
| RSS + Atom parsing | Task 3 |
| AI client: 3 engine types, Prompt, JSON parsing, topic_id validation | Task 4 |
| Dedup via `seen_feed_entries`, failed items not retried | Task 1 (schema) + Task 5 (always marks seen) |
| `worth_reading` filtering | Task 4 (field) + Task 5 (branch) |
| AI failure → `ai_status=failed`, raw content stored | Task 5 |
| Missing `ai_config.toml`/blank `api_key` → treated as failure, doesn't block pipeline | Task 2 (`load_ai_config` returns `None`) + Task 5 |
| Missing `feeds.toml` → template + exit | Task 5 |
| `memorial fetch` subcommand | Task 5 |
| 门下待批 panel with live count | Task 6 |
| Detail pane shows classification_reason/worth_reading_reason, failed-state rendering | Task 6 |
| `y`/`n`/`e` review actions | Task 7 |
| `y` blocked when `suggested_topic_id` invalid/NULL | Task 7 |
| `e` prefills form, forces blank ministry selection when `suggested_topic_id` is NULL | Task 7 |
| No third-party dependencies | All tasks use stdlib only |

**Placeholder scan:** No TBDs, no "similar to Task N" references, every step has complete code.

**Type consistency:** `PendingItem` fields (Task 1) match the columns `pending_storage.py` reads/writes (Task 1), match the fields `fetch.py` populates (Task 5), match the fields `app.py` renders and converts to `KnowledgeItem` (Tasks 6–7). `Feed`, `AiConfig`, `FeedEntry`, `AiClassification` dataclass fields are consistent across every module that constructs or consumes them. `ItemFormScreen.__init__` signature change in Task 7 (`force_blank_topic` parameter, default `False`) is backward-compatible with its two existing call sites in `action_add_item`/`action_edit_item` from the base plan, which don't pass it.
