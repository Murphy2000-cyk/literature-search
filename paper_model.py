# -*- coding: utf-8 -*-
"""PaperInfo：七类数据的统一载体（数据源中立）

为什么单独拆成这个文件
======================
`PaperInfo` 原先定义在 `semantic_scholar_search.py` 里。一旦要接第二个数据源
（OpenAlex），这个位置就变成了障碍：

- OpenAlex 模块去 import 它 → OpenAlex 反向依赖 S2，两者绑死；
- 不去 import，各自定义一份 → 字段必然漂移，`_rec()` 与 `PREFERRED`
  两处列定义会出现"同名不同义"的静默错误。

所以它现在中立地放在这里，两个数据源都从这里取：

    semantic_scholar_search.py  →  from paper_model import PaperInfo   （并 re-export）
    openalex_search.py          →  from paper_model import PaperInfo

新增字段的规矩（必须三处同改，漏一处列就丢）
============================================
1. 在 `PaperInfo` 里加字段并给默认值；
2. 在 `search_pipeline._rec()` 的 dict 里登记（英文键）；
3. 在 `paper_table.PREFERRED` 里登记（中文表头 + 该英文键）。

只加第 1 步会让字段算出来却写不进 Excel；只加第 3 步会取到空列。
"""
from dataclasses import dataclass
from typing import List


@dataclass
class PaperInfo:
    """论文信息（对应「数据种类清单」的七类数据）

    前 9 个字段无默认值，是两个数据源都必须给出的硬字段。
    其余带默认值，缺了不影响落盘，只影响判定精度。
    """
    paper_id: str
    title: str
    authors: List[str]
    year: int
    venue: str
    citation_count: int
    abstract: str
    doi: str
    pdf_url: str
    is_conference: bool = False
    is_journal: bool = False
    is_preprint: bool = False
    quartile: str = ""
    relevance_score: float = 0.0
    # 公开发表时间：优先数据源的精确日期（YYYY-MM-DD），缺失则空
    publication_date: str = ""
    # 刊名取自哪个字段，便于事后核查回退链走到了哪一级
    venue_source: str = ""
    # ISSN 只取自数据源自带字段，不向任何外部途径反查
    issn: str = ""
    # 关键词：S2 无此字段，由 OpenAlex 补齐；OpenAlex 源下随记录自带
    keywords: str = ""
    # 分区判定依据（jcr / xr）与状态
    zone_basis: str = ""
    zone_status: str = ""
    # 摘要来源：S2 / OpenAlex / Elsevier / PubMed / 空
    abstract_source: str = ""
    # 是否命中记录合规规则：撤稿 / 版面元素 / 记录可疑
    is_retracted: bool = False
    is_layout_record: bool = False
    is_suspicious: bool = False
    record_reasons: str = ""
    # 数据源给出的原始文献类型。OpenAlex 是受控词表（article / review /
    # conference-paper / preprint / paratext / erratum / retraction / ...）；
    # S2 源下为空（S2 只有 publicationTypes 字符串数组，走刊名正则判定）。
    record_type: str = ""
    # 本条记录来自哪个数据源：openalex / semantic_scholar。
    # 做交叉验证时，这一列是区分"两源都命中"与"只有一源命中"的依据。
    source: str = ""
