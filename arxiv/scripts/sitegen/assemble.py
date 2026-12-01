from __future__ import annotations

import hashlib
import html as _html
import json
from pathlib import Path
from string import Template

_TEMPLATES = Path(__file__).parent / "templates"

_GRADIENTS = [
    "135deg,#3b6ef5,#7c4dc4",
    "150deg,#12996b,#0b5e8f",
    "150deg,#b7791f,#d5484a",
    "150deg,#7c4dc4,#d5484a",
    "150deg,#0b5e8f,#3b6ef5",
    "150deg,#5b6472,#1f2430",
]


def _esc(s: str) -> str:
    return _html.escape(s or "", quote=False)


def _placeholder(pid: str, title: str) -> str:
    g = _GRADIENTS[int(hashlib.md5(pid.encode("utf-8")).hexdigest(), 16) % len(_GRADIENTS)]
    letter = _esc(title[:1]) if title else "P"
    return f'<div class="inner"><div class="ph" style="background:linear-gradient({g});">{letter}</div></div>'


def _card(meta) -> str:
    cover_img = (
        f'<div class="inner"><img src="papers/{meta.paper_id}/assets/{_esc(meta.cover)}.jpg" '
        'loading="lazy" decoding="async" alt=""></div>'
        if meta.cover
        else _placeholder(meta.paper_id, meta.zh_title)
    )
    badge_cls = "badge" + (" cn" if meta.lang == "zh" else "")
    badge_txt = "仅中文" if meta.lang == "zh" else "双语"
    en_line = f'<div class="en">{_esc(meta.en_title)}</div>' if meta.en_title else ""
    return (
        f'<a class="book" data-id="{_esc(meta.paper_id)}" href="papers/{_esc(meta.paper_id)}/">'
        f'<div class="t"><div class="zh">{_esc(meta.zh_title)}</div>{en_line}</div>'
        f'<div class="divider"></div>'
        f'<div class="abs">{_esc(meta.abstract_zh)}</div>'
        f'<div class="imgband">{cover_img}</div>'
        f'<div class="f"><span class="id">{_esc(meta.arxiv_id or "预印本")}</span>'
        f'<span class="{badge_cls}">{badge_txt}</span></div>'
        f"</a>"
    )


def _paper_json(meta) -> dict:
    return {
        "id": meta.paper_id,
        "url": f"papers/{meta.paper_id}/",
        "zh": meta.zh_title,
        "en": meta.en_title,
        "abs": meta.abstract_zh,
        "arxiv": meta.arxiv_id or "",
        "lang": meta.lang,
        "cover": f"{meta.cover}.jpg" if meta.cover else None,
    }


def _load_template(name: str) -> str:
    return (_TEMPLATES / name).read_text(encoding="utf-8")


def build_index_html(metas: list, out_path: Path) -> None:
    cards = "\n".join(_card(m) for m in metas)
    data = {"papers": [_paper_json(m) for m in metas]}
    json_str = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    page = _load_template("index.html.tmpl").replace("__CARDS__", cards).replace(
        "__PAPER_DATA__", json_str
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(page, encoding="utf-8")


# ==================== 阅读页 ====================

import re as _re

_H_RE = _re.compile(r"<(h[1-3])((?:\s[^>]*)?)>(.*?)</\1>", _re.S)
_FIGCAP_RE = _re.compile(r"<figcaption>(.*?)</figcaption>", _re.S)
# display 公式占位符本身是 <div data-mid="mN"></div>：防回溯捕获 (?!</div>) 会在
# 占位符自闭合处硬停，含 display 公式的定理/段落永远配不上对（EN/ZH 副本双双
# 恒显即中英错乱）；ZH 侧更会把占位符的
# </div> 误当 zh div 闭合，截断出未闭合 div。捕获把占位符当原子 token 放行。
_MATH_PH_TOKEN = r'<div data-mid="m\d+"></div>'
# zh 容器开标签：pandoc 对含标题的 zh 环境输出 <section class="zh">，归一化为
# <div id="…" class="zh">（id 随 section 而来）→ 不得硬编码字面 <div class="zh">
# （该形状在多篇文章中高频出现，硬编码会让配对全部失效）。\bclass="zh" 不会误匹配 zhblock。
_ZH_OPEN = r'<div[^>]*\bclass="zh"[^>]*>'
_PAIR_RE = _re.compile(
    r"<(p|div|ul|ol)((?:\s[^>]*)?)>((?:" + _MATH_PH_TOKEN + r"|(?!</\1>).)*?)</\1>"
    r"\s*" + _ZH_OPEN + r"((?:" + _MATH_PH_TOKEN + r"|(?!</div>).)*?)</div>",
    _re.S,
)
# 包装形状（外层 div 内 EN 为完整原子 div + 相邻 div.zh 内也是原子 div，如自定义
# 盒子宏展开的 minipage>tcolorbox + div.zh>tcolorbox）：通用 _PAIR_RE 会把内层闭合当锚闭合，
# zhblock 嵌进 enz 内部 → 语言模式选择器（.pair > .zhblock）失效。此规则整体吃掉
# 外层锚的闭合，产出 zhblock 为 pair 直接子级的平衡结构；须先于 _PAIR_RE 执行。
_WRAP_PAIR_RE = _re.compile(
    r"<div((?:\s[^>]*)?)>((?:\s*<div[^>]*>(?:" + _MATH_PH_TOKEN + r"|(?!</div>).)*?</div>\s*)+?)"
    + _ZH_OPEN + r"((?:\s*<div[^>]*>(?:" + _MATH_PH_TOKEN + r"|(?!</div>).)*?</div>\s*)+?)</div>\s*</div>",
    _re.S,
)
# 兄弟块形状（EN 块级 div 含嵌套子 div，如 pandoc 的 algorithm>algorithmic，其后
# div.zh 是**兄弟**而非内层——双语源把整个 algorithm 环境复制进 \begin{zh} 的产物）：
# _PAIR_RE 防回溯捕获止于内层 </div>、_WRAP_PAIR_RE 只认 div.zh 在外层内部，兄弟
# 形状无人认领 → ZH 副本恒显。须先于 _PAIR_RE 执行。
_SIB_BLOCK_PAIR_RE = _re.compile(
    r"<div((?:\s[^>]*)?)>((?:\s*<div[^>]*>(?:" + _MATH_PH_TOKEN + r"|(?!</div>).)*?</div>\s*)+?)</div>"
    r"\s*" + _ZH_OPEN + r"((?:\s*<div[^>]*>(?:" + _MATH_PH_TOKEN + r"|(?!</div>).)*?</div>\s*)+?)</div>",
    _re.S,
)
# 平行双盒形状（附录示例盒惯用法）：EN 盒与 ZH 盒是两个相邻的
# center>tcolorbox，中文盒**没有** \begin{zh} 标记
# → 无 div.zh 可配，两盒恒显即中英错乱。相邻双盒「前盒无 CJK + 后盒有 CJK」
# 自动配对；盒内可能含 display 公式占位符（div），捕获放行原子 token。
_TWIN_BOX_RE = _re.compile(
    r'<div class="center">\s*<div class="tcolorbox">((?:' + _MATH_PH_TOKEN + r"|(?!</div>).)*?)</div>\s*</div>"
    r'\s*<div class="center">\s*<div class="tcolorbox">((?:' + _MATH_PH_TOKEN + r"|(?!</div>).)*?)</div>\s*</div>",
    _re.S,
)
_CJK_RE = _re.compile(r"[一-鿿]")


def _twin_box_repl(m: "_re.Match", build_pair) -> str:
    b1, b2 = m.group(1), m.group(2)
    t1, t2 = _strip_tags(b1), _strip_tags(b2)
    if _CJK_RE.search(t1) or not _CJK_RE.search(t2):
        return m.group(0)  # 非双盒（前盒已含中文 / 后盒非中文）不动
    # 盒内含嵌套 div 时捕获可能截断，平衡校验兜底
    for b in (b1, b2):
        if b.count("<div") != b.count("</div>"):
            return m.group(0)
    return build_pair("div", "", f'<div class="center"><div class="tcolorbox">{b1}</div></div>',
                      f'<div class="center"><div class="tcolorbox">{b2}</div></div>')


# zh 环境只含 \footnotetext 等脚注类命令时 pandoc 产出空 div.zh（脚注内容走脚注区）：
# 空配对噪声，配对前丢弃。
_EMPTY_ZH_DIV_RE = _re.compile(_ZH_OPEN + r'\s*</div>')
# 块序列配对（EN 多段 p / 段落级标题节）：EN 块序列（p 或
# h4-h6，允许混合）+ div.zh 内块序列。_PAIR_RE 只能锚定最后一个 EN 块（前面
# 段落裸露恒显），ZH 侧整体吞进 p.zhblock 会产出 p 嵌套（非法 HTML → 浏览器
# 隐式闭合把内层段落拆出语言容器）。等量且型别序列一致 → 逐段 1:1（p 对走
# enp/zhblock；标题对包 enz/zhblock div——pair 的 h4 子级没有语言隐藏规则，必
# 须用容器）；否则整体打包 div.enz + div.zhblock。须先于 _PAIR_RE 执行。
#
# 实现用线性标签扫描而非正则：正则版本存在换行盲区，且 token 分支与通配重叠、
# p/h4 交替序列会让懒惰捕获指数回溯（整页构建挂死）。标签扫描 O(n)，行为契约
# 由同一组测试钉住（含性能回归测试）。
_UNIT_KINDS = ("p", "h4", "h5", "h6")
_TAG_SCAN_RE = _re.compile(r"<(/?)(p|h[4-6]|div)((?:\s[^>]*)?)(/?)>")
_ZH_DIV_OPEN_RE = _re.compile(r'<div[^>]*\bclass="zh"[^>]*>')


def _bulk_pair_sub(html: str, build_pair) -> str:
    # 单遍建标签表 + 开闭配对（p/h4-h6 无嵌套，栈配对即可；div 独立计深）
    tags: list = []  # (pos, end, is_close, kind, attrs)
    match_of: dict = {}  # close 标签下标 -> open 标签下标（unit 专用）
    close_of: dict = {}  # open 标签下标 -> close 标签下标
    stacks: dict = {}
    for m in _TAG_SCAN_RE.finditer(html):
        is_close, kind, attrs, selfclose = m.group(1) == "/", m.group(2), m.group(3), m.group(4) == "/"
        idx = len(tags)
        tags.append((m.start(), m.end(), is_close, kind, attrs))
        if selfclose:
            continue
        if is_close:
            st = stacks.get(kind)
            if st:
                oi = st.pop()
                match_of[idx] = oi
                close_of[oi] = idx
        else:
            stacks.setdefault(kind, []).append(idx)

    out: list = []
    read = 0
    pos = 0
    n = len(tags)
    while True:
        zm = _ZH_DIV_OPEN_RE.search(html, pos)
        if not zm:
            out.append(html[read:])
            break
        # zh div 在标签表中的下标
        zi = None
        for idx in range(n):
            t = tags[idx]
            if t[0] == zm.start():
                zi = idx
                break
        if zi is None:  # 理论不可达；防御性跳过
            pos = zm.end()
            continue
        # zh div 的平衡闭合（标签表 div 计深）
        depth = 1
        k = zi + 1
        while k < n and depth:
            t = tags[k]
            if t[3] == "div":
                depth += -1 if t[2] else 1
            if depth == 0:
                break
            k += 1
        if k >= n or depth != 0:  # 不平衡：跳过
            pos = zm.end()
            continue
        zh_close = tags[k]
        zh_inner = html[zm.end() : zh_close[0]]

        # EN 侧：从 zh div 起点向前收集连续 unit run
        run: list = []  # (open_idx, close_idx) 反序累积
        prev_pos = zm.start()
        k2 = zi - 1
        while k2 >= 0:
            t = tags[k2]
            if (
                t[2]
                and t[3] in _UNIT_KINDS
                and k2 in match_of
                and html[t[1] : prev_pos].strip() == ""
            ):
                oi = match_of[k2]
                run.append((oi, k2))
                prev_pos = tags[oi][0]
                k2 = oi - 1
            else:
                break
        if not run:
            # 无 EN 序列：本 zh div 交给后续规则（_PAIR_RE 等）
            pos = zm.end()
            continue
        run.reverse()

        # ZH 侧：zh div 开标签后连续 unit 序列（隙间只容空白）
        zh_units: list = []
        k3 = zi + 1
        prev2 = zm.end()
        while k3 < k:
            t = tags[k3]
            if (
                not t[2]
                and t[3] in _UNIT_KINDS
                and k3 in close_of
                and html[prev2 : t[0]].strip() == ""
            ):
                ci = close_of[k3]
                zh_units.append((k3, ci))
                prev2 = tags[ci][1]
                k3 = ci + 1
            else:
                break
        zh_units_cover = bool(zh_units) and html[prev2 : zh_close[0]].strip() == ""

        first_start = tags[run[0][0]][0]
        kinds_match = zh_units_cover and len(run) == len(zh_units) and all(
            tags[a][3] == tags[c][3] for (a, _), (c, _) in zip(run, zh_units)
        )
        if kinds_match:
            parts = []
            for (oi, ci), (zo, zc) in zip(run, zh_units):
                ek, ea = tags[oi][3], tags[oi][4]
                en_inner = html[tags[oi][1] : tags[ci][0]]
                zh_inner_u = html[tags[zo][1] : tags[zc][0]]
                if ek == "p":
                    parts.append(build_pair("p", "", en_inner, zh_inner_u))
                else:
                    parts.append(
                        f'<div class="pair"><div class="enz"><{ek}{ea}>{en_inner}</{ek}></div>'
                        f'<div class="zhblock"><{ek}>{zh_inner_u}</{ek}></div></div>'
                    )
            built = "".join(parts)
        else:
            en_all = html[first_start : zm.start()]
            built = None
            # 挂起式段落（\paragraph{CN标题}正文）：EN 侧被公式等夹断导致型别
            # 不齐而打包时，zh_inner 以 h4-h6 标题开头须拆成「标题 zhblock +
            # 正文 zhblock」两个 pair 直接子级——产物区域与源侧（标题载体 +
            # 正文载体）一一对应，审计门禁方可对齐；CSS 选择器 .pair > .zhblock
            # 仍命中（标题与正文都随语言模式隐藏）。
            m_h = _re.match(r"\s*(<h[4-6](?:\s[^>]*)?>.*?</h[4-6]>)", zh_inner, _re.S)
            if m_h and zh_inner[m_h.end() :].strip():
                built = (
                    f'<div class="pair"><div class="enz">{en_all}</div>'
                    f'<div class="zhblock">{m_h.group(1)}</div>'
                    f'<div class="zhblock">{zh_inner[m_h.end() :]}</div></div>'
                )
            elif m_h:
                built = (
                    f'<div class="pair"><div class="enz">{en_all}</div>'
                    f'<div class="zhblock">{zh_inner}</div></div>'
                )
            if built is None:
                built = (
                    f'<div class="pair"><div class="enz">{en_all}</div>'
                    f'<div class="zhblock">{zh_inner}</div></div>'
                )
        out.append(html[read:first_start])
        out.append(built)
        read = zh_close[1]
        pos = read
    return "".join(out)


_INLINE_PAIR_RE = _re.compile(
    # zh 捕获组除哨兵外不得跨 </span>/</p>（配合 _mask_math_placeholders：占位符
    # 已改写为无尖括号哨兵，首个 </span> 必是 zh span 自身闭合）；惰性 (.*?)
    # 在「zh 闭合与容器闭合间夹 </em> 等标签」时会回溯吞掉后续段落直到下一个
    # </span></p>。尾部容忍任意个夹层闭合标签。
    r"<(p|li)>((?:(?!</\1>).)*?)<br\s*/?>\s*(?:<[a-zA-Z][a-zA-Z0-9]*>\s*)*<span class=\"zh\">((?:(?!</span>|</p>).)*?)</span>"
    r"(?:\s*</[a-zA-Z][a-zA-Z0-9]*>)*\s*</\1>",
    _re.S,
)
_LI_PAIR_RE = _re.compile(
    r"<li>\s*(?:<p>((?:(?!</p>).)*?)</p>|((?:(?!</li>).)*?))</li>\s*"
    r"<li>\s*<div class=\"zh\">(.*?)</div>\s*</li>",
    _re.S,
)
_MATH_PH_RE = _re.compile(r'<(span|div) data-mid="(m\d+)"></\1>')
_MATH_PH_MASK_RE = _re.compile(r"\x00M(span|div):(\w+)\x00")


def _mask_math_placeholders(html: str) -> str:
    """行内配对前置步骤：公式占位符（自带 </span>/</div> 闭合）改写为无尖括号
    哨兵，使 _INLINE_PAIR_RE 的 zh 捕获组「不跨 </span>」语义精确成立——否则
    占位符闭合会被误当 zh span 闭合，回溯吞掉后续段落。"""
    return _MATH_PH_RE.sub(lambda m: f"\x00M{m.group(1)}:{m.group(2)}\x00", html)


def _unmask_math_placeholders(html: str) -> str:
    return _MATH_PH_MASK_RE.sub(
        lambda m: f'<{m.group(1)} data-mid="{m.group(2)}"></{m.group(1)}>', html
    )
_FIG_PH_RE = _re.compile(r"<(img|embed)[^>]*?src=\"__FIG__([^\"]+)\"[^>]*/?>")
_ZH_SPAN_RE = _re.compile(r"<span class=\"zh\">(.*?)</span>", _re.S)


def _strip_bare_p(zh: str) -> str:
    r"""zh 捕获是单个裸 <p>…</p> 段时剥壳取内文；嵌套块捕获（_PAIR_RE 惰性止于
    内层 </div>，以内层 </p> 结尾）必须原样保留 —— 尾部粗暴剥除会吃掉内层闭合
    标签，zhblock 内 <p> 无闭合 → 浏览器隐式收口拆散 DOM。"""
    m = _re.fullmatch(r"\s*<p(?:\s[^>]*)?>(.*)</p>\s*", zh, _re.S)
    if m and "<p" not in m.group(1) and "</p" not in m.group(1):
        return m.group(1)
    return zh


def _strip_tags(s: str) -> str:
    return _re.sub(r"<[^>]+>", "", s).strip()


def _zen_wrap(inner: str) -> str:
    """标题/图注内：英文部分包 <span class="zen">（lang-zh 隐藏），zh span 保持。
    无 zh span 时整体原样返回；已有 zen 包裹时幂等返回（防双层嵌套）。"""
    if '<span class="zen">' in inner:
        return inner
    zm = _ZH_SPAN_RE.search(inner)
    if not zm:
        return inner
    leading = inner[: zm.start()]
    return f'<span class="zen">{leading}</span>{inner[zm.start():]}'


def make_toc(html: str) -> tuple[list, str]:
    """h1-h3 注入 sec-N id、加章节序号并提取中英文本；返回 (目录项列表, 新 html)。"""
    toc: list = []
    counter = {"n": 0}
    sec = {"h1": 0, "h2": 0, "h3": 0}

    def repl(m: "_re.Match") -> str:
        counter["n"] += 1
        sid = f"sec-{counter['n']}"
        attrs = _re.sub(r'\s*id="[^"]*"', "", m.group(2) or "")
        inner = m.group(3)
        zm = _ZH_SPAN_RE.search(inner)
        if zm:
            zh_text = _strip_tags(zm.group(1))
            en_text = _strip_tags(inner[: zm.start()])
        else:
            zh_text = _strip_tags(inner)
            en_text = ""
        # 章节序号：h1→1，h2→1.1，h3→1.1.1（层级进位清零）
        tag = m.group(1)
        sec["h1" if tag == "h1" else ("h2" if tag == "h2" else "h3")] += 1
        sec["h2"] = 0 if tag == "h1" else sec["h2"]
        sec["h3"] = 0 if tag in ("h1", "h2") else sec["h3"]
        num = str(sec["h1"]) if tag == "h1" else (
            f"{sec['h1']}.{sec['h2']}" if tag == "h2" else f"{sec['h1']}.{sec['h2']}.{sec['h3']}"
        )
        toc.append({"id": sid, "zh": zh_text, "en": en_text, "num": num})
        return (
            f'<{tag}{attrs} id="{sid}"><span class="secnum">{num} </span>'
            f"{_zen_wrap(inner)}</{tag}>"
        )

    return toc, _wrap_h46(_H_RE.sub(repl, html))


_H46_RE = _re.compile(r"<(h[4-6])((?:\s[^>]*)?)>(.*?)</\1>", _re.S)


def _wrap_h46(html: str) -> str:
    r"""h4-h6 段落级标题（\paragraph 惯用法）同样双语：EN 半截包 span.zen（zh 模式
    隐藏）；span.zh 由通用 CSS 规则处理。不进目录、不编号（无包裹时 zh 模式 EN
    半截恒显、en 模式 ZH 半截恒显）。"""
    return _H46_RE.sub(
        lambda m: f"<{m.group(1)}{m.group(2) or ''}>{_zen_wrap(m.group(3))}</{m.group(1)}>",
        html,
    )


def _postprocess_reader_html(html: str, figmap: dict, mathmap: dict, fig_prefix: str = "assets/") -> str:
    # 图注 zen 包裹 + 编号：编号按前置 figure 元素数（含无 caption 的 tikz figure 占号），与正文引用一致
    fig = {"n": 0}

    def figcap_repl(m: "_re.Match") -> str:
        n = html[: m.start()].count("<figure") or 1
        inner = _zen_wrap(m.group(1))
        inner = _re.sub(r'<span class="zen">', f'<span class="zen">Figure {n}: ', inner, count=1)
        inner = _re.sub(r'<span class="zh">', f'<span class="zh">图 {n}：', inner, count=1)
        return f"<figcaption>{inner}</figcaption>"

    html = _FIGCAP_RE.sub(figcap_repl, html)

    # 表题编号
    tab = {"n": 0}
    tab_cap_re = _re.compile(r"<caption>(.*?)</caption>", _re.S)

    def tabcap_repl(m: "_re.Match") -> str:
        tab["n"] += 1
        n = tab["n"]
        inner = _zen_wrap(m.group(1))
        inner = _re.sub(r'<span class="zen">', f'<span class="zen">Table {n}: ', inner, count=1)
        inner = _re.sub(r'<span class="zh">', f'<span class="zh">表 {n}：', inner, count=1)
        if '<span class="zen">' not in inner:  # 纯中文/纯英文表题
            inner = f'<span class="zen">Table {n}: </span><span class="zh">表 {n}：</span>{inner}'
        return f"<caption>{inner}</caption>"

    html = tab_cap_re.sub(tabcap_repl, html)

    # 双语配对：块级（p/div/ul + div.zh 相邻）→ pair；en 容器：p→enp，其余→div.enz
    def _build_pair(tag: str, attrs: str, en: str, zh: str) -> str:
        zh = _strip_bare_p(zh.strip())
        if tag != "p":
            en_html = f"<{tag}{attrs}>{en}</{tag}>"
            open_tag, close_tag = '<div class="enz">', "</div>"
        else:
            en_html = en
            open_tag, close_tag = '<p class="enp">', "</p>"
        # zh 侧若仍是块级内容（tcolorbox/minipage/列表/多段 p）→ zhblock 用 div 包裹：
        # p 内嵌块级元素会被浏览器拆散 DOM，中文内容逃出语言切换控制
        if zh.startswith(("<div", "<ul", "<ol", "<p")):
            zh_open, zh_close = '<div class="zhblock">', "</div>"
        else:
            zh_open, zh_close = '<p class="zhblock">', "</p>"
        return f'<div class="pair">{open_tag}{en_html}{close_tag}{zh_open}{zh}{zh_close}</div>'

    def pair_repl(m: "_re.Match") -> str:
        return _build_pair(m.group(1), m.group(2) or "", m.group(3), m.group(4))

    def wrap_repl(m: "_re.Match") -> str:
        # 包装形状：锚恒为 div，分组 (attrs, EN, ZH)
        return _build_pair("div", m.group(1) or "", m.group(2), m.group(3))

    html = _EMPTY_ZH_DIV_RE.sub("", html)
    html = _WRAP_PAIR_RE.sub(wrap_repl, html)
    html = _SIB_BLOCK_PAIR_RE.sub(wrap_repl, html)
    html = _TWIN_BOX_RE.sub(lambda m: _twin_box_repl(m, _build_pair), html)
    html = _bulk_pair_sub(html, _build_pair)
    html = _PAIR_RE.sub(pair_repl, html)

    # 列表项交错双语（EN li + 相邻 div.zh li）→ 合并为单 li 内 pair
    def li_pair_repl(m: "_re.Match") -> str:
        en = (m.group(1) if m.group(1) is not None else m.group(2) or "").strip()
        zh = (m.group(3) or "").strip()
        zh = _strip_bare_p(zh)
        return f'<li><div class="pair"><p class="enp">{en}</p><p class="zhblock">{zh}</p></div></li>'

    html = _LI_PAIR_RE.sub(li_pair_repl, html)

    # 行内双语（EN<br/><span.zh>ZH</span> 同容器）→ 标准 pair，两种语言可独立切换
    def inline_pair_repl(m: "_re.Match") -> str:
        tag, en, zh = m.group(1), m.group(2).strip(), m.group(3).strip()
        en = _re.sub(r"<br\s*/?>\s*$", "", en)
        pair = f'<div class="pair"><p class="enp">{en}</p><p class="zhblock">{zh}</p></div>'
        if tag == "li":
            return f"<li>{pair}</li>"
        return pair

    html = _INLINE_PAIR_RE.sub(inline_pair_repl, _mask_math_placeholders(html))
    html = _unmask_math_placeholders(html)

    # 脚注 li 按语言分类（fzh/fzen）：混语言脚注区在
    # 语言模式下整条隐藏。li 级加类而非包裹 span——保留锚点 id、不产生非法嵌套；
    # 隐藏规则在 site.css。仅处理脚注 li（id="fnN"），普通列表不动。
    def fn_li_repl(m: "_re.Match") -> str:
        attrs, inner = m.group(1), m.group(2)
        if "class=" in attrs:
            return m.group(0)
        text = _strip_tags(inner)
        cjk = len(_CJK_RE.findall(text))
        en_runs = len(_re.findall(r"[A-Za-z]{4,}", text))
        if cjk > 10 and cjk >= en_runs:
            cls = "fzh"
        elif en_runs >= 8 and cjk <= 10:
            cls = "fzen"
        else:
            return m.group(0)
        return f'<li{attrs} class="{cls}">{inner}</li>'

    html = _re.sub(
        r'<li((?:\s[^>]*)?id="fn\d+"(?:\s[^>]*)?)>((?:(?!</li>).)*?)</li>',
        fn_li_repl,
        html,
        flags=_re.S,
    )

    # 图片映射；缺失 → 占位
    def fig_repl(m: "_re.Match") -> str:
        path = m.group(2)
        mapped = figmap.get(path, f"__MISSING__:{path}")
        if mapped.startswith("__MISSING__"):
            return '<div class="fig-missing">插图缺失，请参考原文 PDF</div>'
        return f'<img class="imgzoom" src="{fig_prefix}{mapped}" alt="">'

    html = _FIG_PH_RE.sub(fig_repl, html)

    # tikz 占位：有编译产物→图，无→figure 壳内提示（占住编号，避免后续图错位）
    def tikz_repl(m: "_re.Match") -> str:
        mapped = figmap.get(m.group(0))
        if mapped:
            return f'<figure class="paperfig"><img class="imgzoom" src="{fig_prefix}{mapped}" alt=""></figure>'
        return (
            '<figure class="paperfig figmissing"><div class="fig-missing">'
            "矢量图未能转换，请参考原文 PDF</div></figure>"
        )

    html = _re.sub(r"__TIKZ__\d+__", tikz_repl, html)

    # 公式占位
    html = _MATH_PH_RE.sub(
        lambda m: mathmap.get(m.group(2), m.group(0)), html
    )

    # 表格统一样式类（site.css 的 table.data-table）
    html = _re.sub(r"<table(?![^>]*\bclass=)", '<table class="data-table"', html)
    # 表格自适应宽度：.tblwrap 占满列宽并承接超宽横向滚动，表格本体 width:100% 撑满
    html = _re.sub(
        r'(<table class="data-table".*?</table>)', r'<div class="tblwrap">\1</div>', html, flags=_re.S
    )
    return html


def build_paper_html(
    paper, meta, conv, figmap: dict, mathmap: dict, refs_html: str, out_path: Path,
    fig_prefix: str = "assets/", template: str = "paper.html.tmpl",
) -> None:
    toc, body_html = make_toc(conv.html)
    body_html = _postprocess_reader_html(body_html, figmap, mathmap, fig_prefix)
    # 摘要标题：正文 absblock 前插入不编号的 摘要/Abstract 标题，目录首项可跳转
    if '<div class="absblock">' in body_html:
        body_html = body_html.replace(
            '<div class="absblock">',
            '<h2 id="sec-abs"><span class="zen">Abstract</span><span class="zh">摘要</span></h2>\n'
            '<div class="absblock">',
            1,
        )
        toc = [{"id": "sec-abs", "zh": "摘要", "en": "Abstract", "num": ""}] + toc
    if refs_html:
        refs_block = (
            '\n<h2 id="sec-refs"><span class="zen">References</span>'
            '<span class="zh">参考文献</span></h2>\n' + refs_html
        )
        toc = toc + [{"id": "sec-refs", "zh": "参考文献", "en": "References", "num": ""}]
    else:
        refs_block = ""
    toc_html = "\n".join(
        f'<a href="#{t["id"]}"><span class="tzrow"><span class="tnum">{_esc(t.get("num", ""))}</span>'
        f'<span class="tzh">{_esc(t["zh"])}</span></span>'
        + (f'<span class="ten">{_esc(t["en"])}</span>' if t["en"] else "")
        + "</a>"
        for t in toc
    )
    if meta.lang == "zh":
        seg = '<span class="on" data-m="zh">中文</span><span data-m="en">English</span><span data-m="bi">双语</span>'
        lang_class, seg_disabled = "lang-zh", " disabled"
    else:
        # 顺序：中文、English、双语；双语论文默认中文模式
        seg = '<span class="on" data-m="zh">中文</span><span data-m="en">English</span><span data-m="bi">双语</span>'
        lang_class, seg_disabled = "lang-zh", ""
    page = (
        _load_template(template)
        .replace("__TITLE__", _esc(meta.zh_title or meta.paper_id))
        .replace(
            "__TITLE_HTML__",
            (
                f'<span class="zen">{_esc(meta.en_title)}</span>' if getattr(meta, "en_title", "") else ""
            )
            + f'<span class="zh">{_esc(meta.zh_title or meta.paper_id)}</span>',
        )
        .replace("__LANG_CLASS__", lang_class)
        .replace("__TOC__", toc_html)
        .replace("__SEG__", seg)
        .replace("__BODY__", body_html)
        .replace("__REFS_BLOCK__", refs_block)
    )
    if seg_disabled:
        page = page.replace('class="seg" id="langseg"', f'class="seg{seg_disabled}" id="langseg"')
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(page, encoding="utf-8")
    # 双语完整性审计（方案一）：C3 产物 zh 载体 ↔ HTML zh 区域多重集比对，
    # 丢失/截断/重复在构建期响亮失败（test_bilingual_audit 钉住契约）
    from .bilingual_audit import audit_or_raise

    audit_or_raise(paper, page)
