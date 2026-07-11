# 聚合拾遗 macOS CLI 设计文档

**日期**：2026-07-11  
**负责人**：Junru Wang

---

## 背景与目标

将「聚合拾遗」从 Android 应用改造为运行在 macOS 上的命令行工具，目标是支持每天在终端浏览和阅读六部归档知识条目（奏章）。Android 端不再维护。

---

## 架构概述

三层结构：

- **数据层**：本地 SQLite 文件（`~/.memorial/data.db`），单张 `knowledge_items` 表存储所有条目。
- **业务层**：Python 数据模型，镜像 Android 端的 `KnowledgeItem` 和 `SixMinistry`。
- **界面层**：基于 Textual 构建全屏三栏 TUI。

首次启动自动从内置种子数据导入 Android App 的 `SampleKnowledgeData` 示例条目，确保开箱即有内容。

---

## TUI 布局

```
┌── 聚合拾遗 ─────────────────────────────────────────────────┐
│  吏·名籍  | 户·府库 | 礼·典章 | 兵·行令 | 刑·稽核 | 工·营造  │
├────────────┬──────────────────────┬──────────────────────────┤
│            │ » 动手学深度学习 PDF  │ 礼·典章                   │
│  礼·典章   │   科技爱好者周刊 网页 │ 动手学深度学习              │
│            │   Apple M 内存带宽    │                           │
│            │   Switch MoE 论文     │ 面向中文读者的深度学习教    │
│            │   南瓜书 PDF          │ 材，在线文档提供 PDF、      │
│            │                      │ Jupyter 和代码资源……       │
│            │                      │                           │
│            │                      │ 来源：PDF文档              │
│            │                      │ 创建：2024-07-11           │
└────────────┴──────────────────────┴──────────────────────────┘
  [a]新增  [e]编辑  [d]删除  [/]搜索  [o]打开来源  [q]退出
```

**三栏布局**：
- **左栏**（固定宽 ~12字符）：六部列表，方向键或点击切换
- **中栏**（~30%宽）：当前部门的条目列表，显示标题和内容类型徽章
- **右栏**（~55%宽）：当前条目的详情预览（摘要 + 全文）

---

## 交互与快捷键

| 按键 | 动作 |
|------|------|
| `← →` / `Tab` | 切换六部 |
| `↑ ↓` | 在条目列表中移动 |
| `Enter` | 进入沉浸式全屏阅读模式 |
| `Esc` | 从阅读模式返回三栏视图 |
| `a` | 新增条目（弹出表单） |
| `e` | 编辑当前条目 |
| `d` | 删除当前条目（确认对话框） |
| `/` | 搜索过滤当前部门条目 |
| `o` | 用默认浏览器打开来源 URL |
| `q` | 退出 |

---

## 数据模型

```python
@dataclass
class KnowledgeItem:
    id: str
    topic_id: str          # 六部 ID：officials/treasury/rites/military/justice/works
    content_type: str      # web_article / document / image_screenshot
    title: str
    summary: str
    full_text: str
    source_url: str | None
    document_format: str | None   # pdf / markdown / txt / docx
    file_name: str | None
    created_at: int        # Unix 时间戳（毫秒）

class SixMinistry(Enum):
    OFFICIALS = ("officials", "吏·名籍")
    TREASURY  = ("treasury",  "户·府库")
    RITES     = ("rites",     "礼·典章")
    MILITARY  = ("military",  "兵·行令")
    JUSTICE   = ("justice",   "刑·稽核")
    WORKS     = ("works",     "工·营造")
```

---

## 项目结构

```
memorial-cli/
├── pyproject.toml          # 依赖：textual>=0.80, click
├── memorial/
│   ├── __init__.py
│   ├── main.py             # 入口（python -m memorial 或 memorial 命令）
│   ├── models.py           # KnowledgeItem, SixMinistry
│   ├── storage.py          # SQLite CRUD；首次运行自动建表并导入种子
│   ├── seed.py             # 示例数据（从 Android SampleKnowledgeData 移植）
│   └── app.py              # Textual App：MinistryPanel + ItemList + DetailPane
```

---

## 存储细节

- 文件路径：`~/.memorial/data.db`（首次运行自动创建）
- 表结构：单张 `knowledge_items` 表，列与 `KnowledgeItem` 字段一一对应
- 首次运行判断：检测表是否为空，为空则执行种子导入

---

## 错误处理

- 数据库文件无法创建（权限问题）：打印友好错误信息并退出
- 来源 URL 为空时，`o` 快捷键提示「此条目无来源链接」
- 删除操作始终弹出确认对话框，防止误操作

---

## 安装方式

```bash
cd memorial-cli
pip install -e .
memorial    # 启动 TUI
```

或直接 `python -m memorial`。

---

## 范围说明

本期**不包含**：
- AI 智能归纳/分类（后续迭代）
- 从 Android DataStore 迁移数据
- 云同步

---

## 后续迭代方向

1. AI 归纳：调用 OpenAI-compatible API 自动填写摘要和分类
2. 导入：从 URL 抓取网页内容，自动提取标题和正文
3. 导出：将条目导出为 Markdown 或 JSON
