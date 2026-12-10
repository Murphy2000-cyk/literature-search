# 更新记录

本项目的版本号描述**检索行为与产出格式的变化**。每条都附了当初的实测依据 ——
这个 skill 的绝大多数设计取舍来自实测踩坑，而不是先验推理。

## v2.2.3

**新增《论文获取通道》说明。纯文档改动，代码一行未改。**

### 新增

- `references/论文获取通道.md`：把「全文可以从哪些合法途径拿到」写清楚。分四类——
  A 零成本（OpenAlex / S2，代码里已有 `pdf_url` 线索）、B 免费需解析（Unpaywall / Europe PMC /
  PMC OA Subset / arXiv / 预印本站 / OpenReview / PMLR / ACL Anthology / CVF / CORE / DOAJ）、
  C 机构订阅（Elsevier / Wiley / Springer OA）、D 明确不做（盗版镜像、抓 RG、爬 Scholar）。
  另含：按论文类型的分流表、下载操作规范、下载清单字段与七个状态枚举、合规边界、常见失败处置。
- `SKILL.md` 增一节「论文 PDF 获取（可选，默认不下载）」与资源导航行；
  `AGENTS.md` 增 §3.9 指向同一份说明。

### 明确不改

- 六个环节、Excel 列结构、任何脚本行为**均未改动**
- 默认行为仍是「只交付 Excel 与 PDF 链接，一篇都不下载」
- 下载不是第七个环节，没有数量上限概念——下多少由用户当次需求决定

### 依据

2026-12-10 用户提出：检索完之后有些论文是可下载的（预印本、OA 期刊、校园网下爱思唯尔 API 可下），
会议论文则不确定。希望把「有哪些途径能拿到全文」固化进流程，**作为用户按需选择的途径**，
而不是做一个自动批量下载的功能。同时要求：真要下载时交付 PDF 文件 + 一份清单。
本文按此写成——只提供「说明书」，触发权与选择权留在用户手上。

## v2.2.2

**BGE 排序模型由 `bge-base-*` 换成 `bge-small-*`（768 维 → 384 维）。**

### 变更

- `relevance_scorer.py` 类常量改为
  `MODEL_EN = "BAAI/bge-small-en-v1.5"`、`MODEL_ZH = "BAAI/bge-small-zh-v1.5"`。
- 动因：本机主力模型是 bge-small，英文分支在 `~/.cache/huggingface/hub/` 已有完整缓存
  （快照 `5c38ec7`，约 127 MB）；而 v2.0–v2.2.1 用的 `bge-base-en-v1.5` 本机**没有任何缓存**，
  实际运行会联网下载约 419 MB。换回 small 后既不下载、内存也更省。
- 排序算法一行未改（仍是 `rank_topic()` 单句主题描述，标题 0.6 + 关键词 0.4），
  只换编码模型，因此**分数绝对值不可与 v2.2.1 的结果直接比较**。

### 影响与边界

- **排序质量**：bge-small 的语义分辨力弱于 bge-base，同一批候选的名次可能小幅变化。
  BGE 打分本来就是词面相似度（见 AGENTS.md §3.5.4.2），结论仍须人工复核。
- **已复测**（2026-12-09，py313 / torch 2.13 / CPU）：`HF_HUB_OFFLINE=1` 强制离线加载成功，
  384 维，`import torch` 3.6 s + `import sentence-transformers` 10.9 s + 模型 0.7 s ≈ **15 秒**，
  编码 2 句 0.48 s，进程内存约 1199 MB（大头仍是 torch 本身，CUDA 版）。
- **未复测**：没有端到端重跑检索，也没有重新标定"多少分算相关"的阈值；
  历史实测记录（`references/实测记录.md`、AGENTS.md v1.8.0/v1.9.0 条目）中的
  768 维、419 MB、约 100 秒等数字都是 **base 分支**的，保留不改，勿当作 small 的实测值。
- **中文分支**：`MODEL_ZH` 一并改成 small-zh 以保持一致，但 `lang="en"` 是论文检索的固定取值，
  该分支实际不会被加载。

## v2.2.1

**数据源换主：OpenAlex 成为默认，Semantic Scholar 降为交叉验证与备用。**

> **关于版本号**：本次变更在语义上属**破坏性变更**（默认数据源从 S2 换成了 OpenAlex，
> 老脚本若依赖「默认就走 S2」的行为，升级后结果会变）。版本号按维护者决定定为 `2.2.1`，
> 不按 semver 的 major 递增。**升级前请确认下游是否硬编码了 S2 的行为**，
> 需要旧行为时显式加 `--source s2`。

### 新增

- **`openalex_search.py`**：OpenAlex 数据源，与 S2 检索器同构的公开接口
  （`search_paginated` / `collected_partial` / `search_report` / `save_search_report` /
  `raw_sink`），`search_pipeline` 不需要为两个源写两套分支。
- **`paper_model.py`**：`PaperInfo` 从 `semantic_scholar_search.py` 拆出，数据源中立。
  S2 模块 re-export，旧调用（`relevance_scorer` / `paper_table` / `paper_details`）一行未改。
- **`--source openalex|s2`**，默认 `openalex`。编程调用 `run(..., source=...)`。
- **新增两列**：`记录类型`（OpenAlex 受控词表值）、`数据源`（openalex / semantic_scholar）。
  交叉验证时靠这两列区分「两源都命中」与「只有一源命中」。
- **`筛选过程记录.md` 新增「数据源」与「估算费用」两行**，额度可核对。
- **OpenAlex 摘要还原**：`abstract_inverted_index` 倒排索引按位置拼回原文，
  不补洞（补洞会造出原文没有的词）。

### 变更

- **第 4 环节判定改为「词表 ∪ 正则」**：`venue_rules.classify_record()` 新增 `work_type` 参数，
  OpenAlex 的 `preprint` / `conference-paper` / `conference-abstract` / `retraction` /
  `erratum` / `paratext` 直接映射到六类判据。
  **但不替换刊名正则** —— 官方明说 `conference-paper` 等新值 "coverage is currently low or zero"，
  只认词表会漏判（实测 25 篇里 2 篇标对，其余会议论文仍标 article）。
- **第 6 环节在 OpenAlex 源下跳过按 DOI 回查关键词**（`stage_rank(fetch_keywords=False)`）：
  关键词随检索记录自带，再查一遍纯属重复请求。S2 源下行为不变。
- **类型过滤统一放在第 4 环节本地做**，检索阶段不向 OpenAlex 提类型条件。
  服务端先筛会让「淘汰记录」凭空少一批行，事后无法核对。
- **S2 的「禁止匿名请求」不再适用于 OpenAlex**：无 key 是 OpenAlex 官方一等模式
  （有明确免费额度与速率），模块允许无 key 运行并提示额度。
- **分区重查间隔统一为 30 天**（`journal_quartile.ZONE_TTL_DAYS` 60 → 30，用户 2026-11-03 指定）：
  此前「已收录」要 60 天才重查，与文档写的「30 天后重查」不一致，现统一为 30 天。

### 修复

- **`筛选淘汰记录.xlsx` 的重复列**：`淘汰原因` / `淘汰环节` 曾各出现两次
  （`dict(_rec(...), 淘汰环节=...)` 绕过了 `_EXTRA_ALIAS`，而 `PREFERRED` 里又有一份）。
  改为走 `_rec(**extra)`，重复列消失（实测 41 列 → 39 列）。
- **OpenAlex 额度类 429 不重试**：`reason` 含 budget/credit 时直接抛 `ApiUnavailableError`。
  额度按 UTC 零点重置，退避等不出来。
- **待激活 key 不再掐死检索**：申请了 key 但没点邮件里的激活链接时，接口返回
  `403 key_not_activated`。原实现按硬失败处理，会为了一个还没生效的 key 把本来能跑的检索整条掐断。
  现在检测到该状态**自动摘掉 key、切回无 key 免费额度继续**，点完链接后下次运行自动用上。
- **费用估算分档**：搜索页 $0.001、列表页 $0.0001，原实现按搜索价统一计算，
  把按 ID 批量取详情的成本高估 10 倍。现分 `pages_fetched` / `list_pages` 两数计价。
- **README「快速开始」的代码块被一句引用插断**（`> 现行架构…` 落在 ```python 围栏内，
  渲染成代码），已把引用移出围栏。

### 实测依据（2026-12-07，同一查询 `external thermal insulation debonding radar`）

| 指标 | OpenAlex | S2 |
|---|---|---|
| 取回篇数（每轮 100） | **100** | 10 |
| 关键词覆盖 | 100/100 | 0/10（后由 OpenAlex 补 3） |
| 摘要覆盖 | 96/100 | 6/10 |
| 通过近 10 年 | 89 | 7 |
| 通过记录合规 | 83 | 5 |
| 通过 JCR 1 区 | **21** | 3 |

同一查询召回差 **10 倍**，且 S2 那 10 篇里只命中了 1 篇已知核心论文（GPR 粘结状态），
OpenAlex 的 100 篇里 3 篇全中。

### 计费与额度的现状（必读）

OpenAlex 自 2026-02 起按额度计费：搜索一页 $0.001、普通列表一页 $0.0001、单条记录免费。

| 身份 | 每天额度 | 速率 | 共享范围 |
|---|---|---|---|
| 不带 key | **$0.10** | 10 次/秒 | **与同出口 IP 的所有人共享** |
| 免费 key | **$1.00** | 30 次/秒 | 自己独占 |

一次完整调研 = 4 轮 × 3 页 = 12 页 ≈ $0.012，即**无 key 一天约 8 次**。
免费 key 在 https://openalex.org/settings/api 自助获取（填邮箱→点邮件链接激活），不花钱。

---

## v2.2.0

架构性重写。**凡与 v2.1.x 及更早描述冲突处，以本版本为准。**

### 新增

- **六环节流水线**（`search_pipeline.run()`）：原始检索 → 去重 → 近 N 年 → 记录合规 →
  期刊等级 → 排序。每环节落一份 Excel，另出 `筛选过程记录.md` 与 `筛选淘汰记录.xlsx`。
- **`keyword_fetch.py`**：OpenAlex 按 DOI 批量（50 一批）一次取回 `keywords` 与
  `abstract_inverted_index`。S2 没有 `keywords` 字段（请求返回 400），
  `fieldsOfStudy` 只有粗学科，不能当关键词用。
- **`relevance_scorer.rank_topic()`**：用一句主题描述整句编码打分，
  标题 0.6 + 关键词 0.4，摘要不参与。取代「拆词求均值 + 跨组取最大」。
- **`assert_fields_cover()`**：字段存在性断言。只校验键是否存在，不校验值是否为空。
- **`year_window()`**：近 N 年的精确到日下界，只设下界不设上界；年份缺失的行保留并标注。
- 新增列：发表日期、ISSN、关键词、分区依据、分区状态、摘要来源、是否撤稿、
  版面元素、记录可疑、命中轮次、命中轮数、年份判定依据、淘汰环节、淘汰原因。

### 变更

- **刊名三级回退**：`journal.name` → `publicationVenue.name` → `venue`，
  **只在 S2 响应内部回退**。旧版只请求 `venue`，而真正装刊名的是 `journal`。
- **分区默认标准改为 JCR 1 区**（`--zone-basis jcr`），可切 `xr`（中科院新锐）。
- **摘要补全改为四档**：S2 → OpenAlex → Elsevier → PubMed；
  其中 OpenAlex 与取关键词共用同一次请求，零额外成本。
- 检索阶段**不设年份限制**，改成第 3 环节本地筛，保留全量原始数据。

### 移除

- 主题闸门不再接入流水线（`topic_gate.py` 与 `gate_profiles.json` 文件保留）。
- Crossref 反查刊名、Crossref 反查 ISSN、`.issn_cache.json`。
- `abstract_fill.py` 的 Crossref 与网页渲染两档。
- `relevance_scorer.rank_groups()` 标为不推荐，保留兼容。

### 修复

- **Windows 控制台 GBK 崩溃**：`paper_table.py` 等 10 个脚本打印中文时报
  `UnicodeEncodeError: 'gbk' codec can't encode character`。已在 `import sys` 后统一加
  `sys.stdout/stderr.reconfigure(encoding="utf-8")`，新增脚本必须照做。
- **`.gitignore` 漏项（v2.1.0 遗留）**：v2.1.0 的条目声称 `data/journal_zone.xlsx` 已加入
  `.gitignore`，但仓库里实际只写了已废弃的 `.quartile_cache.json`。已补 `data/` 与
  `.letpub_zone_cache.json` 两行，并在文件内注明修正来源，避免 719 行累积分区库被误提交。

### 新增领域设定

- **`--domain cs`**：计算机领域**默认放行单篇会议论文**。计算机以顶会为主要发表渠道，
  用「只要期刊论文」的口径会把该领域主体文献整个排除（本次实测某 CS 题目 878 篇里
  705 篇属会议或预印本）。其它领域仍默认排除。
- `--allow-preprint` 单独控制预印本，**不随领域自动开**。
- 会议录卷级条目与撤稿**永远剔除**，不受任何开关影响。
- `check_query_ambiguity()`：查询含 `agent`、`long-term memory`、`working memory` 等
  多义词时打提示（只提示，不改查询、不删结果）。
- 失败时记录失败端点（`searcher.last_failed_endpoint`）并写进异常消息。
  限流按端点施加，一个端点 429 不代表另一个也不可用。

### 保留

- Crossref **备用检索源**（`crossref_fallback.py`）保留。门禁不变：未获用户同意不发任何请求。
  同意提示**必须同时说明其缺失**：只能检索到有 DOI 的文献、摘要覆盖低、
  只返回相关性前 N 条、覆盖偏向有 DOI 的英文期刊。

### 文档

- `SKILL.md` 重写；`AGENTS.md` 新增 §0「现行架构」并声明其优先级高于后续历史章节；
  新增 `references/实测记录.md` 集中存放实测数字（正文不再写具体百分比与篇数）。
- 新增 `references/easyscholar-api.md`（分区接口的字段陷阱与调试清单）与
  `references/journal-name-issues.md`（刊名匹配不上时的规范化规则）。
- `README.md` 的「功能」「模块一览」「检索流程」「仓库结构」四处按 v2.2.0 重写：
  补 `keyword_fetch.py`、补三份 references 文件、行数改为实际统计（39 个文件 / 7215 行 Python）。
- `INSTALL.md` 依赖清单补 `psutil`（`bge_status.py` 必需），并把 `curl_cffi` 从本仓库依赖改为
  `searchts` 侧的要求；分区查询说明由「LetPub + searchts」改为「easyScholar 接口优先」。
- 发布前清理：文档与脚本里的本机绝对路径（个人目录、conda 路径、内部归档目录）统一改为占位符。

## v2.1.0

**分区数据改成固定落盘的 Excel 表，带查询日期，可按需更新。**

### 新增

- **`data/journal_zone.xlsx` 作为分区数据权威源**，五列：期刊名 / ISSN / 分区 / 状态 / 查询日期（`YYYY-MM-DD`）。
  状态三值：`已收录` / `未收录` / `查询失败`。
- 每查到一本刊就写一行，日期记当天；下次遇到同一本刊直接命中，不再联网。
- 有效期：`已收录` **30 天**（2026-11-03 由 60 天改为 30 天），`未收录` 30 天，`查询失败` 一律重试。判断是**惰性**的，
  只对本次检索实际用到的那几本刊判断新不新；表里其他过期行不会被无端重查。
- `python journal_quartile.py --stats` 看总量与各状态计数。
- `python paper_table.py --enrich-zone --refresh` 全量更新。

### 变更

- 缓存位置从代码目录的点号 JSON 改为 skill 内固定的 `data/journal_zone.xlsx`，用户可直接打开看与手改；
  旧 `.letpub_zone_cache.json` 首次运行自动迁移进来。
- 批量查询改为整批只写一次盘，避免逐本读写 Excel。
- `data/journal_zone.xlsx` 加入 `.gitignore`，属本地资产，不随仓库分发。

### 修复

- 摘要里的非法控制字符（如 `\x0b`）会让 `save_papers_xlsx` 抛 `IllegalCharacterError`、整份文件不生成。
  现已在写入前过滤。

---
## v2.0.1

**文档修订，检索行为无变化。目标是让不使用 DSH 的人也能装上并跑起来。**

已安装 v2.0.0 并正常使用的 DSH 用户**不需要升级**。

### 新增

- `INSTALL.md` 新增第七节「装到 DSH 以外的 Agent」：装到哪里、Key 放哪、
  `searchts` 这个可选外部命令缺了会怎样、`description` 的语言与长度上限、装完怎么自检。
  并给出判断依据（Agent Skills 规范）与写法参考（`anthropics/skills` 里的 `skill-creator`）。
- `README.md` 开头补一句指向该节。

### 变更

- `README.md` 原先写「安装到其他 Agent 时需要修改 skill 的触发条件」，这个说法不准确。
  frontmatter 只有 `name` 和 `description` 两个字段，正是 Agent Skills 规范要求的全部，
  **格式本身不需要改**；要改的是安装位置、密钥来源和可选依赖。已改为指向 `INSTALL.md` 第七节。

### 修复：清掉 v1.9 遗留的旧标准

v2.0.0 改了标准，但文档只改了一半，同一份 `README.md` 里前后矛盾。本版统一。

- **`README.md`**：「检索流程」与「快速开始」还在写每轮 200 篇（候选池 600、6–8 次请求），
  实际是 500 篇（候选池 1500、15–20 次请求）；分区来源仍写 journalmetrics.org，实际是 LetPub；
  `--quartile Q1`、`--enrich-quartile` 已改为 `--zone 1`、`--enrich-zone`；
  「仓库结构」的文件数、行数是 v1.9 的，已按当前仓库重数（35 个文件、394 KB、Python 5748 行、Markdown 2784 行），
  并补上 v2.0 新增的 `abstract_fill.py`、`venue_rules.py` 与两套自测。
- **`SKILL.md`**：开头「一次检索 6–8 次 API 调用」与同文件后文的 15–20 次矛盾，已改；
  排错表里 `--letpub --issn <ISSN>` 这个参数**根本不存在**，改成
  `journal_quartile.letpub_zone(issn=...)`。
- **`AGENTS.md`**：§2.1 架构图仍写「JCR 分区」；§2.2 模块职责表缺 `abstract_fill.py` 与 `venue_rules.py`；
  §6 排错表仍写「分区大量 unknown」。均已改。
- **`references/examples-and-details.md`**：6 处 JCR / Q1 / `quartile` 示例改为中科院 1–4 区标准。
- **`evals/test-cases/bge-ranking.md`**：2 处同上。
- **Python 版本**：`README.md` 兼容性表写 3.8+，`INSTALL.md` 写 3.10+，已统一为 **3.10+**（实测环境 3.13）。

### 修复：会议论文集篇数标准

「Italian National Conference on Sensors」在 `CHANGELOG.md` v2.0.0 段与 `AGENTS.md` §3.8 里
都写作 **16 篇**，但按同一份 553 篇全池表用 `venue_rules.is_conference_venue()` 重新统计是 **41 篇**，
其余五项（47 / 8 / 3 / 2 / 3）都能对上。已改为 41。

顺带核实了一遍总数：该表按刊名判为会议 126 篇，其中 27 篇平台已标，**差额正是 99 篇**，
与 v2.0.0 的说法一致；`126 − 27 = 99`，这条不用改。

### 已知不一致

- 密钥来源三个脚本不统一：`semantic_scholar_search.py` 与 `translator.py` 会依次尝试
  `~/.dsh/env.json`、`~/.claude/settings.json`、环境变量；`abstract_fill.py` 只认前两者中的
  `~/.dsh/env.json` 和进程环境变量。跨智能体（Agent）时**请统一使用环境变量**，这一条已写进 `INSTALL.md`。
  代码本身未改动，留待后续版本统一。

## v2.0.0

**分区标准重做，并补上摘要与会议论文集两块长期缺口。**

### 新增

- **摘要补全 `abstract_fill.py`**：S2 自带摘要覆盖率约 84%，缺的几乎全是 Elsevier
  （2019 年起不向第三方提供摘要）。五源逐级兜底：Crossref → OpenAlex → Elsevier API →
  PubMed（按 DOI 反查 PMID）→ 页面渲染。实测覆盖率由 80% 提到 **98%**。
  Elsevier 通道无权限时仍返回 HTTP 200，判据看「有没有 `dc:description` 字段」而非状态码。
- **会议论文集识别 `venue_rules.py`**：`publicationTypes` 挡不住会议论文集——实测 553 篇里
  标 `Conference` 的仅 27 篇，另有 **99 篇刊名明显是会议论文集**却标 `JournalArticle`
  （e-Journal of NDT 47 篇、Italian National Conference on Sensors 41 篇等）。
  按刊名规则判定，并带白名单避免误杀 `Proceedings of the Institution of ...` 这类正规期刊。
- **`evals/test_abstract_fill.py`、`evals/test_venue_rules.py`**：两块新能力的自测。

### 变更

- **分区改为中科院《新锐期刊分区表》（LetPub，1–4 区）**，删除 JCR 分支。
  JCR 无免费数据源，第三方站点给的是自算四分位，拿来当 JCR 汇报会出错。
- **每轮取 500 篇（5 页）**，单查询仍受平台 `offset + limit ≤ 1000` 的硬上限约束。
- **LetPub 抓取改为 curl_cffi 优先**：单本 7.0–9.3 s 降到 2.6–3.6 s，215 本刊从约 29 分钟降到约 10 分钟。

### 修复

- **分区缓存毒化**：LetPub 偶发返回空页，旧实现把 `None` 永久写进缓存，
  导致 215 本刊里 185 本被判「未收录」。现改为未收录项 30 天 TTL 后自动重查。
- `--select` 此前只影响显示，`--out` 导出仍给全部列；现在两者一致（v1.9.1 已修，此处并入）。

### 破坏性变更

- `--quartile` → `--zone`，`--enrich-quartile` → `--enrich-zone`
- 分区取值 `Q1`/`Q2` → `1`/`2`/`3`/`4`
- 传旧值一律**报错并提示**，不会静默返回空表

## v1.9.1

- **修正 `paper_table.py --select` 的作用范围**：此前 `--select` 只影响显示，
  `--out` 导出仍给全部列，与 `--limit` / `--top-n` 是同一类缺口。现在两者一致。

## v1.9.0

- **`RelevanceScorer(lang="en")` 固定英文分支**。旧版按查询的字符比例自动判断，
  实测**纯中文查询会加载 `bge-base-zh-v1.5`（780 MB）**；现在即使纯中文查询也只加载
  `bge-base-en-v1.5`。`lang="auto"` 保留旧行为。
- **新增 `unload()` / `with` 上下文管理**，同时如实标注它**不能**把内存归还操作系统。
- **新增 `search_pipeline.py`**：一次调用做完 检索 → BGE 每组评分 → 合并排序 → 落盘。
  内存实测：`import torch` + `sentence_transformers` 就要 732 MB；
  `del` + `gc.collect()` **只还 7 MB**；Windows 工作集修剪是假象（再分配即回到 250 MB）。
  结论：**只有进程退出能真正释放**，所以设计成"一个进程做完整个任务再退"。

## v1.8.0

- **BGE 模型由 `bge-small-*`（384 维）换成 `bge-base-*`（768 维）**。
- **单篇得分由「各关键词相似度之和」改为「平均」**。组内排序等价，
  但**跨组比较必须用平均**，否则关键词多的那组得分天然偏高、合并排序时整体占优。
- **新增 `RelevanceScorer.rank_groups(groups, total_limit)`**：
  **每组只用自己那组的关键词评分**（硬性约束），合并去重后按分全局降序。
  实测正负对照：本组平均 **0.5843** vs 别组 **0.5121**，5/5 全部本组更高。
- 首次加载实测 **101 秒**（CPU），之后编码 + 排序 **0.2 秒**。

## v1.7.3

- **修掉「候选池白建」的选择偏差**。旧实现按「查询 1 的全部 → 查询 2 的全部 → …」
  合并后取前 N，实测 6 查询 × 100 篇 = 600 候选取前 200 时，
  **查询 3–6 全部 0 篇** —— 连它们各自排第 1 的论文都进不了表。
- 新增 `paper_table.interleave_by_query()`：按**轮转**融合各查询结果再截断。
  修复后各查询约 33 篇，6 个头名全部进表。

## v1.7.2

- **修掉一个会无限发请求的死循环**。循环条件看的是**去重后**的篇数而 `offset` 照涨，
  一旦 S2 跨页返回重复结果就永不终止（mock 实测 `offset` 涨到 4800 万仍未停）。
  加两个安全阀：**绝对页数上限**（`offset + limit ≤ 1000` → 10 页）与**无进展即停**。
  修复后重复场景 **2 次请求即停**。

## v1.7.1

- **澄清两个"上限"**：`search_paginated(total_limit=N)` 是**每个查询**的上限（默认 100 = 一页），
  `DEFAULT_TOTAL_LIMIT` 是**写入元数据表的篇数上限**（默认 200）。旧文档把两者写混了。
- 新增 `save_papers_xlsx(total_limit=N)` 与 CLI `--top N`（0 = 不限）；
  **候选不足上限时有多少存多少**，不补齐、不报错。

## v1.7.0

按确认的标准流程做了 7 处改动：**按主题检索 → 不设分区要求 → 排除会议与预印本 →
取前 200 篇一次性落盘成一个 Excel → 之后按需读取、按需查分区回填**。

1. `journal_quartile.py` 改用**只读抓取**（旧版会下载文件到磁盘）；
2. 分区解析改为读 markdown 表格（旧版靠网页 `<title>` 正则，页面改版后不可靠）；
3. **新增缓存版本号 `CACHE_VERSION = 2`**：实测旧缓存把某 Q1 期刊记成 Q2，**v1 旧缓存一律作废**；
4. **新增 `paper_table.py --enrich-quartile`**：查分区并回填到已有 Excel 的「分区」列；
5. 统一"默认 200 篇"；
6. **`DEFAULT_QUARTILE_FILTER` 由 `["Q1","Q2"]` 改为 `None`** ——
   消除"先查分区再筛选就会突然砍掉大量文献"的顺序陷阱；
7. **`journal_only` 放宽为「非会议 + 非预印本」**，去掉 `not is_journal` 强制条件
   （实测该条件会丢掉 S2 未返回 `publicationTypes` 的正常期刊论文）。

## v1.6.0

- **新增 `paper_table.py`：论文元数据表一次性落盘 + 按需读取**。
  要解决的问题：565 篇全量 JSON 约 **10.6 万 token**，整表进上下文 ≈ **9.7 万 token**；
  改用 `--filter --quartile Q1 --top-n 10 --quiet` 后 stdout **只有 2 行 ≈ 47 token**。
- 三条硬约束：`PaperID`/`DOI` 强制文本格式；筛选前校验字段（含"整列为空"）；
  xlsx 只是视图、json 仍是权威源。

## v1.5.0

- **补齐 Semantic Scholar 的检索机制**（此前文档只写了 Crossref 的，两种相反的心智模型极易混用）：
  关键词检索而非语义检索、**无布尔语法**、匹配范围含标题+摘要、
  多词是"提高相关度"而非严格求交、**`total` 不可信**、中文查询噪声、查询词写法建议。
- 显式标注 §3.4.2 描述的是 Crossref，与 S2 机制**恰好相反**。

## v1.4.0

实测驱动的一次大改：

- 重试策略改为**首次 + 2 次重试（各等 10s，共 3 次请求）**，到点即停；
- 三次全败后**强制向用户提出二选一问题**（降级 Crossref / 等待 3–5 分钟）；
- `REQUEST_INTERVAL` 由 1.5 秒提高到 **2.5 秒**（实测 1.5 秒仍会触发 429）；
- **纠正失败归因**：不再报"密钥失效"，改报"服务端限流封锁（约 60–110 秒）"。
  证据：封锁期内伪造 key 返回 `403`（先鉴权后限流）→ **key 本身有效**；
  静默 60s 后仍 429、约 44s 后自行恢复 200。

## v1.3.4

修掉两个真实缺陷（**不得回退**）：

1. **任何请求层失败都必须记为 `failed`**。曾出现 HTTP `504` 返回 `None`，
   被上层当成"结果为空 = 查询完成"，报告写成 `[ok] … 取回 0 篇`，
   把网络故障伪装成"确实未命中"。
2. **失败时必须保全已取回的部分结果**。曾出现翻页中途抛异常时 `return` 未执行，
   上一页已取回的文献随异常丢失。

## v1.3.3

- **换源决策权在用户**：S2 失败时不得自行改用 Crossref，必须先汇报、说明代价、等用户决定。
- 脚本层加硬门禁：未传 `approved_by_user=True` 直接拒绝执行（退出码 3），且**不发任何网络请求**。

## v1.3.1

- 重试策略硬性化，失败显式抛 `ApiUnavailableError`，**禁止静默返回空**；
- **禁止匿名降级**：未配置密钥直接报错；
- 移除无效的 Header ↔ URL 切换重试（同一密钥，换传参方式对限流毫无作用）；
- 新增 Crossref 备用源；
- 文档补齐"密钥 vs 共享池"、"一次 200 一次 429 的含义"。

## v1.0.0

- 首个版本。两阶段架构：**先便宜地筛选（Phase 1），再按需地取详情（Phase 2）**。
