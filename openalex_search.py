# -*- coding: utf-8 -*-
"""OpenAlex 数据源（v2.2.1 起为**默认通道**）

为什么换到 OpenAlex
===================
1. **限速**：无 key 10 次/秒，免费 key 30 次/秒；S2 是 1 次/秒且高峰期被进一步压制。
   2026-12 实测 S2 的 429 是常态，这直接决定了整条流水线能不能跑完。
2. **语法**：支持 `AND` / `OR` / `NOT` 与双引号短语。S2 的 `/paper/search` 是纯关键词
   匹配、无布尔语法，且「词一多返回量断崖下跌」（9 个词从 100 条掉到 11 条）。
   OpenAlex 同样偏好短词，但**可以把精度用布尔写明确**，不必靠压词数。
3. **字段自带**：`keywords` 与 `abstract_inverted_index` 随记录一起返回，
   不需要为了补关键词再开第二个源（S2 根本没有 keywords 字段，请求会 400）。
4. **受控词表**：`type` 是 26 种枚举（article / review / conference-paper /
   preprint / paratext / erratum / retraction / dissertation / book-chapter ...），
   比 S2 的 `publicationTypes` 字符串靠谱得多。第 4 环节因此不必只靠刊名正则猜。
5. **撤稿**：`is_retracted` 直接可读；被撤/被删的 works 默认就不返回（要拿回来
   得显式传 include_pulled=true，本模块不传）。

⚠️ 计费（2026-02 起，必须知道）
===============================
OpenAlex 已从「免费无限」改为**按额度计费**：搜索一页 $0.001，普通列表一页 $0.0001，
单条记录 $0（免费）。

| 身份 | 每天额度 | 速率 | 共享范围 |
|---|---|---|---|
| 不带 key | **$0.10** | 10 次/秒 | **与同出口 IP 的所有人共享** |
| 免费 key | **$1.00** | 30 次/秒 | 自己独占 |

一次完整调研 = 4 轮 × 3 页 = **12 页 ≈ $0.012**，即无 key 一天约能跑 8 次。
key 在 https://openalex.org/settings/api 自助获取（填邮箱、点邮件里的链接激活），**不花钱**。

⚠️ 无 key 是**官方支持的一等模式**，不是"降级为匿名池"
=====================================================
`AGENTS.md` 里「禁止匿名请求」这条是**为 S2 写的**（S2 的匿名请求走拥挤的全局共享池）。
OpenAlex 的无 key 通道是产品化路径，额度与速率都写在官方文档里，因此本模块
**允许无 key 运行**，只在启动时提示一次当前额度。有 key 就自动带上。

分页说明
========
`per_page` 上限 100。翻页用 `page=`（**无 key 也可用**），平台总上限 10000 条。
带 key 时官方还提供 cursor 深翻页，本模块不用它：`page=` 已足够覆盖本 skill 的
300 篇/轮（3 页）用量，且少一个依赖。
"""
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

import json
import os
import time
from typing import Dict, List, Optional, Tuple

import requests

from paper_model import PaperInfo
# 复用同一组异常类：pipeline 的 `except ApiUnavailableError` 必须能同时接住
# 两个数据源抛出的错误，各定义一份会让 catch 静默失效。
from semantic_scholar_search import (  # noqa: F401
    ApiUnavailableError, RequestFailedError,
)

# ---------------------------------------------------------------- 常量

BASE_URL = "https://api.openalex.org/works"

# 单页上限（平台硬限制 100）
PAGE_SIZE = 100

# `page=` 分页的总量上限（平台限制：10000 条）
MAX_PAGE_DEPTH = 100

# 请求字段白名单。**只在这里定义一次**，解析函数读取的字段必须都在这串里。
#
# 七类数据与字段的对应：
#   题目 → display_name        关键词 → keywords
#   DOI  → doi                 作者   → authorships
#   期刊 → primary_location.source.display_name
#   摘要 → abstract_inverted_index（倒排索引，需还原）
#   时间 → publication_date / publication_year
# 额外：type（受控类型）、is_retracted（撤稿）、open_access.oa_url（OA 链接）
OA_SELECT = ",".join([
    "id", "doi", "display_name", "publication_year", "publication_date",
    "type", "primary_location", "authorships", "abstract_inverted_index",
    "keywords", "is_retracted", "is_pulled", "cited_by_count", "open_access",
])

# 解析函数实际读取的键（OA_SELECT 展开后的顶层键）。用于启动断言。
PARSED_KEYS = {
    "id", "doi", "display_name", "publication_year", "publication_date",
    "type", "primary_location", "authorships", "abstract_inverted_index",
    "keywords", "is_retracted", "is_pulled", "cited_by_count", "open_access",
}

# 受控类型 → 本 skill 的三个标志位。
# 注意：`book-review` / `conference-abstract` / `conference-paper` /
# `data-paper` / `software-paper` 是较晚加入词表的，**覆盖率目前偏低**，
# 所以 venue_rules 的刊名正则**继续保留**，这里是"多一路信号"而非替换。
CONFERENCE_TYPES = {"conference-paper", "conference-abstract"}
PREPRINT_TYPES = {"preprint"}
RETRACTED_TYPES = {"retraction"}
ERRATUM_TYPES = {"erratum"}
LAYOUT_TYPES = {"paratext", "supplementary-materials"}
JOURNAL_TYPES = {"article", "review"}


def assert_fields_cover(select: str = OA_SELECT,
                        need: Optional[set] = None) -> None:
    """字段存在性断言：请求的 select 必须覆盖解析要读取的键。

    与 S2 侧同一条规矩：**只校验键是否存在，绝不校验值是否为空**。
    键不在 select 里 = 代码 bug（解析读到 None 却不报错），启动即抛错。
    """
    want = set(need if need is not None else PARSED_KEYS)
    got = {s.strip() for s in (select or "").split(",") if s.strip()}
    missing = want - got
    if missing:
        raise AssertionError(
            f"OpenAlex select 未覆盖解析字段：{sorted(missing)}。"
            f"请把缺的字段加进 OA_SELECT，不要在调用处临时拼字段串。"
        )


# ---------------------------------------------------------------- 解析

def abstract_from_inverted(inv: Optional[Dict]) -> str:
    """把 OpenAlex 的 `abstract_inverted_index` 还原成正常语序的摘要。

    OpenAlex 出于版权考虑只给"词 → 出现位置列表"的倒排索引，不直接给文本。
    还原方式：按位置排序后把词拼回去。位置可能不连续（原文有被剔除的内容），
    这里按位置递增拼接，不做补洞 —— 补洞会凭空造出原文没有的词。
    """
    if not inv:
        return ""
    pos = {}
    for word, idxs in inv.items():
        for i in idxs or []:
            pos[i] = word
    if not pos:
        return ""
    return " ".join(pos[i] for i in sorted(pos))


def _venue_of(item: Dict) -> Tuple[str, str, str, str]:
    """返回 (刊名, 刊名来源, ISSN, 来源类型)。

    回退顺序：`primary_location.source.display_name`
              → `primary_location.raw_source_name` → 空。
    `source.type` 取值常见为 journal / conference / repository / ebook platform /
    book series，比刊名正则可靠。
    """
    loc = item.get("primary_location") or {}
    src = loc.get("source") or {}
    name = (src.get("display_name") or "").strip()
    if name:
        venue, src_name = name, "OpenAlex.source.display_name"
    else:
        raw = (loc.get("raw_source_name") or "").strip()
        venue, src_name = raw, ("OpenAlex.raw_source_name" if raw else "")
    issn = (src.get("issn_l") or "").strip()
    if not issn:
        arr = src.get("issn") or []
        issn = (arr[0] if arr else "").strip()
    return venue, src_name, issn, (src.get("type") or "").strip()


def _keywords_of(item: Dict) -> str:
    """keywords 是 [{id, display_name, score}]，按 score 降序拼成字符串。"""
    kws = item.get("keywords") or []
    if not kws:
        return ""
    rows = []
    for k in kws:
        if not isinstance(k, dict):
            continue
        name = (k.get("display_name") or "").strip()
        if name:
            rows.append((k.get("score") or 0.0, name))
    rows.sort(key=lambda x: -x[0])
    # 去重但保持分数序
    seen, out = set(), []
    for _s, n in rows:
        if n.lower() in seen:
            continue
        seen.add(n.lower())
        out.append(n)
    return "; ".join(out)


def parse_work(item: Dict) -> PaperInfo:
    """OpenAlex work → PaperInfo。字段缺失一律留空，不编造、不删行。"""
    wid = (item.get("id") or "").rsplit("/", 1)[-1]
    title = item.get("display_name") or ""
    authors = []
    for a in item.get("authorships") or []:
        nm = ((a or {}).get("author") or {}).get("display_name")
        if nm:
            authors.append(nm)

    venue, venue_source, issn, src_type = _venue_of(item)

    wtype = (item.get("type") or "").strip()
    is_conf = wtype in CONFERENCE_TYPES or src_type == "conference"
    is_pre = wtype in PREPRINT_TYPES
    # 期刊判定要求双条件：works 类型是 article/review，且载体的 source.type 是 journal。
    # 只看 source.type 会把 "Journal of Physics: Conference Series" 判成期刊。
    is_jour = (wtype in JOURNAL_TYPES and src_type == "journal")

    abs_txt = abstract_from_inverted(item.get("abstract_inverted_index"))
    doi = (item.get("doi") or "").strip()
    # OpenAlex 的 doi 是完整 URL，落表要裸 DOI
    if doi.startswith("http"):
        doi = doi.split("doi.org/", 1)[-1]

    oa = item.get("open_access") or {}
    pdf_url = (oa.get("oa_url") or "").strip()

    year = item.get("publication_year") or 0
    try:
        year = int(year)
    except (TypeError, ValueError):
        year = 0

    return PaperInfo(
        paper_id=wid,
        title=title,
        authors=authors,
        year=year,
        venue=venue,
        citation_count=item.get("cited_by_count") or 0,
        abstract=abs_txt,
        doi=doi,
        pdf_url=pdf_url,
        is_conference=bool(is_conf),
        is_journal=bool(is_jour),
        is_preprint=bool(is_pre),
        publication_date=(item.get("publication_date") or ""),
        venue_source=venue_source,
        issn=issn,
        keywords=_keywords_of(item),
        abstract_source="OpenAlex" if abs_txt else "",
        is_retracted=bool(item.get("is_retracted")),
        # 版面元素判定交给 venue_rules（它还要看标题），这里只把类型带下去
        is_layout_record=False,
        is_suspicious=False,
        record_reasons="",
        record_type=wtype,
        source="openalex",
    )


# ---------------------------------------------------------------- 检索器

class OpenAlexSearcher:
    """OpenAlex 检索器。

    对外的公开方法与 `SemanticScholarSearcher` 保持同构（`search_paginated`
    / `collected_partial` / `search_report` / `save_search_report` / `raw_sink`），
    这样 `search_pipeline.stage_search()` 不需要为两个源写两套分支。
    """

    def __init__(self, api_key: Optional[str] = None, mailto: Optional[str] = None):
        self.api_key = (api_key or os.getenv("OPENALEX_API_KEY") or "").strip()
        # mailto 是 OpenAlex 的老"polite pool"约定，现在计费与它无关，
        # 但带上没有坏处，且能让 OpenAlex 在异常时联系到人。
        self.mailto = (mailto or os.getenv("OPENALEX_MAILTO") or "").strip()

        # 请求间隔：默认 0.5 秒（2 次/秒）。官方上限是无 key 10 次/秒、
        # 免费 key 30 次/秒，这里刻意压到远低于上限 —— 额度是按"页"计费，
        # 不按速率，抢速率没有收益，只会更容易撞 429。
        try:
            self.REQUEST_INTERVAL = float(
                os.getenv("LITSEARCH_OA_INTERVAL", "0.5"))
        except ValueError:
            self.REQUEST_INTERVAL = 0.5

        # 失败重试：2 → 4 → 8 → 16 秒（线性翻倍的指数级退避）。
        # 与 S2 侧的 10/20/40 不同：OpenAlex 的 429 多是"每秒超限"，
        # 通常是瞬时故障，短退避即可恢复；额度耗尽（429 且 reason=budget）
        # 则退避无用，由 _make_request 直接抛 ApiUnavailableError。
        self.RETRY_WAITS_S = (2, 4, 8, 16)

        self.last_request_time = 0.0
        self.request_count = 0
        self.pages_fetched = 0      # 搜索页（?search=，$0.001/页）
        self.list_pages = 0         # 普通列表页（按 ID 批量取，$0.0001/页）
        self.failures = 0
        self.last_failure = ""
        self.last_failed_endpoint = ""
        self.raw_sink = None
        self.diagnostics: List[Dict] = []
        self.partial_papers: Dict[str, List[PaperInfo]] = {}

        if not self.api_key:
            print("[OA] 未配置 OPENALEX_API_KEY，使用**无 key 免费额度**"
                  "（每天 $0.10，与同出口 IP 的所有人共享；免费 key 为 $1.00 独占）")

    # ------------------------------------------------------------ 请求层

    def _wait_rate_limit(self):
        elapsed = time.time() - self.last_request_time
        if elapsed < self.REQUEST_INTERVAL:
            time.sleep(self.REQUEST_INTERVAL - elapsed)
        self.last_request_time = time.time()

    def _params(self, **kw) -> Dict:
        p = {"select": OA_SELECT}
        if self.api_key:
            p["api_key"] = self.api_key
        if self.mailto:
            p["mailto"] = self.mailto
        p.update({k: v for k, v in kw.items() if v is not None})
        return p

    def _make_request(self, url: str, params: Dict) -> Optional[Dict]:
        """发一次请求，带指数退避。

        与 S2 侧的差别（有意为之）：
          - **允许无 key**（OpenAlex 的一等模式，见模块 docstring）；
          - 额度耗尽（429 + reason=budget）**不重试**，直接抛 —— 退避等不出额度，
            要等的是 UTC 零点重置，必须交给用户决定；
          - 403 key_not_activated 单独报，这是"key 申请了但邮件没点"的典型现象。
        """
        waits = list(self.RETRY_WAITS_S)
        reason = ""
        for attempt in range(1 + len(waits)):
            self._wait_rate_limit()
            response = None
            try:
                response = requests.get(url, params=params, timeout=60)
            except requests.exceptions.RequestException as e:
                reason = f"网络或代理错误（{type(e).__name__}: {e}）"

            if response is not None:
                if response.status_code == 200:
                    payload = response.json()
                    self.request_count += 1
                    if getattr(self, "raw_sink", None):
                        try:
                            self.raw_sink(url, params, payload)
                        except Exception as _e:
                            print(f"[WARN] 原始响应落盘失败：{_e}")
                    self.failures = 0
                    return payload

                code = response.status_code
                body = ""
                try:
                    j = response.json()
                    body = str(j.get("message") or j.get("reason") or j)[:180]
                except Exception:
                    body = (response.text or "")[:180]

                if code == 403:
                    # key 未激活（申请了但邮件里的链接没点）与"key 被拒"要分开处理：
                    # 前者是**暂时状态**，官方明确说"期间照常用无 key 调用"。
                    # 如果把待激活的 key 当成硬失败，会为了一个还没生效的 key
                    # 把本来能跑的检索整条掐死 —— 用户申请完到点邮件之间是没法工作的。
                    if "key_not_activated" in (response.text or "") and self.api_key:
                        print("[OA] key 尚未激活（邮件里的链接没点）。已自动切回"
                              "**无 key 免费额度**继续检索；点完链接后无需改配置，"
                              "下次运行会自动用上 key。")
                        self.api_key = ""
                        params.pop("api_key", None)
                        continue          # 立刻用无 key 重试，不消耗退避等待
                    raise ApiUnavailableError(
                        f"OpenAlex 返回 403：{body}\n"
                        f"常见原因：key 未激活（申请后需点邮件里的链接）。"
                        f"不配 OPENALEX_API_KEY 也能跑（无 key 免费额度）。"
                    )
                if code == 429:
                    low = (body or "").lower()
                    # 额度类 429 重试无意义：额度按天重置，不按秒恢复
                    if "budget" in low or "credit" in low or "cost" in low:
                        raise ApiUnavailableError(
                            f"OpenAlex 今日额度已耗尽：{body}\n"
                            f"额度按 UTC 零点重置；或配置免费 OPENALEX_API_KEY"
                            f"（每天 $1.00，约为无 key 的 10 倍）。"
                        )
                    reason = f"HTTP 429 限速（{body}）"
                elif code >= 500:
                    reason = f"HTTP {code} 服务端异常（{body}）"
                else:
                    # 400/404 等：请求本身有问题，重试无用
                    raise RequestFailedError(
                        f"OpenAlex 返回 HTTP {code}：{body}")

            if attempt < len(waits):
                w = waits[attempt]
                print(f"[RETRY] {reason}；{w} 秒后重试"
                      f"（{attempt + 1}/{len(waits)}）")
                time.sleep(w)

        self.failures += 1
        self.last_failure = reason
        self.last_failed_endpoint = url
        raise ApiUnavailableError(
            f"OpenAlex 连续 {1 + len(waits)} 次请求失败：{reason}\n"
            f"请立即向用户说明并二选一：①等待后重试；②切 --source s2 交叉验证。"
        )

    # ------------------------------------------------------------ 检索

    def search_paginated(self, query: str,
                         total_limit: int = PAGE_SIZE,
                         year_range: Optional[Tuple[int, int]] = None,
                         fields_of_study: Optional[List[str]] = None,
                         publication_types: Optional[List[str]] = None,
                         sort_by: Optional[str] = None,
                         lite: bool = False) -> List[PaperInfo]:
        """按关键词检索并翻页，取回该查询最多 `total_limit` 篇。

        参数里 `fields_of_study` / `publication_types` / `sort_by` / `lite`
        是为**保持与 S2 版本同构**而保留的位置参数，OpenAlex 通道**不使用**它们：

        - `publication_types` 不用，因为类型过滤在第 4 环节本地做，检索阶段
          保持全量才符合 v2.2 的「原始检索不设条件」原则；服务端先筛会让
          「淘汰记录」里凭空少掉一批行，事后无法核对。
        - `sort_by` 不用，默认就是相关性排序，改排序会破坏可比性。

        `year_range` 若显式传入，会转成 `from_publication_date` 下界 ——
        但流水线**不会**传它（年份在第 3 环节本地筛），保留只是给单独调用留口子。
        """
        if publication_types or fields_of_study or sort_by:
            print("[OA] 提示：publication_types / fields_of_study / sort_by 在 "
                  "OpenAlex 通道下不生效，类型过滤统一在第 4 环节本地做")

        filters = []
        if year_range:
            lo, _hi = year_range
            if lo:
                filters.append(f"from_publication_date:{int(lo)}-01-01")

        entry = {"query": query, "requested": total_limit, "returned": 0,
                 "status": "ok", "note": "", "pages": 0}
        papers: Dict[str, PaperInfo] = {}
        page = 1
        max_pages = max(1, min(MAX_PAGE_DEPTH,
                               -(-int(total_limit) // PAGE_SIZE)))

        try:
            while len(papers) < total_limit and page <= max_pages:
                params = self._params(
                    search=query,
                    per_page=PAGE_SIZE,
                    page=page,
                    filter=",".join(filters) if filters else None,
                )
                payload = self._make_request(BASE_URL, params)
                self.pages_fetched += 1
                entry["pages"] = page
                results = (payload or {}).get("results") or []
                if not results:
                    entry["note"] = "该查询结果已全部取回"
                    break
                before = len(papers)
                for w in results:
                    p = parse_work(w)
                    if p.paper_id and p.paper_id not in papers:
                        papers[p.paper_id] = p
                if len(papers) == before:
                    entry["note"] = (f"第 {page} 页结果全部与已有重复，"
                                     f"已停止翻页（去重后 {len(papers)} 篇）")
                    break
                if len(results) < PAGE_SIZE:
                    entry["note"] = "该查询结果已全部取回"
                    break
                page += 1
            else:
                if len(papers) >= total_limit:
                    entry["status"] = "capped"
                    entry["note"] = (f"达到本次抓取上限 {total_limit} 篇，"
                                     f"可能仍有更多文献未取回")
                elif page > max_pages:
                    entry["status"] = "capped"
                    entry["note"] = (f"已达分页上限 {max_pages} 页"
                                     f"（平台 10000 条），可能仍有更多文献未取回")
        except (ApiUnavailableError, RequestFailedError) as e:
            entry["status"] = "failed"
            entry["returned"] = len(papers)
            entry["note"] = f"查询中断（已取回 {len(papers)} 篇）：{str(e)[:160]}"
            self.diagnostics.append(entry)
            if papers:
                self.partial_papers[query] = list(papers.values())
            raise

        entry["returned"] = len(papers)
        self.diagnostics.append(entry)
        print(f"[PAGINATED] 该查询唯一结果 {len(papers)} 篇（{entry['pages']} 页）")
        return list(papers.values())

    # ------------------------------------------------------------ 留痕

    def collected_partial(self) -> List[PaperInfo]:
        """中断前已取回的部分结果（跨查询去重）。与 S2 版语义一致。"""
        seen, out = set(), []
        for plist in self.partial_papers.values():
            for p in plist:
                if p.paper_id not in seen:
                    seen.add(p.paper_id)
                    out.append(p)
        return out

    def estimated_cost_usd(self) -> float:
        """按官方价目估算本次花费。

        两类请求价目不同，必须分开计：**搜索 `?search=` 一页 $0.001**，
        而**普通列表（如按 ID 批量取）一页只要 $0.0001**，差 10 倍。
        混在一起按搜索价算会把费用高估 —— 估算值虚高会让人误以为额度快用完了。
        """
        return round(self.pages_fetched * 0.001 + self.list_pages * 0.0001, 4)

    def search_report(self) -> Dict:
        """检索完整性汇总。字段与 S2 版保持一致，多给一项费用估算。"""
        diag = self.diagnostics
        failed = [d for d in diag if d["status"] == "failed"]
        capped = [d for d in diag if d["status"] == "capped"]
        returned = sum(d["returned"] for d in diag)
        complete = (not failed) and (not capped)

        notes = []
        if failed:
            notes.append(f"{len(failed)} 个查询失败，本次结果不完整（属部分检索）")
        if capped:
            notes.append(f"{len(capped)} 个查询达到抓取上限，可能仍有更多文献未取回")
        if not diag:
            notes.append("尚未执行任何查询")
        if returned == 0 and failed:
            notes.append("0 篇结果源于查询失败，不能据此判断该领域是否存在文献")
        elif returned == 0 and diag:
            notes.append("确实未命中任何文献（关键词层面），但不等于该领域空白，"
                         "需说明所用关键词与筛选条件")
        if not self.api_key:
            notes.append("本次使用无 key 免费额度（每天 $0.10，与同出口 IP 共享）")

        return {
            "data_source": "openalex",
            "queries_total": len(diag),
            "queries_failed": len(failed),
            "queries_capped": len(capped),
            "papers_returned": returned,
            "requests_sent": self.request_count,
            "pages_fetched": self.pages_fetched,
            "list_pages": self.list_pages,
            "estimated_cost_usd": self.estimated_cost_usd(),
            "api_key_configured": bool(self.api_key),
            "complete": complete,
            "notes": notes,
            "detail": diag,
        }

    def save_search_report(self, out_dir: str,
                           prefix: str = "检索完整性报告") -> str:
        """落盘 json + txt，返回 txt 路径。格式与 S2 版对齐。"""
        rep = self.search_report()
        os.makedirs(out_dir, exist_ok=True)

        with open(os.path.join(out_dir, f"{prefix}.json"), "w",
                  encoding="utf-8") as f:
            json.dump(rep, f, ensure_ascii=False, indent=2)

        lines = [
            "=" * 60,
            "检索完整性报告（数据源：OpenAlex）",
            "=" * 60,
            f"查询总数：{rep['queries_total']}",
            f"失败查询：{rep['queries_failed']}",
            f"达到抓取上限的查询：{rep['queries_capped']}",
            f"累计取回文献：{rep['papers_returned']} 篇",
            f"实际请求次数：{rep['requests_sent']}（搜索页 {rep['pages_fetched']} 页、"
            f"列表页 {rep['list_pages']} 页）",
            f"估算花费：${rep['estimated_cost_usd']}"
            f"（搜索 $0.001/页、列表 $0.0001/页）",
            f"是否配置 API key：{'是' if rep['api_key_configured'] else '否（用无 key 免费额度）'}",
            f"结果是否完整：{'是' if rep['complete'] else '否（存在失败或截断，属部分检索）'}",
            "-" * 60,
            "逐查询明细：",
        ]
        for d in rep["detail"]:
            extra = f" | {d['note']}" if d.get("note") else ""
            lines.append(f"  [{d['status']}] {d['query']} -> "
                         f"取回 {d['returned']}/{d['requested']}{extra}")
        if rep["notes"]:
            lines.append("-" * 60)
            lines.append("需要如实告知用户的事项：")
            for n in rep["notes"]:
                lines.append(f"  - {n}")
        lines.append("=" * 60)

        txt_path = os.path.join(out_dir, f"{prefix}.txt")
        with open(txt_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        print(f"[SAVE] 检索完整性报告: {txt_path}")
        return txt_path

    # ------------------------------------------------------------ 按 ID 取详情

    def fetch_by_ids(self, ids: List[str]) -> Dict[str, PaperInfo]:
        """按 OpenAlex ID（W123…）批量取详情，100 个一批。

        单条 `/works/W123` 是免费的，但批量走 `filter=openalex:W1|W2|...`
        更省请求（一页 $0.0001）。Phase 2 用它。
        """
        out: Dict[str, PaperInfo] = {}
        ids = [i for i in (ids or []) if i]
        for i in range(0, len(ids), 100):
            chunk = ids[i:i + 100]
            params = self._params(
                filter="openalex:" + "|".join(chunk), per_page=PAGE_SIZE)
            payload = self._make_request(BASE_URL, params)
            self.list_pages += 1
            for w in (payload or {}).get("results") or []:
                p = parse_work(w)
                if p.paper_id:
                    out[p.paper_id] = p
        return out
