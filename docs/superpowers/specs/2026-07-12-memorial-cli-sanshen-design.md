# 聚合拾遗 CLI 三省自动化设计文档

**日期**：2026-07-12
**负责人**：Junru Wang
**前置依赖**：`docs/superpowers/specs/2026-07-11-memorial-cli-design.md`（已实现，三栏 TUI + SQLite 存储）

---

## 背景与目标

现有 memorial-cli 只能"手动喂料"：用户复制一段内容，AI 分类归档。这与"皇帝批阅奏章"的核心体验矛盾——皇帝不该自己上街抄邸报。

本设计补上历史上"三省"的完整链路，让奏章自动出现在案头：

- **中书省**：从 RSS 订阅源自动拾取原始信息，AI 加工成奏章雏形
- **门下省**：AI 加工结果进入待批队列，人工审核（准奏/驳回/编辑后准奏）
- **尚书省**：批准后正式归入六部（即现有的 `knowledge_items` 表，无需改动）

不做的事（明确排除）：
- 不做"关联已有收藏"的推荐（Android 端遗留的 `existingItems` 死参数所指向的功能）——投入产出比低，留待以后数据量上来再做
- 不做 `memorial feed add` 等订阅源管理命令——直接编辑配置文件足够
- 不做通知中心/系统通知——用户已表示这不是当前重点，门下待批数量在 TUI 左侧栏气泡显示即可

---

## 架构：三省 → 系统组件映射

| 省 | 职责 | 对应实现 |
|---|------|---------|
| 中书省 | 拾取原始信息，起草奏章雏形 | RSS 抓取 + AI 加工（分类/摘要/值得一看判断） |
| 门下省 | 审核把关，筛选留存 | `pending_items` 表 + TUI 待批面板（y/n/e） |
| 尚书省 | 批准后正式执行归档 | 现有 `knowledge_items` 表和六部分类（不改动） |

系统分两个入口：

- `memorial`：交互式 TUI（现有），新增"门下待批"面板
- `memorial fetch`：无交互后台命令，跑一遍中书省流水线（抓取→AI 加工→写入待批库），跑完退出

`memorial fetch` 由 macOS launchd 每天定时自动运行，用户无需手动触发；打开 `memorial` 时门下待批队列已有当日新内容。launchd plist 配置和安装脚本超出当前迭代范围，由用户自行配置或后续迭代补充。

---

## 数据层

新增两张表，独立于现有 `storage.py` 管理的 `knowledge_items` 表，避免改动已实现的存储接口。

### `pending_items`（门下省待批库）

| 字段 | 类型 | 说明 |
|------|------|------|
| `id` | TEXT PRIMARY KEY | UUID |
| `source_feed_name` | TEXT | 来源订阅源名称 |
| `source_url` | TEXT | RSS 条目原始链接 |
| `suggested_topic_id` | TEXT NULLABLE | AI 建议的六部分类；`NULL` 表示待失败态/待人工指定（见下） |
| `title` | TEXT | AI 生成标题，或失败态下的 RSS 原始标题 |
| `summary` | TEXT | AI 生成摘要，或失败态下留空 |
| `full_text` | TEXT | RSS 原始正文/描述 |
| `classification_reason` | TEXT | AI 归类理由（一句话），失败态为空 |
| `worth_reading_reason` | TEXT | AI 判断值得一看的理由，失败态为空 |
| `ai_status` | TEXT | `ok` / `failed` |
| `fetched_at` | INTEGER | 抓取时间，epoch 毫秒 |

批准（`y`）：按 `suggested_topic_id`（或编辑后指定的 topic_id）在 `knowledge_items` 插入一条新记录，然后从 `pending_items` 删除该行。若 `suggested_topic_id` 为 `NULL` 或不是合法的六部 ID（校验方式与现有 `SixMinistry.by_id()` 一致），`y` 直接拒绝执行并提示"请先编辑指定部门"，引导用户改用 `e`。
驳回（`n`）：直接从 `pending_items` 删除。
编辑后准奏（`e`）：复用现有 `ItemFormScreen`，预填 AI 生成内容，保存后同上执行"插入 knowledge_items + 删除 pending_items"。

### `seen_feed_entries`（去重台账）

| 字段 | 类型 | 说明 |
|------|------|------|
| `feed_url` | TEXT | 订阅源地址 |
| `entry_link` | TEXT | RSS 条目链接（去重键） |
| `first_seen_at` | INTEGER | 首次抓到的时间，epoch 毫秒 |

`(feed_url, entry_link)` 联合主键。这张表永久保留，不随 `pending_items` 的批准/驳回而变化——`worth_reading=false` 被过滤掉的条目、批准入库的条目、驳回丢弃的条目、AI 加工失败的条目，其链接都记录在此，保证同一条 RSS 内容不会被重复抓取和重复判断。**这意味着 AI 加工失败的条目不会在下次 `memorial fetch` 时自动重试**——用户需要在门下待批队列里手动编辑（`e`）或驳回（`n`）处理，系统不做自动重试机制。

---

## AI 连接与配置

移植 Android 端 `RemoteApiSmartSummarizer` 的请求逻辑。

**配置文件**：`~/.memorial/ai_config.toml`，若不存在则在 `memorial fetch` 首次运行时生成模板并提示用户填写：

```toml
engine_type = "openai_compatible"   # openai_compatible / anthropic / gemini
base_url = "https://api.openai.com/v1"
model_name = "gpt-4o-mini"
api_key = ""
```

**端点与认证**（与 Android 端一致）：

| engine_type | Endpoint | 认证方式 |
|---|---|---|
| `openai_compatible` | `{base_url}/chat/completions` | `Authorization: Bearer {key}` |
| `anthropic` | `{base_url}/messages` | `x-api-key: {key}` + `anthropic-version: 2023-06-01` |
| `gemini` | `{base_url}/models/{model}:generateContent?key={key}` | URL 参数 |

**Prompt** 要求模型返回严格 JSON：

```json
{
  "topic_id": "六部ID",
  "title": "标题",
  "summary": "摘要",
  "classification_reason": "归类理由（一句话）",
  "worth_reading": true,
  "worth_reading_reason": "值得一看的理由（一句话）"
}
```

`worth_reading` 是相对于原方案新增的判断：过滤标题党、广告、与用户长期关注方向无关的内容，避免待批队列被垃圾信息淹没。这是本设计相对 Android 端原型的唯一功能扩展，其余字段结构与原 Prompt 保持一致。

`ai_client.py` 解析返回的 JSON 后，用现有 `SixMinistry.by_id()` 校验 `topic_id` 是否合法。若模型幻觉出一个不存在的六部 ID，按 AI 失败态处理（`ai_status="failed"`，`suggested_topic_id` 存 `NULL`），不信任模型的分类结果。

**HTTP 实现**：Python 标准库 `urllib.request`，不引入 `httpx`/`requests` 等第三方依赖，呼应 Android 端用 `HttpURLConnection` 而非 OkHttp 的最小依赖原则。

---

## 中书省抓取流水线（数据流）

```
memorial fetch 启动
  │
  ▼
读取 ~/.memorial/feeds.toml → 订阅源列表
  （若文件不存在：生成模板，提示用户填写，本次退出）
  │
  ▼ 对每个 feed_url
  ├─ 抓取 RSS/Atom
  │     失败（网络/解析错误）→ 记日志，跳过该源，继续下一个
  │     成功 → 得到 entry 列表（title, link, summary, published）
  │
  ▼ 对每条 entry
  ├─ 查 seen_feed_entries：(feed_url, entry_link) 是否已存在？
  │     是 → 跳过
  │     否 → 继续
  │
  ▼
读取 ai_config.toml
  │
  ├─ 配置缺失或 api_key 为空 → 跳过 AI 加工，按失败态处理（见下）
  │
  ▼ 调用 AI
  ├─ 失败（网络/API 报错/JSON 解析错误）
  │     → ai_status="failed"，title 用 RSS 原始标题，summary/classification_reason/
  │       worth_reading_reason 留空，suggested_topic_id 留空
  │     → 写入 pending_items，同时写入 seen_feed_entries
  │
  └─ 成功
        worth_reading=false → 只写入 seen_feed_entries，不进 pending_items
        worth_reading=true  → 写入 pending_items（ai_status="ok"），同时写入 seen_feed_entries
  │
  ▼
所有源处理完毕，打印"新增 N 条待批奏章"到 stdout（供 launchd 日志查看），退出
```

---

## 门下省 TUI 集成

在现有三栏基础上（不改动六部面板本身的行为）：

- 左侧六部列表最下方新增一项**"门下待批 (N)"**，N 实时反映 `pending_items` 表行数
- 选中该项后，中栏展示 `pending_items` 条目列表，右侧详情面板展示：标题、来源订阅源名称、AI 摘要、归类理由、值得一看理由
  - 若 `ai_status=failed`：展示"AI 加工失败，以下为原始抓取内容"，只显示标题和 `full_text`
- 新按键绑定（仅在门下待批面板获得焦点时生效）：
  - `y` 准奏：按 `suggested_topic_id` 归档，从 `pending_items` 移入 `knowledge_items`，Toast 提示"已准奏，归入 {六部名}"
  - `n` 驳回：从 `pending_items` 删除，提示"已驳回"
  - `e` 编辑后准奏：复用现有 `ItemFormScreen`（Task 4 已实现），预填 AI 生成内容（包括 `suggested_topic_id` 作为默认六部选择），保存后执行"插入 knowledge_items + 删除 pending_items"
  - 若 `ai_status=failed`，`suggested_topic_id` 为空，`e` 编辑时六部下拉框无默认值，需用户手动选择（复用现有 `Select.BLANK` 防御逻辑）

---

## 文件结构

| 文件 | 职责 |
|------|------|
| `memorial/feeds.py` | 读取/校验 `~/.memorial/feeds.toml`，不存在时生成模板 |
| `memorial/ai_config.py` | 读取/生成 `~/.memorial/ai_config.toml` |
| `memorial/ai_client.py` | AI 请求逻辑：端点拼接、认证头、Prompt 构造、JSON 解析 |
| `memorial/rss_fetcher.py` | 抓取 RSS/Atom，解析为统一的 entry 结构（title, link, summary, published） |
| `memorial/pending_storage.py` | `pending_items` + `seen_feed_entries` 两张表的 CRUD |
| `memorial/fetch.py` | 编排中书省流水线：feeds → rss_fetcher → 去重检查 → ai_client → pending_storage |
| `memorial/__main__.py`（改） | 新增 `fetch` 子命令分支：`memorial` 进 TUI，`memorial fetch` 跑流水线 |
| `memorial/app.py`（改） | 新增门下待批面板、待批数量气泡、y/n/e 审阅逻辑 |

**依赖原则**：全程不新增第三方依赖。

- RSS 解析：标准库 `xml.etree.ElementTree` 手写极简解析器，只取 title/link/summary/pubDate 四个字段，不引入 `feedparser`
- AI 请求：标准库 `urllib.request`
- TOML 读取：Python 3.11 自带的 `tomllib`（只读；生成模板文件时手写字符串，不需要额外的 TOML 写入库）

---

## 失败态汇总

| 场景 | 处理方式 |
|------|---------|
| RSS 源抓取失败（网络/域名失效/解析错误） | 跳过该源，记日志，不影响其他源 |
| AI 调用失败（网络/API 报错/返回格式错误） | 条目原样（未加工）写入待批队列，标注 `ai_status=failed`，可手动编辑或驳回 |
| 同一 RSS 条目重复出现 | `seen_feed_entries` 去重，不重复进待批队列 |
| `ai_config.toml` 未配置或 `api_key` 为空 | 跳过 AI 加工阶段，所有条目按 AI 失败态处理，不中断整个流程 |
| `feeds.toml` 不存在或为空 | 首次运行自动生成模板文件，提示填写订阅源，本次直接退出 |

---

## 测试策略

- `rss_fetcher.py`：用本地固定的 RSS/Atom 样例 XML 字符串测试解析，不依赖真实网络
- `pending_storage.py`：沿用现有 `storage.py` 测试模式，用 `MEMORIAL_DB_PATH` 临时数据库测试两张新表的 CRUD
- `ai_client.py`：mock HTTP 传输层（仿照 Android 端 `RemoteAiTransport` 接口的做法），测试 Prompt 构造和 JSON 解析，不实际调用外部 API
- `feeds.py` / `ai_config.py`：测试文件读取、默认模板生成、格式校验
- `fetch.py` 编排逻辑：用假的 fetcher/ai_client/storage 组合，测试完整流程分支（去重跳过、worth_reading 过滤、AI 失败态、配置缺失态）
- `app.py` 门下待批面板：无自动化测试，沿用 Task 4 的手动测试清单模式，补充 y/n/e 三个动作和待批数量气泡更新的验证步骤

---

## 范围说明

本期**不包含**：
- launchd plist 配置和自动安装脚本（用户自行配置每日定时任务）
- 订阅源管理命令行工具（`memorial feed add/remove/list`）
- "关联已有收藏"的智能推荐
- 系统通知（macOS 通知中心）
- 待批队列的批量操作（全部批准/全部驳回）

## 后续迭代方向

1. 提供 launchd plist 模板和一键安装命令
2. 订阅源管理命令行子命令
3. 关联已有收藏的推荐（需要向量检索或全量上下文，属于独立基础设施投入）
4. 待批队列批量操作
