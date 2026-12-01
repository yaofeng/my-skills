"""双语完整性审计（方案一）：C3 产物 zh 载体 ↔ 产物 HTML zh 区域 多重集比对。

不变量：bilingual main.tex 里每个 zh 载体——``\\begin{zh}`` 环境（段落/摘要/
列表项/挂起小标题）与行内标记（``\\texorpdfstring{\\zhstyle}{}``、裸
``\\zhstyle``、``@@ZHSPLIT@@``，落为 span.zh）——的中文内容必须在产物 HTML
里作为语言可切换区域恰好出现一次。

覆盖的事故类（曾全部靠人工浏览才能发现）：
- 丢失：zh 块被配对吞掉、pandoc 静默丢弃（含 section.zh 形状）；
- 截断：配对捕获吃掉内层闭合标签（定义块类）；
- 重复：同一中文出现在两个区域；
- 合并：两个 zh 单元并成一个区域。

不覆盖（由其他验收负责）：区域「放没放对容器」（裸 div.zh=0、p 嵌套=0、
浏览器 TreeWalker 权威扫描）——本审计只管「在不在、全不全」。

识别约定（与 assemble.py 契约同步，改动两侧必须一起改）：
- HTML 侧 zh 区域 = #article 内 class 含 ``zhblock``/``fzh`` 的元素、
  ``span.zh``（div.zh 是未配对残留，不采集）、figcaption/caption 全文
  （剥装配层合成的「图/表 N：」编号前缀；CJK-only key 天然忽略英文半）；
- 排除：目录/顶栏/悬浮窗、sec-abs/sec-refs 合成标题、KaTeX annotation
  （\\text{中文} 会在 annotation 与渲染层双份）、script/style；
- tex 侧排除：\\begin{document} 前的标题区、注释行、tikzpicture/algorithm*
  （其 zh 标记会被编译进图片）。

旁证清单：write_manifest 供 merge_bilingual_artifacts.py 在双语工程目录产出
bilingual-map.json（可 diff 的单元记录；一致性由 test_merge_bilingual 钉住）。
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from html.parser import HTMLParser

_CJK_RANGES = (("\u3400", "\u4dbf"), ("\u4e00", "\u9fff"), ("\uf900", "\ufaff"))

_ZH_ENV_RE = re.compile(r"\\begin\{zh\}(.*?)\\end\{zh\}", re.S)
_ZH_MARK_RE = re.compile(
    r"\\texorpdfstring\s*\{\\zhstyle\}\s*\{\}|\\zhstyle(?![a-zA-Z])|@@ZHSPLIT@@"
)
_COMMENT_RE = re.compile(r"(?m)(?<!\\)%.*$")
# 抽出独立编译/转图的容器：其中 @@ZHSPLIT@@ 会编译进图片，正文审计不可见
_SKIP_ENV_RE = re.compile(
    r"\\begin\{(tikzpicture|algorithm|algorithmic|algorithm2e)\}.*?\\end\{\1\}", re.S
)
# 含 \diagbox 的 table 族环境会被 convert 层抽哨兵独立编译 PNG（caption 进图片，
# 与 tikzpicture 同理不可审计；convert._extract_tikz 的 table 抽取在
# normalize_float_envs 之后跑，故 table*/wraptable/longtable 归一后同名命中）
_DIAGBOX_TABLE_RE = re.compile(
    r"\\begin\{(table|table\*|wraptable|longtable)\}.*?\\end\{\1\}", re.S
)
# 装配层在图注/表题首个 span.zh 注入合成编号「图/表 N：」（zen 英文半在前，
# 故不能锚定行首——移除首个匹配即可：EN 半无 CJK，zh 半自有编号在其后）
_SYNTH_CAPTION_RE = re.compile(r"(图|表)\s*\d+(?:\.\d+)*\s*[：:]")


def _net_brace_depth(s: str) -> int:
    """花括号净深度（跳过 \\{ 转义）。"""
    d = 0
    i = 0
    while i < len(s):
        c = s[i]
        if c == "\\":
            i += 2
            continue
        if c == "{":
            d += 1
        elif c == "}":
            d -= 1
        i += 1
    return d


def _block_open_depth(lines: list[str], idx: int) -> int:
    """标记行所在逻辑块（向上到空行或 \\begin/\\end 边界）的花括号净深度：
    >0 表示标记落在未闭合的参数内（多行 caption 惯例）。"""
    total = 0
    k = idx
    while k >= 0:
        s = lines[k].strip()
        total += _net_brace_depth(lines[k])
        if not s or s.startswith("\\begin") or s.startswith("\\end"):
            break
        k -= 1
    return total

_VOID_TAGS = {"br", "img", "embed", "hr", "input", "wbr", "area", "source", "meta", "link"}
_SKIP_TAGS = {"script", "style", "annotation"} | _VOID_TAGS
_SKIP_IDS = {"sec-abs", "sec-refs"}
_SKIP_CLASSES = {"toc", "topbar", "floatwin", "fw-text"}
_CAPTION_TAGS = {"figcaption", "caption"}


def _is_cjk(ch: str) -> bool:
    return any(lo <= ch <= hi for lo, hi in _CJK_RANGES)


def _content_key(text: str) -> str | None:
    cjk = "".join(ch for ch in text if _is_cjk(ch))
    if cjk:
        return "c:" + hashlib.sha1(cjk.encode("utf-8")).hexdigest()
    alnum = "".join(ch for ch in text.lower() if ch.isascii() and ch.isalnum())
    if alnum:
        return "a:" + hashlib.sha1(alnum.encode("utf-8")).hexdigest()
    return None  # 无可指纹内容（纯标点/空）——两侧都不采集，天然跳过


def _preview(text: str) -> str:
    cjk = "".join(ch for ch in text if _is_cjk(ch))
    if not cjk:
        cjk = "".join(ch for ch in text if ch.isascii() and ch.isalnum())
    return cjk[:24]


def _strip_document_preamble(tex_text: str) -> str:
    i = tex_text.find("\\begin{document}")
    body = tex_text[i:] if i != -1 else tex_text
    body = _COMMENT_RE.sub("", body)
    body = _SKIP_ENV_RE.sub(" ", body)
    if not _DIAGBOX_TABLE_RE.search(body):
        return body
    out: list[str] = []
    idx = 0
    for m in _DIAGBOX_TABLE_RE.finditer(body):
        out.append(body[idx : m.start()])
        out.append(" " if "\\diagbox" in m.group(0) else m.group(0))
        idx = m.end()
    out.append(body[idx:])
    return "".join(out)


# 裸标记/多行 zh 内容的结构边界：块命令、标记自身、参数收尾。空行天然停
# （merge 产物块间恒有空行）；\item 不作边界（minipage 内 zh 列表整段算一个载体）
_ZH_BLOCK_BOUNDARY_RE = re.compile(
    r"^(?:\\(?:begin|end|label|section|subsection|subsubsection|paragraph"
    r"|subparagraph|title|icmltitle|maketitle|zhstyle|appendix)\b|\})"
)


# 无参单 token 文本宏定义（\newcommand{\name}{body} / \renewcommand，无 [参数数]）：
# 其展开体常含中文（如 \renewcommand{\appname}{附录\xspace}），载体里引用时
# 源侧必须先展开再取 key，否则与 HTML 侧（展开后）错配
_TEXT_MACRO_DEF_RE = re.compile(r"\\(?:re)?newcommand\*?\s*\{\\([a-zA-Z]+)\}(?!\s*\[)")


def _collect_text_macros(body: str) -> tuple[str, dict[str, str]]:
    """收集无参单 token 文本宏定义并从 body 中删除定义语句本身：
    def 语句不渲染任何内容（其展开体落在 def 里不算载体），引用处才展开。"""
    macros: dict[str, str] = {}
    spans: list[tuple[int, int]] = []
    for m in _TEXT_MACRO_DEF_RE.finditer(body):
        i = m.end()
        while i < len(body) and body[i].isspace():
            i += 1
        if i >= len(body) or body[i] != "{":
            continue
        depth, j = 1, i + 1
        while j < len(body) and depth:
            c = body[j]
            if c == "\\":
                j += 2
                continue
            if c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
            j += 1
        if depth == 0:
            macros[m.group(1)] = body[i + 1 : j - 1]
            spans.append((m.start(), j))
    if spans:
        buf = list(body)
        for a, b in spans:
            for k in range(a, b):
                buf[k] = " "
        body = "".join(buf)
    return body, macros


def _expand_text_macros(body: str, macros: dict[str, str]) -> str:
    for _ in range(8):  # 迭代到不动点（宏体可引用其他宏）
        changed = False
        for name, repl in macros.items():
            pat = re.compile(r"\\" + name + r"(?![a-zA-Z])")
            body, n = pat.subn(repl.replace("\\", "\\\\"), body)
            changed = changed or n > 0
        if not changed:
            break
    return body


# 挂起式段落：zh 环境首部的段落级标题命令（pandoc 渲染为独立 h4 区域 + 正文区域，
# 源侧必须同步拆成两个载体；不拆则合并载体缺失/区域多余成对）
_ZH_ENV_HEAD_RE = re.compile(
    r"^\s*\\(?:paragraph|subparagraph|subsubsection|section)\*?\s*\{((?:[^{}]|\{[^{}]*\})*)\}"
)


# 段界：\par 是 LaTeX 段落断点，pandoc 渲染为段落断开、装配层逐段配成
# 独立 p.zhblock 区域 —— 源侧必须同粒度拆分。\parbox/\partial 等含 par
# 前缀的命令不是段界（负向断言排除字母跟随）。
_PAR_SPLIT_RE = re.compile(r"\\par(?![a-zA-Z])")
_FOOTNOTE_HEAD_RE = re.compile(r"\\footnote\s*\{")


def _extract_footnotes(content: str) -> tuple[str, list[str]]:
    """剥出 zh 内容里的 \\footnote{...}（花括号配平，支持嵌套组）。

    pandoc 把脚注内容渲染到文末脚注区（li.fzh 区域），主文本留在原段——
    源侧必须拆成两个载体，否则合并载体缺失、脚注区域多余。
    返回 (主文本, [脚注内容...])。
    """
    notes: list[str] = []
    out: list[str] = []
    idx = 0
    for m in _FOOTNOTE_HEAD_RE.finditer(content):
        depth = 1
        j = m.end()
        while j < len(content) and depth:
            ch = content[j]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
            j += 1
        notes.append(content[m.end() : j - 1])
        out.append(content[idx : m.start()])
        idx = j
    if not notes:
        return content, []
    out.append(content[idx:])
    return "".join(out), notes


def extract_source_carriers(tex_text: str) -> list[dict]:
    """bilingual tex → zh 载体清单 [{kind, key, preview}]。

    kind：zh-env（\\begin{zh} 环境）| zh-style（\\zhstyle/@@ZHSPLIT@@ 行内标记，
    HTML 侧落 span.zh）。key 为 CJK-only sha1（无 CJK 回退 ASCII alnum）——
    cite/label/编号替换与 pandoc 转换不影响 key，天然抗管线变换。

    zh-style 内容 = 标记行剩余 + 后续行直到结构边界：覆盖两类真实形态——
    裸 `\\zhstyle` 独占行（minipage 表注惯例）、CN 图注跨行未折叠
    （多行 caption 常规写法）。
    """
    body = _strip_document_preamble(tex_text)
    body, macros = _collect_text_macros(body)
    if macros:
        body = _expand_text_macros(body, macros)
    carriers: list[dict] = []

    def add(kind: str, content: str) -> None:
        if not any(_is_cjk(ch) for ch in content):
            return  # 无中文内容（纯命令/纯英文的 zh 环境，不渲染可审计文本）
        key = _content_key(content)
        if key:
            carriers.append({"kind": kind, "key": key, "preview": _preview(content)})

    env_spans = list(_ZH_ENV_RE.finditer(body))
    for m in env_spans:
        content = m.group(1)
        hm = _ZH_ENV_HEAD_RE.match(content)
        if hm:
            # 挂起式标题独立成载体。标题始终渲染为可见 h4 区域（html 侧
            # _content_key 带 ASCII alnum 回退），故此处不得套用 add() 的
            # 「无中文丢弃」过滤——否则无中文标题（\paragraph{Overview.}）在
            # 源侧消失、html 侧区域恒多余。
            hkey = _content_key(hm.group(1))
            if hkey:
                carriers.append({"kind": "zh-env", "key": hkey, "preview": _preview(hm.group(1))})
            rest = content[hm.end():]
        else:
            rest = content
        # 镜像 pandoc 渲染粒度：\footnote 内容剥成独立载体（脚注区 fzh），
        # 剩余文本按 \par 段界拆分（逐段 p.zhblock 区域）
        rest, notes = _extract_footnotes(rest)
        for note in notes:
            add("zh-env", note)
        for seg in _PAR_SPLIT_RE.split(rest):
            add("zh-env", seg)
    # zh 环境遮罩后再扫行内标记（避免环境内文本被行内扫描重复计入）
    masked = list(body)
    for m in env_spans:
        for j in range(m.start(), m.end()):
            masked[j] = " "
    lines = "".join(masked).splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        s = line.strip()
        if s.startswith("\\title") or s.startswith("\\icmltitle"):
            i += 1  # 正文内标题（模板正文标题惯例）走 topbar，不审计
            continue
        mm = _ZH_MARK_RE.search(line)
        if mm:
            rest = line[mm.end():]
            if not rest.strip():
                # 裸标记行（\zhstyle 独占行，minipage 表注惯例）：吞到结构边界
                buf = [rest]
                j = i + 1
                while j < len(lines):
                    nj = lines[j].strip()
                    if not nj or _ZH_BLOCK_BOUNDARY_RE.match(nj):
                        break
                    buf.append(lines[j])
                    j += 1
                add("zh-style", " ".join(buf))
                i = j
                continue
            depth = _block_open_depth(lines, i)
            if depth > 0:
                # 标记落在未闭合的参数内（多行 caption 惯例）：
                # 吞后续行直到参数闭合
                buf = [rest]
                j = i + 1
                while j < len(lines) and depth > 0:
                    nj = lines[j].strip()
                    buf.append(lines[j])
                    depth += _net_brace_depth(lines[j])
                    j += 1
                add("zh-style", " ".join(buf))
                i = j
                continue
            add("zh-style", rest)  # 括号平衡：单行载体（标题/条目行）
            i += 1
            continue
        i += 1
    return carriers


class _ZhRegionParser(HTMLParser):
    """采 #article 内的 zh 区域。

    区域 = zhblock/fzh 元素、span.zh（div.zh 是未配对残留，不采）、
    figcaption/caption 全文。嵌套规则：区域/图注内不再开新采集（外层承接）；
    图注内 span.zh 由图注全文覆盖。#article 之前的内容（目录/顶栏）在
    #article 开启时丢弃。
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.regions: list[tuple[str, str]] = []  # (key, preview)
        self._saw_article = False
        self._frames: list[dict] = []  # {tag, mode: skip|passive|caption|region, buf}

    # -- helpers ----------------------------------------------------------
    def _outer_skip(self) -> bool:
        return any(f["mode"] == "skip" for f in self._frames)

    def _in_caption_or_region(self) -> bool:
        return any(f["mode"] in ("caption", "region") for f in self._frames)

    def _collector(self) -> dict | None:
        for f in reversed(self._frames):
            if f["mode"] in ("caption", "region"):
                return f
        return None

    def _flush(self, frame: dict) -> None:
        text = "".join(frame["buf"])
        if frame["mode"] == "caption":
            # EN-only 图注（merge 未双语化的内层 caption）无 zh 内容可审计
            if not any(_is_cjk(ch) for ch in text):
                return
            text = _SYNTH_CAPTION_RE.sub("", text, count=1)
        key = _content_key(text)
        if key:
            self.regions.append((key, _preview(text)))

    # -- parser hooks -----------------------------------------------------
    def handle_starttag(self, tag, attrs):
        if tag in _VOID_TAGS:
            return
        ad = dict(attrs)
        classes = (ad.get("class") or "").split()
        mode = "passive"
        if self._outer_skip() or tag in _SKIP_TAGS or ad.get("id") in _SKIP_IDS or (
            set(classes) & _SKIP_CLASSES
        ):
            mode = "skip"
        elif tag == "div" and ad.get("id") == "article":
            self._saw_article = True
            self.regions.clear()  # 丢弃 #article 之前采到的（目录/顶栏）
        elif not self._in_caption_or_region() and (
            tag in _CAPTION_TAGS
            or "zhblock" in classes
            or "fzh" in classes
            or (tag == "span" and "zh" in classes)
        ):
            mode = "caption" if tag in _CAPTION_TAGS else "region"
        self._frames.append({"tag": tag, "mode": mode, "buf": []})

    def handle_startendtag(self, tag, attrs):
        pass  # 自闭合（XHTML 风格）不产生容器

    def handle_endtag(self, tag):
        for i in range(len(self._frames) - 1, -1, -1):
            if self._frames[i]["tag"] == tag:
                frame = self._frames[i]
                del self._frames[i:]
                if frame["mode"] in ("caption", "region"):
                    self._flush(frame)
                return

    def handle_data(self, data):
        f = self._collector()
        if f is not None:
            f["buf"].append(data)


def html_zh_keys(html: str) -> list[tuple[str, str]]:
    p = _ZhRegionParser()
    p.feed(html)
    p.close()
    return p.regions


def audit_keys(source_carriers: list[dict], html_regions: list[tuple[str, str]]) -> list[str]:
    """多重集比对：缺失（源有 HTML 无）与多余（HTML 有源无）。"""
    src = Counter(c["key"] for c in source_carriers)
    htm = Counter(k for k, _ in html_regions)
    msgs: list[str] = []
    for key, n in (src - htm).items():
        prev = next(c["preview"] for c in source_carriers if c["key"] == key)
        msgs.append(f"缺失 zh 内容 ×{n}: {prev}")
    for key, n in (htm - src).items():
        prev = next(p for k, p in html_regions if k == key)
        msgs.append(f"多余 zh 区域 ×{n}: {prev}")
    return msgs


def audit_or_raise(paper, html: str) -> None:
    """构建期门禁：以 C3 产物 main.tex 的 zh 载体为真值审计 HTML。

    仅约束双语层论文（paper.bilingual）：纯中文层论文的 src_dir 是 chinese 层，
    其 tex 无 zh 载体可作真值，整页中文区域会被误判多余，必须跳过。
    src_dir 无可加载 main.tex（fixture、非双语目录）→ 同样跳过。
    """
    from .texsource import find_main_tex, load_tex

    if not getattr(paper, "bilingual", False):
        return
    try:
        tex = load_tex(find_main_tex(paper.src_dir))
    except Exception:
        return
    msgs = audit_keys(extract_source_carriers(tex.body), html_zh_keys(html))
    if msgs:
        raise ValueError(
            f"[{getattr(paper, 'paper_id', '?')}] 双语完整性审计失败（{len(msgs)} 处）: "
            + "；".join(msgs[:6])
        )


def write_manifest(out_tex_path, tex_text: str, paper_id: str = ""):
    """C3 合并脚本旁证清单：bilingual-map.json（可 diff 的单元记录）。"""
    data = {
        "paper_id": paper_id,
        "generator": "merge_bilingual_artifacts.py",
        "units": extract_source_carriers(tex_text),
    }
    path = out_tex_path.parent / "bilingual-map.json"
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return path
