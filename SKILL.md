---
name: literature-search
description: 学术文献检索（主源 OpenAlex，可切 Semantic Scholar 做交叉验证）：4 轮 ≤5 词关键词、每轮 300 篇，六个环节逐级筛选（检索→去重→近N年→记录合规→期刊等级→BGE排序），每环节落一份 Excel。期刊等级走 easyScholar（默认 JCR 1 区，可切中科院新锐），Elsevier 论文可走官方 API 补摘要。OpenAlex 无需注册即可用，限速宽松、关键词与文献类型随记录自带；S2 作备用与交叉验证。当用户要"搜索文献""文献检索""找论文""查文献""查期刊分区""补摘要"，或已经检索完、要求"下载论文 PDF"「这篇能拿到全文吗」时使用。仅适用英文文献；中文文献改用 web_search + site:cnki.net，不要用本 skill。
---

# 文献检索 Skill

**版本 v2.2.3** · 遵循 Agent Skills 规范 · 所用智能体（Agent）不是 DSH 时见 `INSTALL.md` 第七节

**详细说明见同目录 `AGENTS.md`；实测数据与历史记录见 `references/实测记录.md`；保存格式与使用示例见 `references/examples-and-details.md`。**

## 何时用 / 不用

- **用**：找英文论文、查期刊分区、给已有论文补摘要、做综述的资料收集。
- **不用**：中文文献（改用 `web_search` + `site:cnki.net`）；只想读已知 DOI 的单篇（直接抓页面更快）。

## 数据源：OpenAlex 主，S2 备

**默认 `--source openalex`；`--source s2` 用于交叉验证与备用。**

| | OpenAlex（默认） | Semantic Scholar（备） |
|---|---|---|
| 限速 | 无 key 10 次/秒、免费 key 30 次/秒 | 1 次/秒，高峰期被进一步压制，429 是常态 |
| 布尔语法 | 支持 `AND` / `OR` / `NOT` 与双引号短语 | **不支持**，写 `AND` 会被当普通词 |
| 关键词 | 随记录自带 | 无此字段（请求会 400），必须二次补 |
| 文献类型 | **26 种受控词表**（`article`/`review`/`conference-paper`/`preprint`/`paratext`/`erratum`/`retraction`…） | 只有 `publicationTypes` 字符串数组 |
| 撤稿 | `is_retracted` 直接可读，被撤记录默认不返回 | 靠标题正则猜 |
| 注册 | **不用注册**（无 key 有每日免费额度） | 必须申请 key |
| 计费 | 搜索一页 $0.001；无 key **$0.10/天**（**与同出口 IP 的所有人共享**）、免费 key **$1/天**（独占） | 免费 |

**默认值选 OpenAlex 的直接依据**（2026-12-07 实测，同一查询、同样每轮 100 篇）：

| 指标 | OpenAlex | S2 |
|---|---|---|
| 取回篇数 | **100** | 10 |
| 关键词覆盖 | 100/100 | 0/10 |
| 摘要覆盖 | 96/100 | 6/10 |
| 过 JCR 1 区后剩余 | **21** | 3 |

为什么还要留 S2：两源的收录范围与排序算法不同，跑第二遍能发现漏检。
**换源属实质性变化，必须在汇报里写明换了哪个源、为什么换。**

额度换算：一次完整调研 = 4 轮 × 3 页 = 12 页 ≈ **$0.012**，即无 key 一天约 8 次。
免费 key 在 https://openalex.org/settings/api 自助获取（填邮箱→点邮件里的链接激活），**不花钱**。

## 六个环节

每个环节落一份 Excel，行数递减，逐级可核对。每一步的淘汰数写进 `筛选过程记录.md`，
逐条明细写进 `筛选淘汰记录.xlsx`。

**第 0 层**：每次检索请求（两个源都一样）的原始响应原样存进 `<输出目录>/raw/r{n}_p{n}.json`，
不裁剪字段、不解析、不丢记录、含跨轮重复。六件表都是它的视图，冲突时以它为准。

| # | 环节 | 做什么 | 产物 |
|---|---|---|---|
| 1 | **原始检索** | 4 轮英文关键词（每轮 ≤5 词），每轮取 300 篇，**不设年份限制** | `第1环节_原始检索.xlsx` |
| 2 | **去重** | 按 `paperId` 去重，记录「命中轮次 / 命中轮数」 | `第2环节_去重.xlsx` |
| 3 | **近 N 年** | **默认近 10 年**，下界 = 今天 − 10 年（精确到日），只设下界；无日期且无年份的排除 | `第3环节_近N年.xlsx` |
| 4 | **记录合规** | 剔除会议论文、会议录卷级条目、预印本、撤稿；标记版面元素、记录可疑 | `第4环节_记录合规.xlsx` |
| 5 | **期刊等级** | easyScholar 查分区（默认 JCR 1 区），回填并归档到 `data/journal_zone.xlsx` | `第5环节_期刊等级.xlsx` |
| 6 | **排序** | 取关键词与摘要（OpenAlex 源自带，S2 源按 DOI 用 OpenAlex 补）→ BGE 单句主题打分 → 可选截取 → 补 Elsevier/PubMed 摘要 | `第6环节_相关度排序.xlsx` |

**顺序不可随意调**：检索不设年份是为了保留全量原始数据（改 N 只改参数，不重花额度）；
去重必须在最前（身份层操作，否则后续计数被重复记录污染）；年份与记录合规都是本地免费操作，
排在分区之前；分区查询最贵（easyScholar 限 2 次/秒），必须最后做；摘要补全放到排序与截取之后，
调用量只跟最终篇数有关。

**类型过滤统一在第 4 环节本地做**，检索阶段不向数据源提类型条件。这样「淘汰记录」里
每一行都在，事后能核对；服务端先筛会让这类行凭空消失。

## 领域差异：计算机以会议为主

**这条会改变默认筛选结果，用之前必须先选领域。**

| 领域 | 主要发表渠道 | 本 skill 的默认行为 |
|---|---|---|
| 工程、医学、材料等 | 期刊 | 排除会议论文与预印本（`--domain general`，默认） |
| **计算机** | **顶会**（NeurIPS、ICML、ICLR、ACL、CVPR、SOSP、OSDI 等） | **默认放行单篇会议论文**（`--domain cs`） |

在计算机领域，顶会的审稿强度与影响力高于多数期刊，招聘与晋升也看顶会，所以用
「只要期刊论文」的口径去检索 CS 题目，会把该领域的主体文献整个排除掉。

```bash
--domain cs              计算机领域，默认放行单篇会议论文
--domain general         其它领域（默认），排除会议论文
--allow-conference       无论领域，强制放行单篇会议论文
--allow-preprint         放行预印本（arXiv / SSRN 等），默认排除
```

三条边界：

1. **预印本不随领域自动放行。** CS 论文大多先挂 arXiv，是否放行由 `--allow-preprint`
   单独决定。只放会议等于「只要经过同行评审的那部分」。
2. **会议录卷级条目永远剔除**，不受任何开关影响。那是整本论文集的记录，不是单篇论文。
3. **撤稿永远剔除**，不受任何开关影响。

「会议」不等于同一质量：NeurIPS 论文与 `Journal of Physics: Conference Series` 上的
会议论文差别极大。放行后靠第 5 环节的分区与人工复核兜住，不要在汇报里把两者混为一谈。

## 数据种类清单（七类）

| # | 数据 | 字段名 | 来源与顺序 |
|---|---|---|---|
| 1 | 题目 | `title` / `display_name` | 当前数据源 |
| 2 | 关键词 | `keywords` | **OpenAlex 自带**；S2 源下按 DOI 用 OpenAlex 补（S2 无此字段，请求会 400） |
| 3 | DOI | `externalIds` / `doi` | 当前数据源 |
| 4 | 作者信息 | `authors` / `authorships` | 当前数据源 |
| 5 | 期刊信息 | S2：`journal` → `publicationVenue` → `venue`；OA：`primary_location.source.display_name` → `raw_source_name` | 只在响应内部回退，**无任何外部途径** |
| 6 | 摘要 | `abstract` / `abstract_inverted_index` | 数据源 → OpenAlex → Elsevier → PubMed |
| 7 | 公开发表时间 | `publicationDate` / `year` / `publication_date` | 当前数据源 |

**三级回退**指同一个响应里有多个字段可能装刊名，按序取第一个非空的。
都空就标「刊名为空」，不删行，第 5 环节判「未查询到」，不去任何外部途径补。

**字段存在性断言**：启动时校验「代码要读取的字段」是否都被「请求的字段」覆盖，
缺一个立刻抛错（`semantic_scholar_search.assert_fields_cover` 与
`openalex_search.assert_fields_cover` **两个源各断言一次**）。
**只校验键是否存在，绝不校验值是否为空** —— 键不存在是代码 bug，键存在但值为空是数据事实。
本 skill 不设任何「空值率超过 X% 就中止」的闸门。

**六类必得**（题目 / DOI / 作者 / 期刊 / 发表时间 / 关键词）必须拿到，缺失要在完整性汇报里说明是数据源缺失；
**摘要非硬性**，能拿多少算多少。`field_completeness()` 在第 1 与第 6 环节各统计一次并打印。

## 三条贯穿全局的原则

1. **筛选只对「有数据可判」的记录做判断，缺字段的直接排除。** 按年份筛只看有 `publicationDate` 或 `year` 的；按期刊筛只看有刊名的。缺字段的记为 `无数据可判`，与 `不符合条件` 分开统计，两类都要写进 `筛选淘汰记录.xlsx`。
   无摘要标空、无刊名标「刊名为空」，全部保留行并标注，一个字都不许删。
2. **禁止静默丢行。** 每一行被淘汰都要能说清在哪一环节、为什么。
3. **换源必须经用户同意，且必须同时说明该源的缺失。** 不得只问「要不要换源」而不说代价。

## 模块

`search_pipeline.py`（**六环节编排，首选入口**）、
`openalex_search.py`（**默认数据源**：检索、字段映射、完整性报告）、
`paper_model.py`（`PaperInfo` 数据模型，数据源中立，两个源共用）、
`semantic_scholar_search.py`（S2 数据源与 SDK）、
`paper_table.py`（Excel 落盘与按需读取）、`journal_quartile.py`（分区查询与归档，easyScholar 主通道）、
`venue_rules.py`（记录合规判定，六类判据集中于此，优先读受控词表）、
`keyword_fetch.py`（OpenAlex 批量取关键词与摘要，S2 源下才需要跑）、
`relevance_scorer.py`（BGE 排序）、`abstract_fill.py`（Elsevier / PubMed 补摘要）、
`paper_details.py`（按需补详情）、`translator.py`（翻译）、`crossref_fallback.py`（备用检索源，需授权）、
`bge_status.py`（查看 BGE 内存占用）、`evals/`（自测脚本）。

`topic_gate.py` 与 `gate_profiles.json` **保留但不再接入流水线**：主题过滤功能已取消，
BGE 排序即可，泛领域论文靠排序与人工复核兜住。

## 使用方法

```bash
# 六环节一次跑完（推荐，默认 OpenAlex）
python search_pipeline.py --out <目录> --topic "one sentence in English" \
    --years 10 --zone-basis jcr --zone 1 \
    "query one" "query two" "query three" "query four"

# 换成 Semantic Scholar 交叉验证（同一组查询再跑一遍，比对新旧两个表）
python search_pipeline.py --out <目录> --source s2 --topic "..." \
    "query one" "query two" "query three" "query four"

# 只要部分环节、或对已有表操作
python paper_table.py --xlsx <表> --filter --years 10 --zone 1 --top-n 20 --out <表> --quiet
python paper_table.py --xlsx <表> --enrich-zone --zone-basis jcr
python keyword_fetch.py <表>
python abstract_fill.py <表>
```

编程调用：

```python
import sys
SKILL_DIR = r"<技能资源基底>"      # 取智能体给出的 Base directory，不要写死绝对路径
sys.path.insert(0, SKILL_DIR)
from search_pipeline import run

paths = run(queries=["...", "...", "...", "..."],
            topic="one sentence describing the topic in English",
            out_dir=OUT, years=10, zone_basis="jcr", zone_filter=("1",),
            source="openalex")          # 或 "s2"
# 返回后【请让进程结束】—— BGE 占的内存只有进程退出才归还
```

## 分区标准

```
--zone-basis jcr|xr    默认 jcr（JCR 四分位）
--zone 1,2             默认 1
```

优先级：**用户明确要求 > 默认 JCR 1 区**。归档表 `data/journal_zone.xlsx` 同时存
新锐分区、中科院升级版、中科院基础版、JCR 四套列，切换标准只换筛选参数，不动表结构。

easyScholar 是**按刊名**查询的接口，ISSN 不是主键。查询顺序：原名 → 失败则规范化刊名重试
→ 仍失败标「无法查询(会议论文/预印本/其他原因)」。限速 1 秒 1 次；已收录与未收录都在
30 天后重查，查询失败一律重试。LetPub 仅作兜底，**必须经用户明确同意**才启用。

⚠️ 检索提速之后，分区查询成了新的耗时大头：一轮跑完可能有 50 本以上的刊要串行查，
约 1 分钟。这是目前整条流水线最慢的一段，不要误以为是检索卡住了。

## 摘要补全

四档顺序，逐档降级，仍缺则标「无摘要」不删行：

| 档 | 时机 | 范围 | 说明 |
|---|---|---|---|
| 0 | 检索时 | 全部 | 数据源自带（OpenAlex 覆盖较高；S2 偏低） |
| 1 | 排序前 | 全部 | OpenAlex，S2 源下与取关键词**同一次批量请求**，零额外成本 |
| 2 | 截取后 | 最终集合 | Elsevier，仅 `10.1016/`；判据是响应有无 `dc:description`，**不看状态码**（无权限也返回 200） |
| 3 | 截取后 | 最终集合 | PubMed，按 DOI 反查 PMID |

三档补充全部依赖 DOI，**无 DOI 的记录补不到**，这是硬限制。
Crossref 与网页渲染两档已删除，不要再加回来。

## BGE 排序

```
主题描述句（一句英文，从用户需求提炼）
  ├─ 与标题比     → s_title
  └─ 与关键词串比  → s_kw
最终分 = 有关键词 ? 0.6×s_title + 0.4×s_kw : s_title
```

- **4 组关键词只用于检索**，不参与打分（旧版一词两用，是误杀与漏排的来源）
- **摘要不参与打分**：覆盖率不稳定，且加进去对名次几乎无影响
- 默认纯分数降序，不掺「命中轮数」。命中轮数单独成列，需要时在 Excel 里自行重排
- 打分模型固定英文分支 `BAAI/bge-small-en-v1.5`（384 维，约 127 MB，本机已有缓存）

## 如实汇报（最高优先级）

调研过程中的任何异常都必须如实、完整、不美化地汇报。

| 情形 | 必须说明 |
|---|---|
| 完全没检索到文献 | 区分**确实未命中**（查询正常完成、返回 0 条）与**检索失败**（429 / 额度 / 网络）。后者不能得出「该领域没有文献」的结论 |
| 只检索到部分文献 | 说明哪些查询失败、哪些达到抓取上限、被哪些条件收窄 |
| 中途换过数据源 | 换源必须先经用户同意，并说明判定标准不同 |
| 分区数据缺失 | 说明多少行因「未查询到」被排除，可能漏掉本属 1 区的期刊 |
| 摘要补全不齐 | 说明补到多少、各来源分布、未补到的是「本来没有」还是「无权限」 |
| 人工去噪 | 说明剔除标准与数量，避免被当成全部命中 |
| 用 OpenAlex | 说明是否配置了 API key（决定当天可用额度），以及本次估算花费 |

**强制留痕**：`searcher.save_search_report(OUT)` 产出检索完整性报告（OpenAlex 源下
额外含页数与估算费用）；`run()` 自动产出 `筛选过程记录.md`（含数据源与费用）与
`筛选淘汰记录.xlsx`。这两份必须随结果一起交付。

## 注意点

1. **失败即上报，绝不静默。** 两个源都是指数退避后仍失败即抛 `ApiUnavailableError`，
   暂停并**立即向用户提出二选一**：① 等待后重试；② 换另一个源（须说明换源代价）。
   不得自行决定，不得继续遍历剩余查询。
   - **OpenAlex**：退避 2 → 4 → 8 → 16 秒，共 4 次重试。**额度类 429（当日预算耗尽）不重试**——
     额度按 UTC 零点重置，退避等不出来，只能等或配 key。
   - **S2**：退避 10 → 20 → 40 秒，共 3 次，覆盖其 60~110 秒封锁窗口。
2. **S2 不使用匿名请求。** 未配置密钥直接报错；失败也不降级为匿名。
   **OpenAlex 不同：无 key 是官方一等模式**（有明确的免费额度与速率），允许无 key 运行。
3. **严格串联，不靠换端点绕过限流。** S2 官方口径是带 key 配额 1 RPS、全端点共享。
   单进程串行、全局限速器覆盖所有端点、遇到 429 只退避等待。
4. **失败不等于密钥失效。** S2 限流后会进入封锁期，期间一律 429，key 本身有效。
   应报「服务端限流封锁中」，不得报「密钥失效」。OpenAlex 的 403 才是 key 问题
   （最典型是申请了没点邮件里的激活链接）。
5. **禁止并发。** 同一时间只跑一个检索进程，多查询串行。
6. **S2 是关键词检索，不是语义检索。** `/paper/search` 无布尔语法；匹配范围含摘要；
   **单条查询最多 5 个关键词**（超限直接报错）；**`total` 字段不可信**，绝不能用它说明
   「某领域有多少文献」。需要布尔语法或超过 1000 条时改用 `/paper/search/bulk`。
   **OpenAlex 支持布尔**（`(A OR B) AND "phrase" NOT C`），上限 100 条结果/页、
   10000 条总深翻。
7. **不做探针轮。** 各轮的「微调变体」本身承担试探作用。
8. **BGE 只加载一次，靠进程退出释放内存。** 进程内无法把 torch 占的内存还给系统。
9. **禁止用「标题词数」或「全大写」判断记录类别。** 短标题里有真论文，全大写长标题在
   老文献里极常见。唯一可用的是精确认词表。
10. **会议规则必须配正规期刊白名单**，否则会误杀
    `Proceedings of the Institution of Mechanical Engineers` 这类正规期刊。
    OpenAlex 的 `type` 词表只是**加分项**：官方明说 `conference-paper` 等新值
    "coverage is currently low or zero"，只认词表会漏判，因此刊名正则继续保留，两者取并集。
11. **撤稿与勘误分开处理**：撤稿剔除并单独记数；勘误的原文有效，只标记不剔除。
12. **翻译可选。** 缺 `ANTHROPIC_AUTH_TOKEN` 时自动跳过并保留英文，不算失败。

## 容易遇到的问题

| 现象 | 原因 | 处理 |
|---|---|---|
| OpenAlex `HTTP 429` + body 含 budget/credit | 当日免费额度用尽 | 等到 UTC 零点，或配免费 key（$1/天）。**不要反复重试** |
| OpenAlex `HTTP 403 key_not_activated` | key 申请了、但邮件里的激活链接没点 | **程序会自动切回无 key 额度继续跑，不中断**；点完链接后下次运行自动用上 key，无需改配置 |
| `ApiUnavailableError`（S2） | 服务端限流封锁 | 立即向用户提问：等待重试还是换 `--source openalex`。**不要说成密钥失效** |
| `AssertionError: 请求字段未覆盖解析字段` | 新增了读取字段却没加进 `S2_FIELDS_LIST` / `OA_SELECT` | 补进对应常量，不要在调用处临时拼字段串 |
| 刊名整列为空 | 请求里漏了 `journal` / `publicationVenue` / `primary_location` | 检查字段常量，确认解析走的是回退链 |
| 分区大量「未查询到」 | 刊名为空，或该刊未被分区库收录 | 先看「期刊」列是否为空；属预期时如实说明局限 |
| 检索结果 0 篇 | 可能确实未命中，也可能查询失败 | 用 `search_report()` 判断，`complete=true` 才算确实未命中 |
| 「期刊」列出现机构仓库名 | OpenAlex 把机构仓储也算作 source | 这类记录 `source.type=repository`，分区查不到会在第 5 环节自然淘汰；汇报时说明 |
| 输出目录不符预期 | 默认 `~/literature-search-out` | 设 `LITSEARCH_OUT_DIR`，或显式传 `out_dir` |

## 论文 PDF 获取（可选，默认不下载）

**默认行为：检索完只交付 Excel，一篇都不下载。** 只有用户明确说「把这几篇下下来」才动手，数量由他当次需求决定，本 skill 不设上限。

真要下载时：

- 先看检索表里已有的 **`PDF链接`列**（OpenAlex `oa_url` / S2 `openAccessPdf`），它可能就是直链，但**也可能是落地页**——判断依据是响应头 `Content-Type: application/pdf`，不是 URL 后缀
- 直链更准的是 OpenAlex 的 `best_oa_location.pdf_url`；不够再用 Unpaywall / Europe PMC 兜底
- 交付必须是 **PDF 文件 + 一份下载清单**（写清来源通道、版本、状态、失败原因）
- 底线：**只走公开 OA 或用户自己的机构权限**。订阅期刊无权限时直接说拿不到，不绕过付费墙、不用盗版镜像

完整通道清单（A 零成本 / B 免费需解析 / C 机构订阅 / D 不做）、按论文类型的分流、下载操作规范与状态枚举，见 `references/论文获取通道.md`。

## 资源导航

| 资源 | 何时读 |
|---|---|
| `AGENTS.md` | 机制细节、驱动脚本模板、排错手册、归档规范 |
| `references/论文获取通道.md` | 用户要求下载 PDF 时：有哪些合法途径、怎么取、拿不到怎么报 |
| `references/实测记录.md` | 需要查历史实测数据时（数字都带日期与语料说明） |
| `references/easyscholar-api.md` | 改分区接口时的字段陷阱与调试清单 |
| `references/journal-name-issues.md` | 刊名匹配不上时的规范化规则 |
| `references/examples-and-details.md` | 产出文件格式、使用示例、速率限制 |

脚本都在本 skill 目录下。引用时按智能体给出的**技能资源基底**解析相对路径，不要写死绝对路径。
