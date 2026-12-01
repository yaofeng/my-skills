from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from .preprocess import ZH_MARK, mark_zhstyle
from .texsource import TexSource, _flatten, find_main_tex, load_tex

_COVER_PRIORITY = ["teaser", "pipeline", "framework", "overview", "architecture", "graphical"]
_IMAGE_EXTS = {".pdf", ".png", ".jpg", ".jpeg"}
_STRIP_CMDS = [
    "textbf",
    "textit",
    "textsc",
    "texttt",
    "textrm",
    "textsf",
    "mathbf",
    "mathit",
    "mathrm",
    "emph",
    "underline",
    "text",
]
# 这些命令连参数一起丢弃（参数是排版/图片指令，不是标题文本）
_DROP_WITH_ARGS = {
    "includegraphics",
    "raisebox",
    "vspace",
    "hspace",
    "vskip",
    "hskip",
    "setlength",
    "rule",
    "scalebox",
    "resizebox",
    "rotatebox",
    "input",
    "include",
    "label",
    "cite",
    "ref",
    "eqref",
}
# 清洗后必须保留的哨兵类命令（后续 mark_zhstyle 依赖）
_KEEP_CMDS = {"zhstyle"}


@dataclass
class PaperMeta:
    paper_id: str
    zh_title: str
    en_title: str
    abstract_zh: str
    abstract_en: str
    arxiv_id: str | None
    lang: str  # "bi" | "zh"
    cover: str | None  # 封面图 stem（assets 内 <stem>.png）；None=占位渐变


def _balanced_group(src: str, brace_pos: int) -> str:
    depth = 0
    i = brace_pos
    start = brace_pos + 1
    while i < len(src):
        c = src[i]
        if c == "\\":
            i += 2
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return src[start:i]
        i += 1
    return src[start:]


def _strip_comment_lines(src: str) -> str:
    """去掉整行注释（行首可有空白）。"""
    kept = []
    for line in src.split("\n"):
        ls = line.lstrip()
        if ls.startswith("%"):
            continue
        kept.append(line)
    return "\n".join(kept)


def _find_uncommented(src: str, marker: str) -> int | None:
    idx = 0
    while True:
        i = src.find(marker, idx)
        if i == -1:
            return None
        start = src.rfind("\n", 0, i) + 1
        j = start
        commented = False
        while j < i:
            c = src[j]
            if c == "\\":
                j += 2
                continue
            if c == "%":
                commented = True
                break
            j += 1
        if not commented:
            return i
        idx = i + 1


def _extract_title(src: str) -> str | None:
    pos = _find_uncommented(src, "\\title")
    if pos is None:
        return None
    m = re.compile(r"\\title\s*(?:\[[^\]]*\])?\s*\{").search(src, pos)
    if not m or m.start() != pos:
        # 允许 \title 与 { 之间有空白：从 pos 处重新匹配
        m = re.compile(r"\\title\s*(?:\[[^\]]*\])?\s*\{").search(src, pos)
    if not m:
        return None
    return _balanced_group(src, m.end() - 1)


def _resolve_title_macros(text: str, full: str) -> str:
    r"""把导言区无参文本宏（\newcommand{\name}{纯文本}）代入标题。
    消费 `\name` 后紧跟的空组 `{}`（LaTeX 惯例 `\modelname{}：`）。"""
    defs: dict[str, str] = {}
    for m in re.finditer(
        r"\\(?:re|pro)?newcommand\*?\s*\{?\\([A-Za-z]+)\}?(?:(?!\{)\s*\[\d\])?\s*\{", full
    ):
        name = m.group(1)
        try:
            body = _balanced_group(full, m.end() - 1)
        except Exception:
            continue
        if "#" in body or "\\" in body:
            continue  # 带参数或格式宏（内嵌命令）不代（保守）
        if name in _KEEP_CMDS:
            continue  # zhstyle 是双语哨兵，代入即毁掉中英切分
        defs[name] = body
    if not defs:
        return text
    for name in sorted(defs, key=len, reverse=True):
        text = re.sub(r"\\" + name + r"(?![a-zA-Z])(?:\s*\{\})?", lambda m, b=defs[name]: b, text)
    return text


def _clean_latex_text(s: str) -> str:
    r"""标题 LaTeX → 纯文本。逐 token 处理，规则：
    - \texorpdfstring{A}{B} → A（可嵌套，迭代）；
    - 丢弃类命令（\includegraphics、\vspace…）连可选参数与组参数一起删；
    - \textbf{…} 等包装命令 → 保留内层；其余 \cmd{…}（\center、\boldtitle）→ 解组保留内层；
    - \cmd[opt]（\boldtitle[G]uided）→ 丢命令名，保留 [G] 及其后文本；
    - 孤立 \cmd（\kimilogo、\Large、\zhstyle 除外）→ 删除；
    - \\、~ → 空格；残余花括号剥除。"""
    prev = None
    while prev != s:
        prev = s
        s = re.sub(r"\\texorpdfstring\s*\{((?:[^{}]|\{[^{}]*\})*)\}\s*\{[^{}]*\}", r"\1", s)
    out = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c == "\\":
            m = re.match(r"\\([a-zA-Z]+)\*?", s[i:])
            if not m:
                if i + 1 < n and s[i + 1] != "\\":
                    out.append(s[i + 1])  # \& 等转义：留字符
                    i += 2  # 漏进位会让 \&、\ 等转义死循环（标题含转义符时曾挂死全量测试）
                else:
                    out.append(" ")  # \\ → 空格
                    i += 2
                    # \\[2pt] 等换行后的间距参数一并吞掉
                    if i < n and s[i] == "[":
                        close = s.find("]", i)
                        if close != -1:
                            i = close + 1
                continue
            name = m.group(1)
            j = i + m.end()
            # 预读收集紧随的可选参数 [..] 与组参数 {..}：仅在实际消费参数时才越过空白
            opts: list[str] = []
            groups: list[str] = []
            while True:
                k = j
                while k < n and s[k] in " \t":
                    k += 1
                if k < n and s[k] == "[":
                    close = s.find("]", k)
                    if close == -1:
                        break
                    opts.append(s[k + 1 : close])
                    j = close + 1
                elif k < n and s[k] == "{":
                    try:
                        groups.append(_balanced_group(s, k))
                    except Exception:
                        break
                    j = _skip_group(s, k)
                else:
                    break
            if name in _KEEP_CMDS:
                out.append("\\" + name)
            elif name in _DROP_WITH_ARGS:
                pass  # 整体丢弃（含可选参数与组参数）
            elif groups:
                out.append(groups[0])  # 包装/解组：保留第一组内容
            elif opts:
                out.append(" ".join(opts))  # \boldtitle[G]uided → G + uided
            # 无参无组的孤立命令（\Large、\kimilogo）→ 丢弃
            i = j
            continue
        out.append(c)
        i += 1
    s = "".join(out)
    s = s.replace("\\\\", " ").replace("\\newline", " ").replace("~", " ")
    s = re.sub(r"\s+", " ", s).strip()
    # 全角字符（含中文标点）之间不留空格
    s = re.sub(
        r"(?<=[㐀-鿿豈-﫿：，。、；：（）“”‘’《》]) (?=[㐀-鿿豈-﫿：，。、；：（）“”‘’《》])",
        "",
        s,
    )
    return s


def _skip_group(src: str, brace_pos: int) -> int:
    """返回平衡组右括号之后的位置。"""
    depth = 0
    i = brace_pos
    while i < len(src):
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
    return len(src)


def _split_zh_en(text: str) -> tuple[str, str]:
    """返回 (en_part, zh_part)；无 ZH_MARK 时 zh_part=text、en_part=""。"""
    if ZH_MARK in text:
        i = text.find(ZH_MARK)
        return text[:i], text[i + len(ZH_MARK) :]
    return "", text


def _extract_abstract(body: str) -> tuple[str, str]:
    pos = _find_uncommented(body, "\\begin{abstract}")
    if pos is None:
        return "", ""
    start = pos + len("\\begin{abstract}")
    end_m = re.search(r"\\end\{abstract\}", body[start:])
    content = body[start : start + end_m.start()] if end_m else body[start:]
    content = _strip_comment_lines(content)
    # 双语：\begin{zh} 前为英文，zh 环境内为中文
    zm = re.search(r"\\begin\{zh\}(.*?)\\end\{zh\}", content, re.S)
    if zm:
        en = content[: zm.start()]
        zh = zm.group(1)
    else:
        en, zh = content, ""
    flat = lambda s: re.sub(r"\s+", " ", re.sub(r"%.*", " ", re.sub(r"\\[a-zA-Z]+\*?(\[[^\]]*\])?(\{[^{}]*\})?", " ", s))).strip()
    return flat(en), flat(zh)


def _pick_cover(src_dir: Path, body: str) -> str | None:
    # 1) 名字优先：teaser/pipeline/framework/overview/architecture/graphical
    priority_hits: list[tuple[int, Path]] = []
    for f in src_dir.rglob("*"):
        if f.suffix.lower() not in _IMAGE_EXTS or not f.is_file():
            continue
        if "old" in f.relative_to(src_dir).parts:
            continue
        stem = f.stem.lower()
        for i, kw in enumerate(_COVER_PRIORITY):
            if kw in stem:
                priority_hits.append((i, f))
                break
    if priority_hits:
        priority_hits.sort(key=lambda t: t[0])
        return priority_hits[0][1].stem
    # 2) 正文首个 figure* 的 includegraphics，否则首个 figure
    for env in ("figure*", "figure"):
        m = re.search(r"\\begin\{%s\}(.*?)\\end\{%s\}" % (re.escape(env), re.escape(env)), body, re.S)
        if m:
            g = re.search(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}", m.group(1))
            if g:
                return Path(g.group(1)).stem
    # 3) 无 → None（占位渐变）
    return None


def extract_meta(paper) -> PaperMeta:
    main_tex = find_main_tex(paper.src_dir)
    tex: TexSource = load_tex(main_tex)
    # 标题可能在 \input 的前置文件里 → 从扁平化后的全文提取
    full = _flatten(main_tex.read_text(encoding="utf-8", errors="ignore"), main_tex.parent)
    full = _strip_comment_lines(full)
    raw_title = _extract_title(full)
    # 清洗必须在双语切分之前：texorpdfstring/包装命令残留会把英文挤进中文标题
    resolved = _resolve_title_macros(raw_title or "", full)
    cleaned = _clean_latex_text(resolved)
    marked = mark_zhstyle(cleaned)
    en_from_title, zh_from_title = _split_zh_en(marked)
    zh_title = _clean_latex_text(zh_from_title).strip()
    en_title = ""
    if paper.en_dir is not None:
        try:
            en_raw = _extract_title(_strip_comment_lines(load_raw_en(paper) or ""))
            en_title = _clean_latex_text(en_raw or "")
        except Exception:
            en_title = ""
    if not en_title:
        en_title = _clean_latex_text(en_from_title).strip()
    abstract_en, abstract_zh = _extract_abstract(tex.body)
    if not abstract_zh:
        abstract_zh = abstract_en
    if not zh_title:
        # 纯图片/空标题 → 摘要首句兜底
        head = (abstract_zh or abstract_en or "").split("。")[0]
        zh_title = head.strip()[:60]
    return PaperMeta(
        paper_id=paper.paper_id,
        zh_title=zh_title,
        en_title=en_title,
        abstract_zh=abstract_zh,
        abstract_en=abstract_en,
        arxiv_id=paper.arxiv_id,
        lang="bi" if paper.bilingual else "zh",
        cover=_pick_cover(paper.src_dir, tex.body),
    )


def load_raw(paper, main_tex: Path) -> str:
    return main_tex.read_text(encoding="utf-8", errors="ignore")


def load_raw_en(paper) -> str | None:
    if paper.en_dir is None:
        return None
    try:
        t = find_main_tex(paper.en_dir)
        return t.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return None
