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

from .models import KnowledgeItem, PendingItem, SixMinistry, CONTENT_TYPE_LABELS
from .pending_storage import count_pending, delete_pending_item, get_pending_items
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
                Select.NULL if self._force_blank_topic
                else (item.topic_id if item else "rites")
            )
            yield Select(
                self.MINISTRY_OPTIONS,
                value=topic_default,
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

        topic_id_val = self.query_one("#topic_id", Select).value
        if topic_id_val is Select.NULL:
            self.notify("请选择部门", severity="error")
            return
        topic_id = str(topic_id_val)

        content_type_val = self.query_one("#content_type", Select).value
        if content_type_val is Select.NULL:
            self.notify("请选择内容类型", severity="error")
            return
        content_type = str(content_type_val)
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
    .detail-title { text-style: bold; margin-bottom: 1; }
    .detail-meta { color: $text-muted; margin-bottom: 1; }
    .detail-summary { text-style: italic; margin-bottom: 1; }
    .detail-divider { margin-bottom: 1; }
    .detail-reason { color: $text-muted; margin-bottom: 1; }
    .detail-url { color: $text-muted; margin-top: 1; }
    """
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

    def __init__(self) -> None:
        super().__init__()
        self._current_ministry: SixMinistry = SixMinistry.OFFICIALS
        self._current_item: Optional[KnowledgeItem] = None
        self._items: list[KnowledgeItem] = []
        self._search_active: bool = False
        self._viewing_pending: bool = False
        self._pending_items: list[PendingItem] = []
        self._current_pending_item: Optional[PendingItem] = None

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
        if len(ml) > 0:
            ml.index = 0

    # ── Ministry panel ────────────────────────────────────────────────────────

    def _populate_ministry_list(self) -> None:
        ml = self.query_one("#ministry-list", ListView)
        ml.clear()
        for m in SixMinistry:
            ml.append(ListItem(Label(m.label), id=f"m-{m.ministry_id}"))
        ml.append(ListItem(Label(f"门下待批 ({count_pending()})"), id="pending"))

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

    def on_list_view_selected(self, event: ListView.Selected) -> None:
        if self._viewing_pending:
            return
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
            il.append(ListItem(Label(f"{item.title}  [{badge}]")))
        self._current_item = items[0] if items else None
        if items:
            il.index = 0
        self._refresh_detail()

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

    # ── Detail pane ───────────────────────────────────────────────────────────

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

    # ── Actions ───────────────────────────────────────────────────────────────

    def action_add_item(self) -> None:
        if self._viewing_pending:
            self.notify("门下待批列表不支持新增，请先切换到六部", severity="warning")
            return

        def _on_result(result: Optional[KnowledgeItem]) -> None:
            if result is not None:
                insert_item(result)
                if result.topic_id == self._current_ministry.ministry_id:
                    self.action_clear_search()
                    self._populate_item_list()

        self.push_screen(ItemFormScreen(), _on_result)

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

    def action_delete_item(self) -> None:
        if self._viewing_pending:
            self.notify("待批奏章请用 [n] 驳回", severity="warning")
            return
        if self._current_item is None:
            self.notify("没有选中的条目", severity="warning")
            return

        item = self._current_item

        def _on_confirmed(confirmed: bool) -> None:
            if confirmed:
                delete_item(item.id)
                self.action_clear_search()
                self._populate_item_list()
                self.notify(f"已删除「{item.title}」")

        self.push_screen(DeleteConfirmScreen(item.title), _on_confirmed)

    def action_open_url(self) -> None:
        if self._viewing_pending:
            url = self._current_pending_item.source_url if self._current_pending_item else None
        else:
            url = self._current_item.source_url if self._current_item else None
        if not url:
            self.notify("此条目无来源链接", severity="warning")
            return
        webbrowser.open(url)

    def action_toggle_search(self) -> None:
        if self._viewing_pending:
            return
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
