from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

_MACROS_RE = re.compile(
    r"\\(?:newcommand\*?|renewcommand\*?|providecommand\*?|DeclareMathOperator\*?"
    r"|newenvironment\*?|newtheorem\*?|definecolor|def|let)(?![a-zA-Z])"
)
_INPUT_RE = re.compile(r"\\(?:input|include)\{([^}]+)\}")
_USEPKG_RE = re.compile(r"\\usepackage(?:\[[^\]]*\])?\{([^}]+)\}")


@dataclass
class TexSource:
    body: str
    macros: str
    usepackages: list[str]


def _resolve_input(name: str, base: Path) -> Path | None:
    for cand in (base / (name + ".tex"), base / name):
        if cand.is_file():
            return cand
    return None


def _flatten(src: str, base: Path, depth: int = 0, seen: set[str] | None = None) -> str:
    if seen is None:
        seen = set()
    if depth > 10:
        return src

    def repl(m: re.Match) -> str:
        if _line_is_comment(src, m.start()):
            return ""  # 注释掉的 \input 不展开（LaTeX 语义）
        p = _resolve_input(m.group(1).strip(), base)
        if p is None or str(p) in seen:
            return ""
        seen.add(str(p))
        return _flatten(p.read_text(encoding="utf-8", errors="ignore"), base, depth + 1, seen)

    return _INPUT_RE.sub(repl, src)


def _balanced_end(src: str, start: int) -> int:
    """从 start（已指向 '{'）返回与之配对的 '}' 后一个下标，跳过 \\{ \\}。"""
    depth = 0
    i = start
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


def _line_is_comment(src: str, pos: int) -> bool:
    """pos 之前（本行内）是否存在未转义的 %（LaTeX 行注释）。"""
    start = src.rfind("\n", 0, pos) + 1
    i = start
    while i < pos:
        c = src[i]
        if c == "\\":
            i += 2
            continue
        if c == "%":
            return True
        i += 1
    return False


def _consume_groups(src: str, pos: int, cap: int = 4, param_text: bool = True) -> int:
    r"""从 pos 起吞掉宏定义的参数与正文，返回新位置。
    先跳过名字（\def\x 的 \x 或 \newcommand{\x} 的组），再连续吞掉平衡的
    {…} 与可选的 […]（≤cap 个）；param_text 时 \def 的参数文本（#1 等）
    吞到行内首个 { 的平衡组为止：\def\figref#1{Fig~#1}、\newcommand{\f}[1][d]{…}。"""
    i = pos
    while i < len(src) and src[i] in " \t\r\n":
        i += 1
    if i < len(src) and src[i] == "{":  # 带花括号的名字组
        i = _balanced_end(src, i)
    elif i < len(src) and src[i] == "\\":  # 无花括号名字（\def\x / \newcommand\x）
        j = i + 1
        while j < len(src) and (src[j].isalpha() and j - i < 40 or src[j] == "*"):
            j += 1
        i = j if j > i + 1 else i + 2  # 控制字或单字符控制符号
    taken = 0
    while taken < cap:
        j = i
        while j < len(src) and src[j] in " \t\r\n":
            j += 1
        if j >= len(src):
            break
        if src[j] == "{":
            i = _balanced_end(src, j)
        elif src[j] == "[":
            close = src.find("]", j + 1)
            if close == -1:
                break
            i = close + 1
        elif taken == 0 and param_text:  # \def 参数文本（#1 等）：到本行首个 { 的平衡组为止
            nl = src.find("\n", j)
            brace = j
            while brace != -1 and brace < len(src) and (nl == -1 or brace < nl):
                if src[brace] == "\\":
                    brace += 2
                    continue
                if src[brace] == "{":
                    break
                brace += 1
            if brace == -1 or brace >= len(src) or (nl != -1 and brace >= nl):
                return nl if nl != -1 else len(src)
            return _balanced_end(src, brace)
        else:
            break
        taken += 1
    return i


def _inside_open_group(src: str, pos: int) -> bool:
    """pos 所在行内、pos 之前是否有未闭合的 {（嵌套在其它语句的花括号组里）。"""
    start = src.rfind("\n", 0, pos) + 1
    depth = 0
    i = start
    while i < pos:
        c = src[i]
        if c == "\\":
            i += 2
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
        i += 1
    return depth > 0


def extract_macros(src: str) -> str:
    out: list[str] = []
    for m in _MACROS_RE.finditer(src):
        if _line_is_comment(src, m.start()):
            continue
        if _inside_open_group(src, m.start()):
            continue  # 嵌套片段（如 \AfterEndEnvironment 体内的 \let）不单独提取
        stmt = src[m.start() : _consume_groups(src, m.end())]
        # 内部 @ 命令定义（\def\@fnsymbol 等）依赖 \makeatletter 语境，独立复用必炸 → 跳过整条
        if re.search(r"\\[a-zA-Z]*@", stmt):
            continue
        out.append(stmt)
    # \graphicspath 是图片查找设置（非宏定义），figures 解析依赖它，一并保留
    for m in re.finditer(r"\\graphicspath\s*\{(?:\s*\{[^{}]*\})+\}", src):
        if not _line_is_comment(src, m.start()):
            out.append(m.group(0))
    # \usetikzlibrary 同理：tikz 片段独立编译依赖箭头/定位等库（缺了报 Unknown arrow tip kind）
    seen_libs = set()
    for m in re.finditer(r"\\usetikzlibrary\{[^}]*\}", src):
        if _line_is_comment(src, m.start()):
            continue
        if m.group(0) not in seen_libs:
            seen_libs.add(m.group(0))
            out.append(m.group(0))
    return "\n".join(out)


def find_main_tex(paper_dir: Path) -> Path:
    """论文主 tex：00README.json usage=toplevel → main.tex → 根级最大 .tex。"""
    readme = paper_dir / "00README.json"
    if readme.is_file():
        try:
            import json

            meta = json.loads(readme.read_text(encoding="utf-8", errors="ignore"))
            for s in meta.get("sources", []):
                if s.get("usage") == "toplevel":
                    f = paper_dir / s["filename"]
                    if f.is_file():
                        return f
        except Exception:
            pass
    if (paper_dir / "main.tex").is_file():
        return paper_dir / "main.tex"
    if (paper_dir / "arxiv.tex").is_file():
        return paper_dir / "arxiv.tex"
    texs = [p for p in paper_dir.glob("*.tex") if p.is_file()]
    if texs:
        return max(texs, key=lambda p: p.stat().st_size)
    raise FileNotFoundError(f"no main tex in {paper_dir}")


def _find_uncommented(src: str, marker: str, last: bool = False) -> int:
    """找第一个（或最后一个）不在注释行内的 marker 出现位置。"""
    found = -1
    idx = 0
    while True:
        i = src.find(marker, idx)
        if i == -1:
            break
        if not _line_is_comment(src, i):
            found = i
            if not last:
                break
        idx = i + 1
    return found


def load_tex(main_tex: Path) -> TexSource:
    raw = main_tex.read_text(encoding="utf-8", errors="ignore")
    full = _flatten(raw, main_tex.parent)
    macros = extract_macros(full)
    usepackages: list[str] = []
    for m in _USEPKG_RE.finditer(full):
        for name in m.group(1).split(","):
            name = name.strip()
            if name and name not in usepackages:
                usepackages.append(name)
    b = _find_uncommented(full, "\\begin{document}")
    e = _find_uncommented(full, "\\end{document}", last=True)
    body = full[b + len("\\begin{document}") : e] if b != -1 and e != -1 else full
    return TexSource(body=body, macros=macros, usepackages=usepackages)
