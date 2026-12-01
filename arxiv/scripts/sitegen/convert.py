from __future__ import annotations

import html as _html_mod
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from .preprocess import CITE_MARK_FMT, ZH_MARK
from .texsource import TexSource, _balanced_end, _consume_groups

_html_unescape = _html_mod.unescape

_CITE_TOKEN_RE = re.compile(r"@@CITE:([^@]+)@@")
_MATH_RE = re.compile(r'<span class="math (inline|display)">(.*?)</span>', re.S)
_IMG_RE = re.compile(r'<(?:img|embed)[^>]*?src="([^"]+)"')
# 段首 display 公式占位（div；行内公式是 span，不受影响）
_LEADING_MATH_OPEN_RE = re.compile(r'<p>((?:<div data-mid="m\d+"></div>)+)')


def _split_leading_display_math(html: str) -> str:
    """段首 display 公式占位 + 同段其余内容 → 公式独立成段。

    LaTeX 中 \end{equation} 与后文之间无空行时（共享公式惯例），pandoc 把公式与
    英文后文并成同一段 → 双语配对后公式进英文侧，中文模式被隐藏。拆分后公式
    在所有语言模式恒显（未配对内容恒显约定）。段内后续可含行内公式等标签，
    故不能用「纯文本直达 </p>」的正则。"""
    out: list[str] = []
    idx = 0
    while True:
        m = _LEADING_MATH_OPEN_RE.search(html, idx)
        if not m:
            out.append(html[idx:])
            break
        p_end = html.find("</p>", m.end())
        if p_end == -1:  # 未闭合段落：不动
            out.append(html[idx:])
            break
        rest = html[m.end() : p_end]
        if rest.strip():
            out.append(html[idx : m.end()])  # <p> + 公式占位
            out.append("</p>\n<p>")
            out.append(rest)
            out.append("</p>")
            idx = p_end + len("</p>")
        else:  # 已是独立公式段：原样保留
            out.append(html[idx : p_end])
            idx = p_end
    return "".join(out)
_TAG_NAME_RE = re.compile(r"<([a-zA-Z][a-zA-Z0-9]*)")

# pandoc LaTeX 阅读器无法解析、且对 HTML 输出无意义的定义（样式类）
_MAKEAT_RE = re.compile(r"\\makeat(?:letter|other)")
_AT_USE_RE = re.compile(r"\\@[A-Za-z@]+")
_NEWLINE_DEF_RE = re.compile(
    r"(\\(?:re|pro|e)?newcommand\*?|\\(?:re)?newenvironment\*?|\\newtheorem\*?|\\def|\\let)\s*\n\s*(?=[\\{])"
)
_BAD_DEF_RE = re.compile(
    r"\\(?:re|pro|e)?newcommand\*?\s*\{?\s*\\[A-Za-z@]*@[A-Za-z@]*"
    r"|\\(?:g|x|e)?def\s*\\[A-Za-z@]*@[A-Za-z@]*"
    r"|\\let\s*\\[A-Za-z@]*@[A-Za-z@]*"
    r"|\\(?:re|pro|e)?newcommand\*?\s*\{?\s*\\(?:abstract|endabstract)\b"
    r"|\\def\s*\\(?:abstract|endabstract)\b"
    r"|\\def\s*\\[A-Za-z@]+\s*(?=\[)"
    r"|\\(?:re)?newenvironment\s*\{zh\}"  # zh 环境定义：pandoc 会展开它而不映射 div.zh
    r"|\\def\s*\\(?:sub){0,2}section\b"  # 自定义章节命令（\@startsection 体）：pandoc 当文本展开
    r"|\\(?:After(?:Begin|End)|At(?:Begin|End)|Before(?:Begin|End))Environment\s*(?=\{)"
    r"|\\AtBeginDocument\b"
    r"|\\newtcolorbox\s*(?=\{)"
    r"|\\newcolumntype\s*(?=\{)"
    r"|\\title(?:format|spacing)\*?"
)


def _consume_stmt(src: str, pos: int, matched: str) -> int:
    """BAD_DEF 匹配后吞掉整条语句的剩余部分（按命令类型，不跨行误吞）。"""
    i = pos
    while i < len(src) and src[i] in " \t\r\n":
        i += 1
    if matched.startswith("\\let"):  # \let\@a\@b：再吞第二操作数即止
        if i < len(src) and src[i] == "\\":
            j = i + 1
            while j < len(src) and (src[j].isalpha() or src[j] in "@*") and j - i < 40:
                j += 1
            return j if j > i + 1 else i + 2
        return i
    if matched.startswith(("\\def", "\\gdef", "\\xdef", "\\edef")):  # def 族：参数文本到首个 { 的平衡组
        # 定义体常跨行（如 \def\section{\@startsection…}{…}}），不能按行截断
        window = src[i : i + 600]
        brace = None
        j = 0
        while j < len(window):
            if window[j] == "\\":
                j += 2
                continue
            if window[j] == "{":
                brace = i + j
                break
            j += 1
        if brace is not None:
            return _balanced_end(src, brace)
        nl = src.find("\n\n", i)  # 无体：退到下一段落边界
        return nl if nl != -1 else len(src)
    cap = 6 if "\\title" in matched else 4  # 其余：名字组 + 连续组参数（不吞参数文本）
    return _consume_groups(src, pos, cap, param_text=False)


_TWOCOLUMN_RE = re.compile(r"\\twocolumn\s*(?=\[)")


def _unwrap_twocolumn_arg(doc: str) -> str:
    r"""\twocolumn[ … ]（会议模板通栏 teaser 惯用法）会让 pandoc 解析失败：
    可选参数扫描吃不下参数里的环境（\begin{center} 等不到闭合 →
    expecting \end{document}）。
    \twocolumn 是纯版式命令：剥掉命令与方括号定界符、保留参数内容。
    ] 的匹配按方括号深度计数（{} 组内与转义字符不参与计数）。"""
    out: list = []
    idx = 0
    while True:
        m = _TWOCOLUMN_RE.search(doc, idx)
        if not m:
            out.append(doc[idx:])
            break
        j = m.end()
        while j < len(doc) and doc[j] in " \t\r\n":
            j += 1
        j += 1  # 跳过外层 '['（正则的 (?=\[) 只是前瞻，未消费它）
        content_start = j
        depth = 1
        brace = 0
        while j < len(doc):
            c = doc[j]
            if c == "\\":
                j += 2
                continue
            if c == "{":
                brace += 1
            elif c == "}":
                brace -= 1
            elif brace == 0 and c == "[":
                depth += 1
            elif brace == 0 and c == "]":
                depth -= 1
                if depth == 0:
                    break
            j += 1
        if j >= len(doc):  # 找不到闭合 ]：原样保留（防御）
            out.append(doc[idx : j + 1])
            idx = j + 1
            continue
        out.append(doc[idx : m.start()])
        out.append(doc[content_start : j])
        idx = j + 1
    return "".join(out)


_CAPTIONOF_RE = re.compile(r"\\captionof\s*\{((?:figure|table)\*?)\}")

_LONE_CLOSE_RE = re.compile(r"^[ \t]*\}[ \t]*$")
_COMMENT_OPEN_RE = re.compile(r"^[ \t]*%\{")  # 注释行首即 {（整块被注释的组开头）


def _neutralize_commented_open_stray_brace(doc: str) -> str:
    r"""注释块开头被注释（`%{`）而结尾 } 忘了注释的模板文物（标题区
    center 环境内实况）：TeX 容忍、pandoc 报 unexpected } expecting
    \end{center}。孤立 } 行紧跟的注释行串中存在「被注释的 {」时，该 } 是
    残余物，注释掉；{ 未注释开启的合法结构（对照组）不受影响。"""
    lines = doc.split("\n")
    for i, line in enumerate(lines):
        if not _LONE_CLOSE_RE.match(line):
            continue
        j = i - 1
        while j >= 0 and lines[j].lstrip().startswith("%"):
            if _COMMENT_OPEN_RE.match(lines[j]):
                lines[i] = "%" + line
                break
            j -= 1
    return "\n".join(lines)


def _captionof_to_float(doc: str) -> str:
    r"""浮动环境外的 \captionof{figure|table}{…}（center 内手动题注惯例）pandoc
    会把参数整个吞掉 → 题注在页面上消失。转成 [H] 浮动环境 + \caption，
    pandoc 可正常产出 figcaption。"""
    out: list = []
    idx = 0
    while True:
        m = _CAPTIONOF_RE.search(doc, idx)
        if not m:
            out.append(doc[idx:])
            break
        # re.search(doc, idx) 的 match 坐标是绝对位置——不得再加 idx（首轮 idx=0
        # 碰巧正确，第二轮起双重累加会把重写落点飞到无关正文）
        start, pos = m.start(), m.end()
        while pos < len(doc) and doc[pos] in " \t\r\n":
            pos += 1
        if pos < len(doc) and doc[pos] == "{":
            end = _balanced_group_end(doc, pos)
            grp = doc[pos + 1 : end - 1]
        else:
            grp = ""
            end = pos
        env = "figure" if m.group(1).startswith("figure") else "table"
        out.append(doc[idx:start])
        out.append(f"\\begin{{{env}}}[H]\\caption{{{grp}}}\\end{{{env}}}")
        idx = end
    return "".join(out)


def _strip_comments_in_graphics_opts(doc: str) -> str:
    r"""\includegraphics[*][可选参数] 内的 % 注释行（模板切换选项惯例）会让
    pandoc 的可选参数扫描报 unexpected（注释行不可解析）。
    注释无渲染效果：按 LaTeX 语义把参数区内未转义的 % 起注释至行尾剥除。
    \includegraphics 的可选参数不含嵌套 []，按深度取匹配 ] 即可。"""
    out: list = []
    idx = 0
    n = len(doc)
    while True:
        m = re.compile(r"\\includegraphics\*?(?=\s*\[)").search(doc, idx)
        if not m:
            out.append(doc[idx:])
            break
        j = m.end()
        while j < n and doc[j] in " \t\r\n":
            j += 1
        if j >= n or doc[j] != "[":
            out.append(doc[idx : m.end()])
            idx = m.end()
            continue
        depth, k = 0, j
        while k < n:
            c = doc[k]
            if c == "\\":
                k += 2
                continue
            if c == "[":
                depth += 1
            elif c == "]":
                depth -= 1
                if depth == 0:
                    break
            k += 1
        if k >= n:  # 找不到闭合 ]：原样保留（防御）
            out.append(doc[idx : m.end()])
            idx = m.end()
            continue
        opts = doc[j + 1 : k]
        opts = re.sub(r"(?<!\\)%[^\n]*", "", opts)
        # 注释剥除后残留的空白行同样让 pandoc 的可选参数扫描报 unexpected：
        # 选项是 key=val 列表，换行无语义，折叠成单行
        opts = re.sub(r"\s+", " ", opts).strip()
        out.append(doc[idx : j + 1])
        out.append(opts)
        idx = k
    return "".join(out)


def _sanitize_for_pandoc(doc: str) -> str:
    r"""移除/修正 pandoc 解析不了、且对 HTML 无影响的命令定义。

    1) \makeatletter/\makeatother 标记本身；
    2) 名字含 @ 的定义/\let（\renewcommand{\@notice}、\fs@ruled、\let\@a\@b 等）；
    3) etoolbox 钩子（\AfterEndEnvironment 等）与 \AtBeginDocument；
    4) \titleformat/\titlespacing（5-6 个组参数）；
    5) \newcolumntype、\newtcolorbox；
    6) abstract 环境起始宏的重定义（会让 pandoc 丢失 abstract 环境）；
    7) 带可选参数的 \def（\def\x[#1]{…}）；
    8) \newcommand/\def/\let 与名字之间夹换行（pandoc 只认同行）；
    9) 剩余的 @-命令使用（\@name）原样剥除。
    """
    doc = _unwrap_twocolumn_arg(doc)
    doc = _captionof_to_float(doc)
    doc = _strip_comments_in_graphics_opts(doc)
    doc = _neutralize_commented_open_stray_brace(doc)
    doc = _MAKEAT_RE.sub("", doc)
    out: list = []
    idx = 0
    for m in _BAD_DEF_RE.finditer(doc):
        if m.start() < idx:  # 已被上一次整段删除覆盖
            continue
        out.append(doc[idx : m.start()])
        idx = max(_consume_stmt(doc, m.end(), m.group(0)), m.end())
    out.append(doc[idx:])
    doc = "".join(out)
    doc = _NEWLINE_DEF_RE.sub(r"\1 ", doc)
    doc = _AT_USE_RE.sub("", doc)
    # \multicolumn{2}{@{}l}{…}：内层列规格含 @ 表达式会让 pandoc 的表格解析器
    # 整表退化（连正常行一起丢成段落）。@ 竖线在 HTML 表格里本来就无意义，剥掉。
    doc = re.sub(
        r"(\\multicolumn\{\d+\}\{)((?:[^{}]|\{[^{}]*\})*)(\})",
        lambda m: m.group(1) + re.sub(r"@{[^{}]*}|@|\|", "", m.group(2)).strip() + m.group(3),
        doc,
    )
    return doc


class ConvertError(Exception):
    pass


@dataclass
class MathItem:
    item_id: str
    tex: str
    display: bool


@dataclass
class ConvertResult:
    html: str
    math: list = field(default_factory=list)          # list[MathItem]
    images: list = field(default_factory=list)        # list[str] 原始路径
    warnings: list = field(default_factory=list)
    tikz_snippets: list = field(default_factory=list)  # list[{"idx":n,"snippet":str}]，html 中留 __TIKZ__n__


_TIKZ_ENV_RE = re.compile(r"\\begin\{tikzpicture\}")
_ENV_OPEN_RE = re.compile(r"\\begin\{(table)\}")
_GRAPHICS_MARKER_RE = re.compile(
    r"\\includegraphics\b|__TIKZ__|\\begin\{(?:tabular\*?|longtable\*?|NiceTabular\*?|tabularx\*?|xltabular)\}"
)
_CMD_HEAD_RE = re.compile(r"\\([a-zA-Z]+)")
# 参数组不做剥壳的命令：自身安全（内容原样交 pandoc）或由专用逻辑处理。
# 注意 sbox/savebox 不在安全清单：\sbox{\box}{IMG} 是"存图调用"，剥壳才能让图出现。
_UNWRAP_SAFE_CMDS = {
    "includegraphics", "input", "include", "usepackage", "label", "caption",
    "captionof", "ref", "eqref", "cref", "Cref", "autoref", "pageref",
    "cite", "citep", "citet", "citealp", "citeauthor", "citeyear",
    "newcommand", "renewcommand", "providecommand",
    "def", "gdef", "edef", "xdef", "let", "newsavebox", "newenvironment",
    "renewenvironment", "newtheorem", "setlength", "addtolength", "setcounter",
    "graphicspath", "usetikzlibrary",
}


def _unwrap_graphic_wrappers_once(src: str) -> str:
    r"""单遍扫描：自定义/未知命令的参数组里含 \includegraphics 或 __TIKZ__ 哨兵时，
    剥掉命令头与非图参数组、只保留含图组。pandoc 会注册并展开 figure 环境内
    \newcommand 定义（角标/存盒等包装宏），展开时参数组里的图被静默丢弃。
    嵌套包装链由调用方迭代剥。"""
    out: list[str] = []
    idx = 0
    n = len(src)
    while True:
        m = _CMD_HEAD_RE.search(src, idx)
        if not m:
            out.append(src[idx:])
            break
        cmd = m.group(1)
        pos = m.end()
        groups: list[tuple[int, int, str]] = []  # (start, end, inner)
        guard = 0
        while guard < 8:
            j = pos
            while j < n and src[j] in " \t\r\n%":
                j += 1
            if j < n and src[j] == "[":
                k = src.find("]", j)
                if k == -1:
                    break
                pos = k + 1
                guard += 1
                continue
            if j < n and src[j] == "{":
                k = _balanced_group_end(src, j)
                if k >= n:
                    break
                groups.append((j, k, src[j + 1 : k - 1]))
                pos = k
                guard += 1
                continue
            break
        if (
            cmd not in _UNWRAP_SAFE_CMDS
            and groups
            and any(_GRAPHICS_MARKER_RE.search(g) for _, _, g in groups)
        ):
            out.append(src[idx : m.start()])
            for _, _, g in groups:
                if _GRAPHICS_MARKER_RE.search(g):
                    out.append(g)
            idx = pos
        else:
            out.append(src[idx:pos])
            idx = pos
    return "".join(out)


def _unwrap_graphic_wrappers(src: str) -> str:
    """迭代剥壳至不动点（剥一层可能露出下一层包装，如 raisebox→rotatebox→图）。"""
    for _ in range(10):
        new = _unwrap_graphic_wrappers_once(src)
        if new == src:
            break
        src = new
    return src


_LONGTABLE_BEGIN_RE = re.compile(r"\\begin\{longtable\*?\}")


def longtable_to_tabular(body: str) -> str:
    r"""longtable → table+tabular。

    pandoc 解析不了 longtable 的 \endfirsthead/\endhead/\endfoot/\endlastfoot
    机制：列规格（`@{}l p{0.78\textwidth}@{}`）泄漏成字面文本、表头行重复、
    行结构全丢、不产生 <table>。转换：剥掉 caption 之后的
    head/foot 块（到 \endlastfoot 止），包成 table 浮动 + tabular，caption/label
    保留在 table 内（与普通表格同管线）。"""
    out: list[str] = []
    idx = 0
    while True:
        m = _LONGTABLE_BEGIN_RE.search(body, idx)
        if not m:
            out.append(body[idx:])
            break
        # 列规格组
        pos = m.end()
        while pos < len(body) and body[pos] in " \t\r\n":
            pos += 1
        if pos >= len(body) or body[pos] != "{":
            out.append(body[idx : m.end()])  # 无列规格：不动，跳过
            idx = m.end()
            continue
        spec_end = _balanced_group_end(body, pos)
        spec = body[pos + 1 : spec_end - 1]
        # pandoc 的列规格解析器不认 p{<含 \textwidth 等控制序列的长度>}，
        # 解析失败会整表退化为段落并泄漏列规格；HTML 由 CSS 控宽，p 列退化为 l 列即可。
        spec = re.sub(
            r"([pmb])\{[^{}]*(?:\\textwidth|\\linewidth|\\columnwidth)[^{}]*\}",
            r"\1{10cm}",
            spec,
        )
        env_name = re.match(r"\\begin\{(longtable\*?)\}", m.group(0)).group(1)
        end = _balanced_env(body, m.start(), env_name)
        inner = body[spec_end:end]
        # \end{longtable} 在 inner 末尾，剥掉
        inner = re.sub(r"\\end\{longtable\*?\}\s*$", "", inner)
        # caption + 紧随的 label（保留）；caption 行末的 \\ 剥掉
        cap = re.search(r"\\caption\{", inner)
        cap_text = ""
        body_start = 0
        if cap:
            cpos = cap.start()
            cap_end = _balanced_group_end(inner, cpos + len("\\caption"))
            cap_text = inner[cpos:cap_end]
            rest = inner[cap_end:]
            lm = re.match(r"\s*\\label\{[^}]*\}", rest)
            if lm:
                cap_text += "\n" + lm.group(0)
                rest = rest[lm.end():]
            rest = rest.lstrip()
            if rest.startswith("\\\\"):
                rest = rest[2:]
            # head/foot 块：到 \endlastfoot 为止全部剥掉，但保留 endfirsthead 里的
            # 表头行（\toprule 与 \midrule 之间）作为 tabular 首行，否则 pandoc 把
            # 第一个数据行当表头，且表头语义（Symbol | Description）丢失。
            lastfoot = rest.find("\\endlastfoot")
            head_block, inner_body = (
                rest[: lastfoot + len("\\endlastfoot")] if lastfoot != -1 else rest,
                rest[lastfoot + len("\\endlastfoot"):] if lastfoot != -1 else rest,
            )
            hm = re.search(
                r"\\toprule\s*(.*?)\\\\\s*\\midrule", head_block, re.S
            )
            header_row = hm.group(1).rstrip("\\ \n\t\r") if hm else ""
            if header_row:
                inner_body = "\\toprule\n" + header_row + " \\\\\n\\midrule\n" + inner_body.lstrip("\r\n")
        else:
            # 无 caption：head/foot 块到 \endfirsthead/\endhead/\endlastfoot 首个出现处剥
            cut = len(inner)
            for tok in ("\\endfirsthead", "\\endhead", "\\endfoot", "\\endlastfoot"):
                t = inner.find(tok)
                if t != -1:
                    cut = min(cut, t)
            inner_body = inner[cut:]
        out.append(body[idx : m.start()])
        out.append(
            "\\begin{table}[H]\n\\centering\n"
            + cap_text
            + ("\n" if cap_text else "")
            + "\\begin{tabular}{" + spec + "}\n"
            + inner_body.strip("\r\n")
            + "\n\\end{tabular}\n\\end{table}\n"
        )
        idx = end
    return "".join(out)


def _balanced_group_end(src: str, open_pos: int) -> int:
    """open_pos 指向 '{'，返回配对 '}' 之后的位置（跳过 \\{ \\}）。"""
    depth = 0
    i = open_pos
    n = len(src)
    while i < n:
        c = src[i]
        if c == "\\":
            i += 2
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return n


def _balanced_env(src: str, open_pos: int, env: str) -> int:
    """open_pos 指向 \\begin{env}，返回 \\end{env} 之后一个下标。"""
    token = "\\begin{%s}" % env
    end_token = "\\end{%s}" % env
    depth = 0
    i = open_pos
    while i < len(src):
        if src.startswith(token, i):
            depth += 1
            i += len(token)
        elif src.startswith(end_token, i):
            depth -= 1
            i += len(end_token)
            if depth == 0:
                return i
        else:
            i += 1
    return len(src)


def _extract_tikz(body: str) -> tuple[str, list[dict]]:
    """tikzpicture 与含 \\diagbox 的 table 环境 → __TIKZ__n__ 哨兵。"""
    snippets: list[dict] = []

    def extract_envs(src: str, env: str, pred=None) -> str:
        out = []
        idx = 0
        while True:
            m = re.search(r"\\begin\{%s\}" % re.escape(env), src[idx:])
            if not m:
                out.append(src[idx:])
                break
            start = idx + m.start()
            end = _balanced_env(src, start, env)
            chunk = src[start:end]
            if pred is None or pred(chunk):
                n = len(snippets)
                snippets.append({"idx": n, "snippet": chunk})
                out.append(src[idx:start] + f"__TIKZ__{n}__")
            else:
                out.append(src[idx:end])
            idx = end
        return "".join(out)

    def unwrap_resizebox_around_sentinels(src: str) -> str:
        r"""剥掉包住 __TIKZ__n__ 哨兵的 \resizebox{..}{..}{..} 包装：
        pandoc 对未知命令连参数整体丢弃，哨兵在其参数内会被静默吞掉。
        仅当平衡组内含哨兵时才剥。"""
        out = []
        idx = 0
        while True:
            m = re.search(r"\\resizebox(?!\s*[a-zA-Z])", src[idx:])
            if not m:
                out.append(src[idx:])
                break
            start = idx + m.start()
            # 三个组：两个参数组 + 内容组，逐个做平衡扫描
            pos = start + len(m.group(0))
            spans = []
            ok = True
            for _ in range(3):
                while pos < len(src) and src[pos] in " \t\r\n%":
                    pos += 1
                if pos >= len(src) or src[pos] != "{":
                    ok = False
                    break
                endpos = _balanced_group_end(src, pos)
                spans.append((pos, endpos))
                pos = endpos
            if not ok:
                out.append(src[idx : start + len(m.group(0))])
                idx = start + len(m.group(0))
                continue
            content = src[spans[2][0] + 1 : spans[2][1] - 1]
            if "__TIKZ__" in content:
                out.append(src[idx:start])
                out.append(content)
                idx = spans[2][1]
            else:
                out.append(src[idx:spans[2][1]])
                idx = spans[2][1]
        return "".join(out)

    def _has_drawable_content(chunk: str) -> bool:
        """剥掉 begin/end（含可选参数）后仍有未注释非空行才算可渲染；
        内容全被注释的环境（模板横幅残留）跳过抽取——抽取后哨兵编译必败、
        占位符又被 pandoc 静默吞掉；留原文给 pandoc 反而干净（env 消失、正文无损）。"""
        core = re.sub(r"\\begin\{tikzpicture\}(\[[^\]]*\])?", "", chunk)
        core = re.sub(r"\\end\{tikzpicture\}", "", core)
        return any(
            (s := line.strip()) and not s.startswith("%") for line in core.split("\n")
        )

    body = extract_envs(body, "tikzpicture", pred=_has_drawable_content)
    # algorithm2e 伪代码环境 pandoc 解析不了（\SetKwInOut/\Input/\For 全丢），
    # 与 tikzpicture 同路：抽哨兵独立编译成 PNG
    body = extract_envs(body, "algorithm2e")
    body = extract_envs(body, "table", pred=lambda c: "\\diagbox" in c)
    body = unwrap_resizebox_around_sentinels(body)
    body = _unwrap_graphic_wrappers(body)
    return body, snippets


def _run_pandoc(doc: str) -> str:
    p = subprocess.run(
        ["pandoc", "-f", "latex", "-t", "html", "--wrap=none", "--no-highlight", "--mathjax"],
        input=doc.encode("utf-8"),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if p.returncode != 0:
        raise ConvertError(p.stderr.decode("utf-8", "ignore")[-500:])
    return p.stdout.decode("utf-8")


def _wrap_zh_spans(html: str) -> str:
    """@@ZHSPLIT@@ 之后、所在元素闭合之前的内容包成 <span class="zh">。</p>"""
    out: list[str] = []
    idx = 0
    while True:
        i = html.find(ZH_MARK, idx)
        if i == -1:
            out.append(html[idx:])
            break
        out.append(html[idx:i])
        # 向前找哨兵所在的容器标签：跳过自闭合标签（<br /> 等）与已闭合的标签对（</a> 及其开标签）
        void_tags = {"br", "img", "embed", "hr", "input", "wbr", "meta", "link"}
        lt = html.rfind("<", 0, i)
        tag = "p"
        while lt != -1:
            seg = html[lt:]
            closed = re.match(r"</([a-zA-Z][a-zA-Z0-9]*)", seg)
            if closed:  # 闭合标签 → 连同其配对开标签整体跳过
                name = re.escape(closed.group(1))
                op = -1
                for om in re.finditer(r"<" + name + r"(?=[\s/>])", html[:lt]):
                    op = om.start()
                lt = html.rfind("<", 0, op if op != -1 else lt)
                continue
            tm = _TAG_NAME_RE.match(seg)
            if tm and tm.group(1).lower() in void_tags:
                lt = html.rfind("<", 0, lt)
                continue
            if tm:
                tag = tm.group(1)
                break
            lt = html.rfind("<", 0, lt)
        # 前向扫描配对闭合标签（容忍内部其他标签，忽略自闭合 img）
        pair_re = re.compile(r"<(/)?%s(?=[\s/>])" % re.escape(tag), re.I)
        depth = 1
        pos = i + len(ZH_MARK)
        end_open = len(html)
        for m in pair_re.finditer(html, pos):
            if m.group(1):  # closing
                depth -= 1
                if depth == 0:
                    end_open = m.start()
                    break
            else:
                depth += 1
        out.append('<span class="zh">')
        out.append(html[pos:end_open].strip())
        out.append("</span>")
        idx = end_open
    return "".join(out).replace(ZH_MARK, "")


_SECTION_TAG_RE = re.compile(r"<(/?)(section|div)((?:\s[^>]*)?)(/?)>")
_SECTION_OPEN_RE = re.compile(r"<section((?:\s[^>]*)?)>")


def _normalize_zh_sections(html: str) -> str:
    r"""pandoc 对含标题（\paragraph 等）的 zh 环境输出 <section class="zh"> 而非
    div.zh；下游配对正则只认 div.zh，整节永不配对、全模式恒显（高频形状，多篇
    文章实测命中）。把 class 含 zh 的 section 连同其平衡
    闭合一并改写为 div；footnotes 等其他 section 原样保留。"""
    out: list[str] = []
    pos = 0
    n = len(html)
    while True:
        m = _SECTION_OPEN_RE.search(html, pos)
        if not m:
            out.append(html[pos:])
            break
        attrs = m.group(1)
        if not re.search(r'class="[^"]*\bzh\b[^"]*"', attrs):
            out.append(html[pos : m.end()])
            pos = m.end()
            continue
        out.append(html[pos : m.start()])
        out.append(f"<div{attrs}>")
        # 平衡扫描：数 section/div 的开合（pandoc 输出平衡，无自闭合）
        depth = 1
        j = m.end()
        close_span = None
        while depth and j < n:
            m2 = _SECTION_TAG_RE.search(html, j)
            if not m2:
                break
            closing, tag, _attrs, selfclose = m2.group(1), m2.group(2), m2.group(3), m2.group(4)
            if not closing and not selfclose:
                depth += 1
            elif closing:
                depth -= 1
                if depth == 0:
                    close_span = (m2.start(), m2.end())
            j = m2.end()
        if close_span is None:  # 不平衡（异常输入）：原样保留
            out.append(html[m.start() : m.end()])
            pos = m.end()
            continue
        out.append(html[m.end() : close_span[0]])
        out.append("</div>")
        pos = close_span[1]
    return "".join(out)


def postprocess_html(html: str, cite_map: dict[str, int] | None) -> ConvertResult:
    warnings: list[str] = []

    # 0) 含标题的 zh 环境 → pandoc 输出 <section class="zh">（而非 div.zh），下游
    # 配对正则只认 div.zh → 整节永不配对、全模式恒显。改写为 div.zh，闭合标签
    # 按平衡深度配对；footnotes 等其他 section 不动。
    html = _normalize_zh_sections(html)

    # 1) 引用哨兵 → [n] 链接
    def cite_repl(m: re.Match) -> str:
        keys = [k.strip() for k in m.group(1).split(",")]
        if cite_map is None:
            return m.group(0)
        parts = []
        for k in keys:
            n = cite_map.get(k)
            parts.append(f'<a class="cite" href="#bib-{k}">[{n}]</a>' if n else f"[{k}]")
        return ",".join(parts)

    html = _CITE_TOKEN_RE.sub(cite_repl, html)

    # 2) 行内双语哨兵 → zh span
    html = _wrap_zh_spans(html)

    # 3) 数学占位
    math_items: list[MathItem] = []

    def math_repl(m: re.Match) -> str:
        n = len(math_items) + 1
        mid = f"m{n}"
        display = m.group(1) == "display"
        inner = m.group(2).strip()
        if inner.startswith("\\(") and inner.endswith("\\)"):
            inner = inner[2:-2]
        elif inner.startswith("\\[") and inner.endswith("\\]"):
            inner = inner[2:-2]
        # pandoc 输出的 math span 内是 HTML 转义文本：&gt; / &#39; 等会让 KaTeX 解析失败
        inner = _html_unescape(inner)
        math_items.append(MathItem(item_id=mid, tex=inner.strip(), display=display))
        tag = "div" if display else "span"
        return f'<{tag} data-mid="{mid}"></{tag}>'

    html = _MATH_RE.sub(math_repl, html)

    # 段首 display 公式拆分（详见 _split_leading_display_math docstring）
    html = _split_leading_display_math(html)

    # 4) 图片收集 + 占位 src
    images: list[str] = []

    def img_repl(m: re.Match) -> str:
        path = m.group(1)
        if path not in images:
            images.append(path)
        return m.group(0).replace(f'src="{path}"', f'src="__FIG__{path}"', 1)

    html = _IMG_RE.sub(img_repl, html)

    return ConvertResult(html=html, math=math_items, images=images, warnings=warnings)


_ABS_ENV_RE = re.compile(r"\\begin\{abstract\}(.*?)\\end\{abstract\}", re.S)


def convert_paper(tex: TexSource, cite_map: dict[str, int] | None = None) -> ConvertResult:
    body, tikz_snippets = _extract_tikz(longtable_to_tabular(tex.body))
    # abstract 环境会被 pandoc 吞进 metadata（-s 关闭时不渲染）→ 摘要丢失。
    # 单独抽出：同管道转 HTML，再回填到哨兵位置。
    abstract_parts: list = []

    def abs_repl(m: re.Match) -> str:
        inner_doc = (
            "\\documentclass{article}\n"
            + tex.macros
            + "\n\\begin{document}\n"
            + m.group(1)
            + "\n\\end{document}\n"
        )
        n = len(abstract_parts)
        abstract_parts.append(_run_pandoc(_sanitize_for_pandoc(inner_doc)))
        return f"@@ABS:{n}@@"

    body = _ABS_ENV_RE.sub(abs_repl, body)
    doc = (
        "\\documentclass{article}\n"
        + tex.macros
        + "\n\\begin{document}\n"
        + body
        + "\n\\end{document}\n"
    )
    html = _run_pandoc(_sanitize_for_pandoc(doc))
    for n, inner in enumerate(abstract_parts):
        wrapped = f'<div class="absblock">\n{inner}\n</div>'
        html = html.replace(f"<p>@@ABS:{n}@@</p>", wrapped).replace(f"@@ABS:{n}@@", wrapped)
    res = postprocess_html(html, cite_map)
    res.tikz_snippets = tikz_snippets
    return res
