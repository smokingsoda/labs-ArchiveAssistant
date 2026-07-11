# 聚合拾遗 CLI Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a full-screen three-panel TUI tool (`memorial`) on macOS that lets the user browse and read knowledge entries (奏章) organized by the six imperial ministries (六部).

**Architecture:** A standalone Python package under `memorial-cli/` in the existing repo. Data persists in `~/.memorial/data.db` (SQLite, auto-created on first run). First run detects empty DB and seeds it from built-in sample data. The Textual TUI presents a left ministry panel, middle item list, and right detail pane; modals handle add/edit/delete.

**Tech Stack:** Python ≥ 3.11, Textual ≥ 0.80, pytest, sqlite3 (stdlib)

## Global Constraints

- All code lives under `memorial-cli/` in the repo root.
- DB path is `~/.memorial/data.db` by default; override via `MEMORIAL_DB_PATH` env var (used in tests).
- `topic_id` must be one of: `officials`, `treasury`, `rites`, `military`, `justice`, `works`.
- `content_type` must be one of: `web_article`, `document`, `image_screenshot`.
- No external HTTP dependencies in this plan (AI features are future work).
- Python entry point: `memorial` command (via `pyproject.toml` script) and `python -m memorial`.

---

## File Map

| File | Responsibility |
|------|----------------|
| `memorial-cli/pyproject.toml` | Build config, deps, entry point |
| `memorial-cli/memorial/__init__.py` | Empty package marker |
| `memorial-cli/memorial/__main__.py` | `main()` entry — init DB, seed if empty, launch App |
| `memorial-cli/memorial/models.py` | `SixMinistry` enum, `KnowledgeItem` dataclass |
| `memorial-cli/memorial/storage.py` | SQLite CRUD: init, insert, update, delete, query |
| `memorial-cli/memorial/seed.py` | All sample entries ported from Android `SampleKnowledgeData.kt` |
| `memorial-cli/memorial/app.py` | Textual `App`, three panels, modals |
| `memorial-cli/tests/__init__.py` | Empty |
| `memorial-cli/tests/test_models.py` | Unit tests for `SixMinistry` and `KnowledgeItem` |
| `memorial-cli/tests/test_storage.py` | Storage tests using temp DB via env var |
| `memorial-cli/tests/test_seed.py` | Verify seed integrity |

---

### Task 1: Scaffolding + Data Models

**Files:**
- Create: `memorial-cli/pyproject.toml`
- Create: `memorial-cli/memorial/__init__.py`
- Create: `memorial-cli/memorial/models.py`
- Create: `memorial-cli/tests/__init__.py`
- Test: `memorial-cli/tests/test_models.py`

**Interfaces:**
- Produces:
  - `SixMinistry` enum with `.ministry_id: str` and `.label: str` per member, plus `SixMinistry.by_id(id: str) -> SixMinistry | None`
  - `KnowledgeItem(id, topic_id, content_type, title, summary, full_text, source_url, document_format, file_name, created_at)` dataclass
  - `CONTENT_TYPE_LABELS: dict[str, str]` mapping `"web_article" → "网页"`, etc.

- [ ] **Step 1: Create `pyproject.toml`**

```toml
# memorial-cli/pyproject.toml
[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"

[project]
name = "memorial"
version = "0.1.0"
description = "聚合拾遗 macOS CLI"
requires-python = ">=3.11"
dependencies = [
    "textual>=0.80.0",
]

[project.scripts]
memorial = "memorial.__main__:main"

[tool.setuptools.packages.find]
where = ["."]
include = ["memorial*"]

[tool.pytest.ini_options]
testpaths = ["tests"]
```

- [ ] **Step 2: Create empty package markers**

```bash
mkdir -p memorial-cli/memorial memorial-cli/tests
touch memorial-cli/memorial/__init__.py memorial-cli/tests/__init__.py
```

- [ ] **Step 3: Write failing tests for models**

```python
# memorial-cli/tests/test_models.py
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
```

- [ ] **Step 4: Run tests — expect failure**

```bash
cd memorial-cli && pip install -e ".[dev]" 2>/dev/null || pip install -e .
pytest tests/test_models.py -v
```

Expected: `ModuleNotFoundError: No module named 'memorial.models'`

- [ ] **Step 5: Implement `models.py`**

```python
# memorial-cli/memorial/models.py
from dataclasses import dataclass
from enum import Enum
from typing import Optional


class SixMinistry(Enum):
    OFFICIALS = ("officials", "吏·名籍")
    TREASURY  = ("treasury",  "户·府库")
    RITES     = ("rites",     "礼·典章")
    MILITARY  = ("military",  "兵·行令")
    JUSTICE   = ("justice",   "刑·稽核")
    WORKS     = ("works",     "工·营造")

    def __init__(self, ministry_id: str, label: str) -> None:
        self.ministry_id = ministry_id
        self.label = label

    @classmethod
    def by_id(cls, ministry_id: str) -> Optional["SixMinistry"]:
        for m in cls:
            if m.ministry_id == ministry_id:
                return m
        return None


CONTENT_TYPE_LABELS: dict[str, str] = {
    "web_article": "网页",
    "document": "文档",
    "image_screenshot": "图像",
}


@dataclass
class KnowledgeItem:
    id: str
    topic_id: str
    content_type: str
    title: str
    summary: str
    full_text: str
    source_url: Optional[str]
    document_format: Optional[str]
    file_name: Optional[str]
    created_at: int  # epoch milliseconds
```

- [ ] **Step 6: Run tests — expect pass**

```bash
pytest tests/test_models.py -v
```

Expected: 6 tests PASSED

- [ ] **Step 7: Commit**

```bash
git add memorial-cli/
git commit -m "feat(cli): scaffold project and add data models"
```

---

### Task 2: Storage Layer

**Files:**
- Create: `memorial-cli/memorial/storage.py`
- Test: `memorial-cli/tests/test_storage.py`

**Interfaces:**
- Consumes: `KnowledgeItem` from `memorial.models`
- Produces:
  - `init_db() -> None` — create schema, idempotent
  - `is_empty() -> bool`
  - `get_items_by_ministry(topic_id: str) -> list[KnowledgeItem]` — ordered newest first
  - `get_all_items() -> list[KnowledgeItem]`
  - `insert_item(item: KnowledgeItem) -> None`
  - `update_item(item: KnowledgeItem) -> None`
  - `delete_item(item_id: str) -> None`
  - `search_items(query: str) -> list[KnowledgeItem]` — LIKE match on title+summary+full_text

- [ ] **Step 1: Write failing storage tests**

```python
# memorial-cli/tests/test_storage.py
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
```

- [ ] **Step 2: Run tests — expect failure**

```bash
pytest tests/test_storage.py -v
```

Expected: `ModuleNotFoundError: No module named 'memorial.storage'`

- [ ] **Step 3: Implement `storage.py`**

```python
# memorial-cli/memorial/storage.py
import os
import sqlite3
from pathlib import Path
from typing import Optional
from .models import KnowledgeItem


def _db_path() -> Path:
    env = os.environ.get("MEMORIAL_DB_PATH")
    if env:
        return Path(env)
    return Path.home() / ".memorial" / "data.db"


def _connect() -> sqlite3.Connection:
    path = _db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _connect() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS knowledge_items (
                id              TEXT PRIMARY KEY,
                topic_id        TEXT NOT NULL,
                content_type    TEXT NOT NULL,
                title           TEXT NOT NULL,
                summary         TEXT NOT NULL,
                full_text       TEXT NOT NULL,
                source_url      TEXT,
                document_format TEXT,
                file_name       TEXT,
                created_at      INTEGER NOT NULL
            )
        """)


def is_empty() -> bool:
    with _connect() as conn:
        return conn.execute("SELECT COUNT(*) FROM knowledge_items").fetchone()[0] == 0


def get_items_by_ministry(topic_id: str) -> list[KnowledgeItem]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM knowledge_items WHERE topic_id = ? ORDER BY created_at DESC",
            (topic_id,),
        ).fetchall()
    return [_row_to_item(r) for r in rows]


def get_all_items() -> list[KnowledgeItem]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM knowledge_items ORDER BY created_at DESC"
        ).fetchall()
    return [_row_to_item(r) for r in rows]


def insert_item(item: KnowledgeItem) -> None:
    with _connect() as conn:
        conn.execute(
            """INSERT INTO knowledge_items
               (id, topic_id, content_type, title, summary, full_text,
                source_url, document_format, file_name, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (item.id, item.topic_id, item.content_type, item.title, item.summary,
             item.full_text, item.source_url, item.document_format,
             item.file_name, item.created_at),
        )


def update_item(item: KnowledgeItem) -> None:
    with _connect() as conn:
        conn.execute(
            """UPDATE knowledge_items SET
               topic_id=?, content_type=?, title=?, summary=?, full_text=?,
               source_url=?, document_format=?, file_name=?
               WHERE id=?""",
            (item.topic_id, item.content_type, item.title, item.summary,
             item.full_text, item.source_url, item.document_format,
             item.file_name, item.id),
        )


def delete_item(item_id: str) -> None:
    with _connect() as conn:
        conn.execute("DELETE FROM knowledge_items WHERE id = ?", (item_id,))


def search_items(query: str) -> list[KnowledgeItem]:
    pattern = f"%{query}%"
    with _connect() as conn:
        rows = conn.execute(
            """SELECT * FROM knowledge_items
               WHERE title LIKE ? OR summary LIKE ? OR full_text LIKE ?
               ORDER BY created_at DESC""",
            (pattern, pattern, pattern),
        ).fetchall()
    return [_row_to_item(r) for r in rows]


def _row_to_item(row: sqlite3.Row) -> KnowledgeItem:
    return KnowledgeItem(
        id=row["id"],
        topic_id=row["topic_id"],
        content_type=row["content_type"],
        title=row["title"],
        summary=row["summary"],
        full_text=row["full_text"],
        source_url=row["source_url"],
        document_format=row["document_format"],
        file_name=row["file_name"],
        created_at=row["created_at"],
    )
```

- [ ] **Step 4: Run tests — expect pass**

```bash
pytest tests/test_storage.py -v
```

Expected: 9 tests PASSED

- [ ] **Step 5: Commit**

```bash
git add memorial-cli/memorial/storage.py memorial-cli/tests/test_storage.py
git commit -m "feat(cli): add SQLite storage layer"
```

---

### Task 3: Seed Data

**Files:**
- Create: `memorial-cli/memorial/seed.py`
- Test: `memorial-cli/tests/test_seed.py`

**Interfaces:**
- Consumes: `KnowledgeItem` from `memorial.models`
- Produces: `SEED_ITEMS: list[KnowledgeItem]` — all items ported from Android `SampleKnowledgeData.kt`

- [ ] **Step 1: Write failing seed tests**

```python
# memorial-cli/tests/test_seed.py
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
```

- [ ] **Step 2: Run tests — expect failure**

```bash
pytest tests/test_seed.py -v
```

Expected: `ModuleNotFoundError: No module named 'memorial.seed'`

- [ ] **Step 3: Implement `seed.py`**

Port every entry from `app/src/main/java/com/lyihub/archiveassistant/domain/SampleKnowledgeData.kt`. The mapping is:

| Kotlin field | Python field |
|---|---|
| `id` | `id` |
| `topicId` → `SixMinistry.OFFICIALS.id` etc. | `topic_id` = `"officials"` / `"treasury"` / `"rites"` / `"military"` / `"justice"` / `"works"` |
| `ContentType.WEB_ARTICLE` | `content_type = "web_article"` |
| `ContentType.DOCUMENT` | `content_type = "document"` |
| `ContentType.IMAGE_SCREENSHOT` | `content_type = "image_screenshot"` |
| `title` | `title` |
| `summary` | `summary` |
| `fullText` | `full_text` |
| `sourceUrl` | `source_url` (None when Kotlin is `null`) |
| `DocumentFormat.PDF` etc. | `document_format = "pdf"` / `"markdown"` / `"txt"` (None if no documentFormat) |
| `fileName` | `file_name` |
| `createdAtEpochMillis` | `created_at` |
| `imageResName` | drop (no images in CLI) |

```python
# memorial-cli/memorial/seed.py
from .models import KnowledgeItem

SEED_ITEMS: list[KnowledgeItem] = [
    KnowledgeItem(
        id="item-officials-blog-list",
        topic_id="officials",
        content_type="web_article",
        title="中文博客琅琊榜",
        summary="qianguyihao 维护的中文独立博客索引，适合作为作者和信息源人脉库入口。",
        full_text="中文博客琅琊榜收录持续更新、高质量、阅读体验良好的独立博客，可用于维护长期关注的作者和站点名单。",
        source_url="https://github.com/qianguyihao/blog-list",
        document_format=None, file_name=None, created_at=1_720_000_000_000,
    ),
    KnowledgeItem(
        id="item-officials-martinliu",
        topic_id="officials",
        content_type="web_article",
        title="Martin Liu 的 DevOps 博客",
        summary="DevOps China 创始人的个人博客，适合存为工程作者档案和长期订阅来源。",
        full_text="Martin Liu's Blog 包含 DevOps、云原生、Gateway API、Jenkins 替代方案等文章，可归档为特定博主来源。",
        source_url="https://martinliu.cn/",
        document_format=None, file_name=None, created_at=1_720_086_400_000,
    ),
    KnowledgeItem(
        id="item-officials-heibaimeng",
        topic_id="officials",
        content_type="web_article",
        title="黑白梦技术博客",
        summary="围绕 Agent、RAG、Transformers.js 和前端工程实践的技术博客作者源。",
        full_text="黑白梦博客发布 Agent 会话与记忆管理、RAG 检索增强生成、Transformers.js 本地化模型等系列文章。",
        source_url="https://heibaimeng.com/",
        document_format=None, file_name=None, created_at=1_720_172_800_000,
    ),
    KnowledgeItem(
        id="item-officials-lategege",
        topic_id="officials",
        content_type="web_article",
        title="lategege 的技术博客",
        summary="AI、安卓、后端和开发效率方向的个人技术博客，可作为博主 WEB_ARTICLE 档案。",
        full_text="lategege 的技术博客归档了 Docker 容器化、Linux 内核、WordPress 迁移 Hugo、私人音乐服务等实践文章。",
        source_url="https://lategege.com/",
        document_format=None, file_name=None, created_at=1_720_259_200_000,
    ),
    KnowledgeItem(
        id="item-officials-zellij-plugins",
        topic_id="officials",
        content_type="web_article",
        title="Zellij 插件作者生态",
        summary="Zellij 官方插件文档和社区插件入口，适合沉淀终端工具作者与维护者名录。",
        full_text="Zellij plugins 文档展示 Rust/WASM 插件接口、官方示例和社区扩展，可作为寻找独立开发者与终端工作流作者的入口。",
        source_url="https://zellij.dev/documentation/plugins",
        document_format=None, file_name=None, created_at=1_722_073_600_000,
    ),
    KnowledgeItem(
        id="item-officials-ghostty-config",
        topic_id="officials",
        content_type="web_article",
        title="Ghostty 配置参考",
        summary="Ghostty 官方配置参考可用于归档终端玩家、配置作者和高质量 dotfiles 来源。",
        full_text="Ghostty configuration reference 覆盖字体、主题、键位、窗口和平台差异，是收集终端配置作者与插件生态资料的基础链接。",
        source_url="https://ghostty.org/docs/config/reference",
        document_format=None, file_name=None, created_at=1_722_160_000_000,
    ),
    KnowledgeItem(
        id="item-officials-contact-card-screenshot",
        topic_id="officials",
        content_type="image_screenshot",
        title="展会供应商名片截图",
        summary="显示面板供应商联系人名片的本地 mock 截图，用于测试从商务名片提取姓名、职位、电话和微信。",
        full_text="截图模拟展会上互加微信后保存的供应商名片，包含公司、联系人、职位、手机号、微信和产品方向字段。",
        source_url=None, document_format=None, file_name="supplier-contact-card.png",
        created_at=1_722_246_400_000,
    ),
    KnowledgeItem(
        id="item-officials-team-roster",
        topic_id="officials",
        content_type="document",
        title="工作室成员分工备忘",
        summary="内部协作名录样例，记录成员职责、技能、排期偏好和对接边界。",
        full_text="本地 Markdown 夹具模拟工作室成员分工和兼职协作者技能档案，便于验证人脉/组织类文档归档。",
        source_url=None, document_format="markdown", file_name="studio-team-roster.md",
        created_at=1_722_332_800_000,
    ),
    KnowledgeItem(
        id="item-treasury-sspai-alipay",
        topic_id="treasury",
        content_type="web_article",
        title="自己分析支付宝账单",
        summary="少数派文章介绍导出支付宝 CSV 并构建账单分析网页，包含账单截图和字段说明。",
        full_text="文章从支付宝交易流水证明导出、CSV 字段结构、年度总览、分类分析、热力图和隐私缓存策略展开。",
        source_url="https://sspai.com/post/96151",
        document_format=None, file_name=None, created_at=1_720_345_600_000,
    ),
    KnowledgeItem(
        id="item-treasury-python-bill-report",
        topic_id="treasury",
        content_type="document",
        title="Python 合并微信与支付宝账单",
        summary="何俊杰的教程用 pandas 合并账单 CSV，并生成 Markdown 财务报告。",
        full_text="教程包含支付宝 skiprows、微信列名映射、金额清洗、收支分组统计和最终账单 Markdown 生成代码。",
        source_url=None, document_format="markdown", file_name="alipay-wechat-finance.md",
        created_at=1_720_432_000_000,
    ),
    KnowledgeItem(
        id="item-treasury-personal-finance",
        topic_id="treasury",
        content_type="web_article",
        title="我是如何统计个人财务状况的",
        summary="Justin Yan 分享统一账户、交易类型、转账排除和自动分类的个人财务统计方法。",
        full_text="文章把账户分为信用卡、活期、理财、股票等类别，并强调转账不能重复计入支出。",
        source_url="https://justinyan.me/post/4427",
        document_format=None, file_name=None, created_at=1_720_518_400_000,
    ),
    KnowledgeItem(
        id="item-treasury-bill-books",
        topic_id="treasury",
        content_type="document",
        title="Bill_books 自动账单统计",
        summary="开源项目 README 记录微信、支付宝账单下载、过滤规则和自动分类配置。",
        full_text="Do-er/Bill_books 支持批量微信与支付宝账单统计、重复订单去除、退款过滤、工资卡设置和 HTML 图形化视图。",
        source_url=None, document_format="markdown", file_name="Bill_books_README.md",
        created_at=1_720_604_800_000,
    ),
    KnowledgeItem(
        id="item-treasury-amd-board-guide",
        topic_id="treasury",
        content_type="web_article",
        title="AMD Ryzen 主板选购指南",
        summary="GamersNexus 的主板评测和选购内容，可作为高性能测试平台采买参考。",
        full_text="GamersNexus motherboard reviews 覆盖供电、BIOS、散热和平台兼容性，适合归档为硬核装备采买清单来源。",
        source_url="https://gamersnexus.net/cat/motherboards",
        document_format=None, file_name=None, created_at=1_722_419_200_000,
    ),
    KnowledgeItem(
        id="item-treasury-cloud-api-bill",
        topic_id="treasury",
        content_type="image_screenshot",
        title="云端大模型 API 月账单截图",
        summary="OpenAI、Gemini、Anthropic 多模型调用成本的本地 mock 截图。",
        full_text="截图模拟独立工作室月度模型 API 成本面板，包含 token、推理请求、缓存命中和供应商分摊字段。",
        source_url=None, document_format=None, file_name="cloud-api-bill.png",
        created_at=1_722_505_600_000,
    ),
    KnowledgeItem(
        id="item-treasury-quarterly-budget",
        topic_id="treasury",
        content_type="document",
        title="独立工作室季度预算",
        summary="本地 Markdown 预算表，覆盖云服务、设备租赁、内容制作和差旅支出。",
        full_text="预算夹具包含 CAPEX、OPEX、订阅续费、设备租赁合同摘要和风险预留，便于测试财务文档归档。",
        source_url=None, document_format="markdown", file_name="studio-quarterly-budget.md",
        created_at=1_722_592_000_000,
    ),
    KnowledgeItem(
        id="item-treasury-saas-renewal-register",
        topic_id="treasury",
        content_type="web_article",
        title="SaaS 续费管理清单方法",
        summary="Vendr 的 SaaS renewal checklist，适合记录订阅周期、负责人和续费窗口。",
        full_text="文章解释续费前的用量审计、合同条款、价格涨幅、谈判窗口和负责人协作，可作为资产维护样本。",
        source_url="https://www.vendr.com/blog/saas-renewal-checklist",
        document_format=None, file_name=None, created_at=1_722_678_400_000,
    ),
    KnowledgeItem(
        id="item-rites-d2l",
        topic_id="rites",
        content_type="document",
        title="动手学深度学习",
        summary="面向中文读者的深度学习教材，在线文档提供 PDF、Jupyter 和代码资源。",
        full_text="《动手学深度学习》包含线性网络、CNN、RNN、Transformer、优化算法和 NLP 等章节，适合作为长文档学习输入。",
        source_url=None, document_format="pdf", file_name="d2l-zh-pytorch.pdf",
        created_at=1_720_691_200_000,
    ),
    KnowledgeItem(
        id="item-rites-pumpkin-book",
        topic_id="rites",
        content_type="document",
        title="南瓜书：机器学习公式详解",
        summary="Datawhale 开源的西瓜书公式推导补充材料，适合作为 PDF 学习档案。",
        full_text="南瓜书围绕周志华《机器学习》的公式推导进行补充，提供 GitHub、PDF release、勘误和学习资源。",
        source_url=None, document_format="pdf", file_name="pumpkin-book.pdf",
        created_at=1_720_777_600_000,
    ),
    KnowledgeItem(
        id="item-rites-ruanyifeng-weekly",
        topic_id="rites",
        content_type="web_article",
        title="科技爱好者周刊",
        summary="阮一峰长期维护的技术与信息输入周刊，适合归档为高质量网页文章源。",
        full_text="科技爱好者周刊收集科技新闻、工具、文章和观点，可作为持续学习输入和信息筛选样本。",
        source_url="https://github.com/ruanyf/weekly",
        document_format=None, file_name=None, created_at=1_720_864_000_000,
    ),
    KnowledgeItem(
        id="item-rites-countries-note",
        topic_id="rites",
        content_type="web_article",
        title="《国家的常识》读书笔记",
        summary="思涯谷读书笔记，围绕比较政治、地理、文化和制度进行结构化整理。",
        full_text="笔记总结英国、法国、德国、日本、俄罗斯、印度等国家的历史、制度、政治文化和现实争论。",
        source_url="https://baohuiming.net/post/countries-and-concepts-politics-geography-culture-notes",
        document_format=None, file_name=None, created_at=1_720_950_400_000,
    ),
    KnowledgeItem(
        id="item-rites-nvidia-blackwell",
        topic_id="rites",
        content_type="document",
        title="NVIDIA Blackwell 架构白皮书",
        summary="Blackwell GPU 架构、第二代 Transformer Engine 和 NVLink 的技术白皮书摘要夹具。",
        full_text="本地 PDF 夹具记录 Blackwell 架构要点、FP4 推理、RAS、Confidential Computing 和多 GPU 互连信息。",
        source_url=None, document_format="pdf", file_name="nvidia-blackwell-architecture.pdf",
        created_at=1_722_764_800_000,
    ),
    KnowledgeItem(
        id="item-rites-apple-m-memory-bandwidth",
        topic_id="rites",
        content_type="web_article",
        title="Apple M 系列统一内存带宽解释",
        summary="AnandTech 对 Apple Silicon 内存带宽和 SoC 架构的技术分析。",
        full_text="文章分析 M 系列 SoC 的统一内存、带宽标称、缓存层级和图形/神经引擎共享资源，适合做硬件深读资料。",
        source_url="https://www.anandtech.com/show/16226/apple-silicon-m1-a14-deep-dive",
        document_format=None, file_name=None, created_at=1_722_851_200_000,
    ),
    KnowledgeItem(
        id="item-rites-moe-paper",
        topic_id="rites",
        content_type="document",
        title="Switch Transformer MoE 论文",
        summary="稀疏激活专家模型的经典论文摘要夹具，用于 MoE 深度研读归档。",
        full_text="本地 PDF 夹具总结 Switch Transformer 的 sparse expert routing、capacity factor、训练稳定性和参数规模扩展。",
        source_url=None, document_format="pdf", file_name="switch-transformer-moe.pdf",
        created_at=1_722_937_600_000,
    ),
    KnowledgeItem(
        id="item-rites-hdr-color-standard",
        topic_id="rites",
        content_type="document",
        title="10-bit HDR 与 5K120 色彩管理笔记",
        summary="高级色彩管理学习笔记，覆盖 10-bit、HDR、P3、BT.2020 和高刷新显示链路。",
        full_text="本地 Markdown 夹具用于归档显示标准、校色流程、光谱亮度计读数和内容制作交付规范。",
        source_url=None, document_format="markdown", file_name="hdr-color-management-notes.md",
        created_at=1_723_024_000_000,
    ),
    KnowledgeItem(
        id="item-military-open-health-agent",
        topic_id="military",
        content_type="web_article",
        title="Open Health Agent",
        summary="开源 AI 健康顾问 Agent，统一收集、保存并分析个人健康数据。",
        full_text="Open Health Agent 使用 Bun、TypeScript、SQLite、Drizzle、Hono 和 Vue，支持微信、QQ Bot 与 WebSocket 通道。",
        source_url="https://github.com/yaotutu/open-health-agent",
        document_format=None, file_name=None, created_at=1_721_036_800_000,
    ),
    KnowledgeItem(
        id="item-military-health-coach",
        topic_id="military",
        content_type="document",
        title="health-coach 开源健康教练",
        summary="开源 AI 健康教练技能，覆盖饮食照片分析、体检指标、训练和补剂建议。",
        full_text="H1an1/health-coach 提供 nutrition、medical-markers、exercise、supplements、medications 等 Markdown 知识库。",
        source_url=None, document_format="markdown", file_name="health-coach_README.md",
        created_at=1_721_123_200_000,
    ),
    KnowledgeItem(
        id="item-military-ai-health-vault",
        topic_id="military",
        content_type="document",
        title="AI + Obsidian 健康管理系统",
        summary="用模板、Prompt 和搭建指南为自己和家人建立私有化健康档案。",
        full_text="ai-health-vault 的 prompts 包含体检报告提取、药盒识别、趋势分析、就医准备、Apple Watch 数据分析等工作流。",
        source_url=None, document_format="markdown", file_name="ai-health-vault_README_CN.md",
        created_at=1_721_209_600_000,
    ),
    KnowledgeItem(
        id="item-military-personal-health-ai",
        topic_id="military",
        content_type="web_article",
        title="个人健康资料 AI 分析流程",
        summary="Wisely Chen 介绍用 AI、Apple 健康导出和图片资料整理健康数据的实际流程。",
        full_text="文章覆盖 Apple 健康 ZIP/XML 导出、健检报告图片抽取、Markdown 输出和本地运行隐私注意事项。",
        source_url="https://ai-coding.wiselychen.com/personal-health-data-ai-analysis-system/",
        document_format=None, file_name=None, created_at=1_721_296_000_000,
    ),
    KnowledgeItem(
        id="item-military-dify-docs",
        topic_id="military",
        content_type="web_article",
        title="Dify 应用编排指南",
        summary="Dify 官方文档中的工作流与 Agent 编排入口，适合效率工具库归档。",
        full_text="Dify docs 覆盖聊天助手、Agent、工作流、知识库、工具调用和部署配置，可作为生产力兵器库入口。",
        source_url="https://docs.dify.ai/",
        document_format=None, file_name=None, created_at=1_723_110_400_000,
    ),
    KnowledgeItem(
        id="item-military-ohmyopenagent",
        topic_id="military",
        content_type="web_article",
        title="OpenAgent 工具链集合",
        summary="OpenAgent 相关工具和模板入口，适合沉淀 CLI 与自动化工具链。",
        full_text="OpenAgent 工具链资料可用于整理提示词、命令行工具和多 Agent 协作配置，归档为效率工具库来源。",
        source_url="https://github.com/langchain-ai/open-agent-platform",
        document_format=None, file_name=None, created_at=1_723_196_800_000,
    ),
    KnowledgeItem(
        id="item-military-smartwatch-weekly",
        topic_id="military",
        content_type="image_screenshot",
        title="智能手表周度运动睡眠截图",
        summary="本地健康面板截图，展示睡眠、HRV、训练负荷和恢复状态。",
        full_text="截图模拟智能手表周报，用于测试个人健康和体能指标图片归档与摘要。",
        source_url=None, document_format=None, file_name="smartwatch-weekly-health.png",
        created_at=1_723_283_200_000,
    ),
    KnowledgeItem(
        id="item-military-zep-memory-notes",
        topic_id="military",
        content_type="document",
        title="Zep Cloud 长记忆 Prompt 调优",
        summary="战术自动化编排笔记，记录大模型长记忆图谱、检索窗口和提示词约束。",
        full_text="本地 Markdown 夹具整理 Zep Cloud memory、session、事实抽取、长期偏好和自动化工作流编排草图。",
        source_url=None, document_format="markdown", file_name="zep-memory-prompt-notes.md",
        created_at=1_723_369_600_000,
    ),
    KnowledgeItem(
        id="item-justice-anti-fraud-guide",
        topic_id="justice",
        content_type="web_article",
        title="国家反诈中心防骗指南",
        summary="公安部刑侦局反诈宣传入口，适合作为高权重规则和防坑指南样本。",
        full_text="国家反诈中心发布刷单返利、虚假投资理财、冒充客服、冒充公检法等诈骗类型的识别和防范提示。",
        source_url="https://www.mps.gov.cn/n2254098/n4904352/index.html",
        document_format=None, file_name=None, created_at=1_721_382_400_000,
    ),
    KnowledgeItem(
        id="item-justice-consumer-warning",
        topic_id="justice",
        content_type="web_article",
        title="中国消费者协会消费警示",
        summary="中消协消费提示和警示栏目，可归档为购物防坑和维权规则来源。",
        full_text="中国消费者协会发布商品服务消费提示、维权案例和风险警示，适合构建防坑指南主题。",
        source_url="https://www.cca.org.cn/xxgz/detail/30450.html",
        document_format=None, file_name=None, created_at=1_721_468_800_000,
    ),
    KnowledgeItem(
        id="item-justice-bill-filter-rules",
        topic_id="justice",
        content_type="document",
        title="账单过滤与无效数据规则",
        summary="Bill_books README 中的退款、交易关闭、0 元订单等过滤规则，适合作为稽核样本。",
        full_text="规则列出退款成功、交易关闭、还款成功、金额为 0 或 0.1、不记收支等低权重或应排除记录。",
        source_url=None, document_format="markdown", file_name="bill-filter-rules.md",
        created_at=1_721_555_200_000,
    ),
    KnowledgeItem(
        id="item-justice-sspai-bill-screenshots",
        topic_id="justice",
        content_type="image_screenshot",
        title="支付宝账单贴纸干扰截图",
        summary="少数派文章中的支付宝账单界面截图，用于标记低价值贴纸和界面噪声。",
        full_text="作者指出账单页面的日常贴纸待领取干扰了账单分析入口，可作为低质量但不删除内容的稽核样本。",
        source_url=None, document_format=None, file_name="alipay-sticker-noise.png",
        created_at=1_721_641_600_000,
    ),
    KnowledgeItem(
        id="item-justice-gb-headlamp-standard",
        topic_id="justice",
        content_type="document",
        title="GB 19152-2025 摩托车前照灯标准",
        summary="摩托车及轻便摩托车前照灯强制性标准摘要夹具，适合作为不可逾越法规样本。",
        full_text="本地 PDF 夹具记录 GB 19152-2025 的适用范围、光色、配光性能、试验方法和合规检查要点。",
        source_url=None, document_format="pdf", file_name="gb-19152-2025-headlamp.pdf",
        created_at=1_723_456_000_000,
    ),
    KnowledgeItem(
        id="item-justice-apache-license",
        topic_id="justice",
        content_type="web_article",
        title="Apache License 2.0 官方文本",
        summary="开源协议官方说明，用于归档授权、专利条款和 NOTICE 要求。",
        full_text="Apache License 2.0 包含版权授予、专利授权、再分发条件、商标限制和责任免责声明，是法律规则样本。",
        source_url="https://www.apache.org/licenses/LICENSE-2.0",
        document_format=None, file_name=None, created_at=1_723_542_400_000,
    ),
    KnowledgeItem(
        id="item-justice-ai-hackathon-rules",
        topic_id="justice",
        content_type="document",
        title="AI 黑客大乱斗赛制与裁判规则",
        summary="AWD 模式比赛规则夹具，包含违规判定、计分、封禁和 AI 裁判提示词约束。",
        full_text="本地 Markdown 夹具模拟 AI 安全竞赛规则、LLM Caster 裁判边界和申诉流程，用于刑部规则归档。",
        source_url=None, document_format="markdown", file_name="ai-hackathon-rules.md",
        created_at=1_723_628_800_000,
    ),
    KnowledgeItem(
        id="item-justice-low-confidence-quarantine",
        topic_id="justice",
        content_type="document",
        title="低置信碎片留校察看清单",
        summary="LocalLlmClassifier 低置信样本的隔离清单，定期复核或批量清空。",
        full_text="本地 Markdown 夹具记录标题党、重复链接、无上下文截图和分类置信度过低的碎片处理规则。",
        source_url=None, document_format="markdown", file_name="low-confidence-quarantine.md",
        created_at=1_723_715_200_000,
    ),
    KnowledgeItem(
        id="item-works-raspberry-pi",
        topic_id="works",
        content_type="web_article",
        title="树莓派玩法总结",
        summary="思涯谷的树莓派系统优化和功能配置教程，适合工程实操归档。",
        full_text="文章汇总安装系统、SSH、屏幕旋转、网络配置、软件安装和硬件控制等树莓派使用方法。",
        source_url="https://baohuiming.net/post/raspberry-pi",
        document_format=None, file_name=None, created_at=1_721_728_000_000,
    ),
    KnowledgeItem(
        id="item-works-openclaw-feishu",
        topic_id="works",
        content_type="web_article",
        title="树莓派部署 OpenClaw + 飞书机器人",
        summary="在树莓派 5 上部署 OpenClaw 汉化版并集成飞书机器人的实操教程。",
        full_text="教程覆盖 Arch Linux、OpenClaw 网关、飞书机器人集成和本地 AI 助手运行，适合项目实操主题。",
        source_url="https://baohuiming.net/post/arch-linux-openclaw-feishu-tutorial",
        document_format=None, file_name=None, created_at=1_721_814_400_000,
    ),
    KnowledgeItem(
        id="item-works-maomi-framework",
        topic_id="works",
        content_type="web_article",
        title="Maomi 框架事件总线教程",
        summary="痴者工良的 .NET 高级开发系列，讲解事件总线框架和源码实践。",
        full_text="文章结合作者博客、教程文档和 GitHub 源码，讨论事件总线在 DDD 模块解耦中的实现。",
        source_url="https://www.whuanle.cn/",
        document_format=None, file_name=None, created_at=1_721_900_800_000,
    ),
    KnowledgeItem(
        id="item-works-health-agent-repo",
        topic_id="works",
        content_type="document",
        title="小卡健康 Agent 仓库",
        summary="本地文件驱动的 AI 健康助手项目，包含规则、模板、知识库和脚本。",
        full_text="xiaoka-health-agent 的仓库结构包括 agent.md、SOUL.md、SKILL.md、config、templates、references、docs、fixtures 和 scripts。",
        source_url=None, document_format="markdown", file_name="xiaoka-health-agent_README.md",
        created_at=1_721_987_200_000,
    ),
    KnowledgeItem(
        id="item-works-vivo-fold-script",
        topic_id="works",
        content_type="document",
        title="Vivo X Fold 6 体验视频脚本",
        summary="内容创作工程夹具，包含折叠屏系统软实力体验、分镜和 B-roll 清单。",
        full_text="本地 Markdown 夹具模拟 OriginOS Fold 体验视频脚本，覆盖开场、系统动效、多任务、外屏内屏切换和素材需求。",
        source_url=None, document_format="markdown", file_name="vivo-x-fold-video-script.md",
        created_at=1_723_801_600_000,
    ),
    KnowledgeItem(
        id="item-works-docker-controlled-env",
        topic_id="works",
        content_type="web_article",
        title="Docker Compose 官方教程",
        summary="Docker 官方 Compose 文档，适合归档本地受控环境搭建步骤。",
        full_text="Docker Compose docs 覆盖 compose.yaml、services、volumes、networks、profiles 和多容器环境复现，是工程搭建样本。",
        source_url="https://docs.docker.com/compose/",
        document_format=None, file_name=None, created_at=1_723_888_000_000,
    ),
    KnowledgeItem(
        id="item-works-opencode-github",
        topic_id="works",
        content_type="web_article",
        title="OpenCode 本地运行仓库",
        summary="OpenCode GitHub 仓库，适合作为本地编码 Agent 环境搭建资料。",
        full_text="OpenCode 仓库记录安装、运行、配置和开发 Agent 的入口，可归档为本地部署与环境搭建样本。",
        source_url="https://github.com/sst/opencode",
        document_format=None, file_name=None, created_at=1_723_974_400_000,
    ),
    KnowledgeItem(
        id="item-works-yolo-mahjong",
        topic_id="works",
        content_type="web_article",
        title="YOLOv8 自定义数据集训练文档",
        summary="Ultralytics 官方训练文档，可用于麻将牌识别、标注和推理流程归档。",
        full_text="Ultralytics train mode 文档说明数据集 YAML、模型选择、训练参数、验证和导出，适合 DIY 视觉项目。",
        source_url="https://docs.ultralytics.com/modes/train/",
        document_format=None, file_name=None, created_at=1_724_060_800_000,
    ),
]
```

- [ ] **Step 4: Run seed tests — expect pass**

```bash
pytest tests/test_seed.py -v
```

Expected: 6 tests PASSED

- [ ] **Step 5: Commit**

```bash
git add memorial-cli/memorial/seed.py memorial-cli/tests/test_seed.py
git commit -m "feat(cli): add seed data ported from Android SampleKnowledgeData"
```

---

### Task 4: Textual TUI App

**Files:**
- Create: `memorial-cli/memorial/__main__.py`
- Create: `memorial-cli/memorial/app.py`

**Interfaces:**
- Consumes: all of `memorial.models`, `memorial.storage`, `memorial.seed`
- Produces: runnable `memorial` command and `python -m memorial`

No automated tests for the TUI — verify manually per the test script at the end of this task.

- [ ] **Step 1: Create `__main__.py`**

```python
# memorial-cli/memorial/__main__.py
from .storage import init_db, is_empty, insert_item
from .seed import SEED_ITEMS
from .app import MemorialApp


def main() -> None:
    init_db()
    if is_empty():
        for item in SEED_ITEMS:
            insert_item(item)
    app = MemorialApp()
    app.run()


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Create `app.py`**

```python
# memorial-cli/memorial/app.py
import uuid
import time
import webbrowser
from datetime import datetime
from typing import Optional

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import (
    Button,
    Footer,
    Header,
    Input,
    Label,
    ListItem,
    ListView,
    Select,
    Static,
    TextArea,
)

from .models import KnowledgeItem, SixMinistry, CONTENT_TYPE_LABELS
from .storage import (
    delete_item,
    get_items_by_ministry,
    insert_item,
    search_items,
    update_item,
)


# ── Helpers ──────────────────────────────────────────────────────────────────

def _fmt_date(epoch_ms: int) -> str:
    return datetime.fromtimestamp(epoch_ms / 1000).strftime("%Y-%m-%d")


def _ct_badge(content_type: str) -> str:
    return CONTENT_TYPE_LABELS.get(content_type, content_type)


# ── Delete confirmation modal ─────────────────────────────────────────────────

class DeleteConfirmScreen(ModalScreen[bool]):
    CSS = """
    DeleteConfirmScreen {
        align: center middle;
    }
    #dialog {
        width: 50;
        height: 9;
        border: solid $warning;
        background: $surface;
        padding: 1 2;
    }
    #dialog Label { margin-bottom: 1; }
    #buttons { layout: horizontal; height: 3; align: center middle; }
    #buttons Button { margin: 0 1; }
    """

    def __init__(self, title: str) -> None:
        super().__init__()
        self._title = title

    def compose(self) -> ComposeResult:
        with Vertical(id="dialog"):
            yield Label(f"删除「{self._title}」？此操作不可撤销。")
            with Horizontal(id="buttons"):
                yield Button("确认删除", variant="error", id="confirm")
                yield Button("取消", id="cancel")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss(event.button.id == "confirm")


# ── Item form modal (add / edit) ──────────────────────────────────────────────

class ItemFormScreen(ModalScreen[Optional[KnowledgeItem]]):
    CSS = """
    ItemFormScreen {
        align: center middle;
    }
    #form {
        width: 80;
        height: 36;
        border: solid $accent;
        background: $surface;
        padding: 1 2;
    }
    #form Label { margin-top: 1; }
    #form Input, #form Select, #form TextArea { margin-bottom: 0; }
    #buttons { layout: horizontal; height: 3; align: right middle; margin-top: 1; }
    #buttons Button { margin-left: 1; }
    """

    MINISTRY_OPTIONS = [(m.label, m.ministry_id) for m in SixMinistry]
    CT_OPTIONS = [
        ("网页文章", "web_article"),
        ("文档", "document"),
        ("图像截图", "image_screenshot"),
    ]

    def __init__(self, item: Optional[KnowledgeItem] = None) -> None:
        super().__init__()
        self._item = item

    def compose(self) -> ComposeResult:
        item = self._item
        with Vertical(id="form"):
            yield Label("标题 *")
            yield Input(value=item.title if item else "", placeholder="条目标题", id="title")
            yield Label("所属部门 *")
            yield Select(
                self.MINISTRY_OPTIONS,
                value=item.topic_id if item else "rites",
                id="topic_id",
            )
            yield Label("内容类型 *")
            yield Select(
                self.CT_OPTIONS,
                value=item.content_type if item else "web_article",
                id="content_type",
            )
            yield Label("摘要 *")
            yield Input(value=item.summary if item else "", placeholder="一句话摘要", id="summary")
            yield Label("来源 URL")
            yield Input(
                value=item.source_url or "" if item else "",
                placeholder="https://…（可留空）",
                id="source_url",
            )
            yield Label("正文")
            yield TextArea(item.full_text if item else "", id="full_text")
            with Horizontal(id="buttons"):
                yield Button("保存", variant="primary", id="save")
                yield Button("取消", id="cancel")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "cancel":
            self.dismiss(None)
            return

        title = self.query_one("#title", Input).value.strip()
        summary = self.query_one("#summary", Input).value.strip()
        if not title or not summary:
            self.notify("标题和摘要不能为空", severity="error")
            return

        topic_id = str(self.query_one("#topic_id", Select).value)
        content_type = str(self.query_one("#content_type", Select).value)
        source_url_raw = self.query_one("#source_url", Input).value.strip()
        full_text = self.query_one("#full_text", TextArea).text

        existing = self._item
        new_item = KnowledgeItem(
            id=existing.id if existing else str(uuid.uuid4()),
            topic_id=topic_id,
            content_type=content_type,
            title=title,
            summary=summary,
            full_text=full_text,
            source_url=source_url_raw or None,
            document_format=None,
            file_name=None,
            created_at=existing.created_at if existing else int(time.time() * 1000),
        )
        self.dismiss(new_item)


# ── Reader screen (full-screen immersive view) ────────────────────────────────

class ReaderScreen(ModalScreen[None]):
    CSS = """
    ReaderScreen {
        align: center middle;
    }
    #reader {
        width: 90%;
        height: 90%;
        border: solid $accent;
        background: $surface;
        padding: 1 3;
    }
    #reader #reader-title { text-style: bold; margin-bottom: 1; }
    #reader #reader-meta { color: $text-muted; margin-bottom: 1; }
    #reader #reader-summary { text-style: italic; margin-bottom: 1; }
    #reader #reader-body { margin-top: 1; }
    """
    BINDINGS = [Binding("escape,q", "dismiss", "返回")]

    def __init__(self, item: KnowledgeItem) -> None:
        super().__init__()
        self._item = item

    def compose(self) -> ComposeResult:
        item = self._item
        ministry = SixMinistry.by_id(item.topic_id)
        label = ministry.label if ministry else item.topic_id
        ct = _ct_badge(item.content_type)
        date = _fmt_date(item.created_at)

        with VerticalScroll(id="reader"):
            yield Static(item.title, id="reader-title")
            yield Static(f"{label}  ·  {ct}  ·  {date}", id="reader-meta")
            yield Static(item.summary, id="reader-summary")
            yield Static("─" * 40)
            yield Static(item.full_text or "（无正文）", id="reader-body")
            if item.source_url:
                yield Static(f"\n来源：{item.source_url}", id="reader-url")

    def action_dismiss(self) -> None:  # type: ignore[override]
        self.dismiss(None)


# ── Main app ──────────────────────────────────────────────────────────────────

class MemorialApp(App[None]):
    TITLE = "聚合拾遗"
    CSS = """
    #main {
        height: 1fr;
    }
    #ministry-list {
        width: 14;
        border-right: solid $primary-muted;
    }
    #item-panel {
        width: 1fr;
        border-right: solid $primary-muted;
    }
    #item-list {
        height: 1fr;
    }
    #search-input {
        dock: top;
        height: 3;
        display: none;
    }
    #search-input.visible {
        display: block;
    }
    #detail-pane {
        width: 2fr;
        padding: 1 2;
    }
    #detail-title { text-style: bold; margin-bottom: 1; }
    #detail-meta { color: $text-muted; margin-bottom: 1; }
    #detail-summary { text-style: italic; margin-bottom: 1; }
    #detail-divider { margin-bottom: 1; }
    #detail-url { color: $text-muted; margin-top: 1; }
    """
    BINDINGS = [
        Binding("a", "add_item", "新增"),
        Binding("e", "edit_item", "编辑"),
        Binding("d", "delete_item", "删除"),
        Binding("slash", "toggle_search", "搜索"),
        Binding("escape", "clear_search", "清除搜索", show=False),
        Binding("o", "open_url", "打开来源"),
        Binding("q", "quit", "退出"),
    ]

    def __init__(self) -> None:
        super().__init__()
        self._current_ministry: SixMinistry = SixMinistry.OFFICIALS
        self._current_item: Optional[KnowledgeItem] = None
        self._items: list[KnowledgeItem] = []
        self._search_active: bool = False

    # ── Compose ───────────────────────────────────────────────────────────────

    def compose(self) -> ComposeResult:
        yield Header(show_clock=False)
        with Horizontal(id="main"):
            yield ListView(id="ministry-list")
            with Vertical(id="item-panel"):
                yield Input(placeholder="输入关键词搜索…", id="search-input")
                yield ListView(id="item-list")
            with VerticalScroll(id="detail-pane"):
                yield Static("请在左侧选择部门和条目", id="detail-placeholder")
        yield Footer()

    def on_mount(self) -> None:
        self._populate_ministry_list()
        self._populate_item_list()
        # Select first ministry
        ml = self.query_one("#ministry-list", ListView)
        if ml._nodes:  # type: ignore[attr-defined]
            ml.index = 0

    # ── Ministry panel ────────────────────────────────────────────────────────

    def _populate_ministry_list(self) -> None:
        ml = self.query_one("#ministry-list", ListView)
        ml.clear()
        for m in SixMinistry:
            ml.append(ListItem(Label(m.label), id=f"m-{m.ministry_id}"))

    def on_list_view_highlighted(self, event: ListView.Highlighted) -> None:
        if event.list_view.id == "ministry-list" and event.item is not None:
            raw_id = event.item.id or ""
            if raw_id.startswith("m-"):
                ministry_id = raw_id[2:]
                m = SixMinistry.by_id(ministry_id)
                if m and m != self._current_ministry:
                    self._current_ministry = m
                    self._search_active = False
                    si = self.query_one("#search-input", Input)
                    si.value = ""
                    si.remove_class("visible")
                    self._populate_item_list()
        elif event.list_view.id == "item-list" and event.item is not None:
            raw_id = event.item.id or ""
            if raw_id.startswith("i-"):
                item_id = raw_id[2:]
                self._current_item = next(
                    (i for i in self._items if i.id == item_id), None
                )
                self._refresh_detail()

    def on_list_view_selected(self, event: ListView.Selected) -> None:
        if event.list_view.id == "item-list" and self._current_item is not None:
            self.push_screen(ReaderScreen(self._current_item))

    # ── Item list ─────────────────────────────────────────────────────────────

    def _populate_item_list(self, items: Optional[list[KnowledgeItem]] = None) -> None:
        if items is None:
            items = get_items_by_ministry(self._current_ministry.ministry_id)
        self._items = items
        il = self.query_one("#item-list", ListView)
        il.clear()
        for item in items:
            badge = _ct_badge(item.content_type)
            il.append(ListItem(Label(f"{item.title}  [{badge}]"), id=f"i-{item.id}"))
        self._current_item = items[0] if items else None
        self._refresh_detail()

    # ── Detail pane ───────────────────────────────────────────────────────────

    def _refresh_detail(self) -> None:
        pane = self.query_one("#detail-pane", VerticalScroll)
        pane.remove_children()
        item = self._current_item
        if item is None:
            pane.mount(Static("（此部门暂无条目）"))
            return
        ministry = SixMinistry.by_id(item.topic_id)
        label = ministry.label if ministry else item.topic_id
        ct = _ct_badge(item.content_type)
        date = _fmt_date(item.created_at)
        pane.mount(
            Static(item.title, id="detail-title"),
            Static(f"{label}  ·  {ct}  ·  {date}", id="detail-meta"),
            Static(item.summary, id="detail-summary"),
            Static("─" * 40, id="detail-divider"),
            Static(item.full_text or "（无正文）", id="detail-body"),
        )
        if item.source_url:
            pane.mount(Static(f"\n来源：{item.source_url}", id="detail-url"))

    # ── Actions ───────────────────────────────────────────────────────────────

    def action_add_item(self) -> None:
        def _on_result(result: Optional[KnowledgeItem]) -> None:
            if result is not None:
                insert_item(result)
                if result.topic_id == self._current_ministry.ministry_id:
                    self._populate_item_list()

        self.push_screen(ItemFormScreen(), _on_result)

    def action_edit_item(self) -> None:
        if self._current_item is None:
            self.notify("没有选中的条目", severity="warning")
            return

        item = self._current_item

        def _on_result(result: Optional[KnowledgeItem]) -> None:
            if result is not None:
                update_item(result)
                self._populate_item_list()

        self.push_screen(ItemFormScreen(item), _on_result)

    def action_delete_item(self) -> None:
        if self._current_item is None:
            self.notify("没有选中的条目", severity="warning")
            return

        item = self._current_item

        def _on_confirmed(confirmed: bool) -> None:
            if confirmed:
                delete_item(item.id)
                self._populate_item_list()
                self.notify(f"已删除「{item.title}」")

        self.push_screen(DeleteConfirmScreen(item.title), _on_confirmed)

    def action_open_url(self) -> None:
        if self._current_item is None or not self._current_item.source_url:
            self.notify("此条目无来源链接", severity="warning")
            return
        webbrowser.open(self._current_item.source_url)

    def action_toggle_search(self) -> None:
        si = self.query_one("#search-input", Input)
        if self._search_active:
            self._search_active = False
            si.value = ""
            si.remove_class("visible")
            self._populate_item_list()
        else:
            self._search_active = True
            si.add_class("visible")
            si.focus()

    def action_clear_search(self) -> None:
        if self._search_active:
            self.action_toggle_search()

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id == "search-input":
            q = event.value.strip()
            if q:
                self._populate_item_list(search_items(q))
            else:
                self._populate_item_list()

    def action_quit(self) -> None:
        self.exit()
```

- [ ] **Step 3: Run the app — manual smoke test**

```bash
cd memorial-cli
pip install -e .
memorial
```

Expected: Full-screen TUI opens. Verify:

1. **Ministry panel** — six entries visible (吏·名籍 … 工·营造)
2. **Item list** — items for 吏·名籍 shown after launch
3. **Detail pane** — detail of first item shown
4. **Navigate** — `↑ ↓` moves through items, detail updates live
5. **Ministry switch** — `← →` or `Tab` switches ministry, list updates
6. **Enter** — opens full-screen reader for current item, `q`/`Esc` returns
7. **Add** — press `a`, fill form, press 保存, new item appears in list
8. **Edit** — press `e`, update title, save, item list reflects change
9. **Delete** — press `d`, confirm, item removed
10. **Search** — press `/`, type "深度", list filters to matching items; press `/` again to clear
11. **Open URL** — select item with source_url, press `o`, browser opens
12. **Quit** — press `q` from main view, app exits cleanly

- [ ] **Step 4: Commit**

```bash
git add memorial-cli/memorial/__main__.py memorial-cli/memorial/app.py
git commit -m "feat(cli): add Textual TUI — three-panel memorial browser"
```

---

## Self-Review

**Spec coverage:**

| Spec requirement | Task |
|---|---|
| Python + Textual TUI | Task 4 |
| Three-panel layout (ministry / list / detail) | Task 4 |
| Six-ministry navigation | Tasks 1 + 4 |
| Browse / read items | Task 4 |
| Add / edit / delete items | Task 4 |
| Search | Task 4 |
| Open source URL in browser | Task 4 |
| SQLite at `~/.memorial/data.db` | Task 2 |
| Seed from Android sample data | Task 3 |
| `memorial` command + `python -m memorial` | Tasks 1 + 4 |
| Full-screen immersive reader (Enter) | Task 4 (`ReaderScreen`) |

**Placeholder scan:** No TBDs, no "similar to" references, no incomplete steps.

**Type consistency:** All tasks use `KnowledgeItem`, `SixMinistry`, `CONTENT_TYPE_LABELS` as defined in Task 1. Storage functions in Task 4 match signatures defined in Task 2. `_db_path` is patched correctly in tests.
