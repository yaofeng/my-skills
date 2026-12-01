from __future__ import annotations

import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .texsource import find_main_tex

_BIBITEM_RE = re.compile(r"\\bibitem(?:\[[^\]]*\])?%?\s*\{([^}]+)\}")

_ENTRY_RE = re.compile(r"\\entry\{([^}]+)\}\{[^}]*\}\{[^}]*\}\{[^}]*\}")


def _balanced_field(block: str, name: str) -> str:
    """biblatex .bbl 内 \name{…} 字段命令的平衡花括号取值。"""
    m = re.search(r"\\" + name + r"(?![a-zA-Z])\s*\{", block)
    if not m:
        return ""
    brace = m.end() - 1
    depth = 0
    i = brace
    while i < len(block):
        c = block[i]
        if c == "\\":
            i += 2
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return block[brace + 1 : i]
        i += 1
    return ""


def _plain_latex(s: str) -> str:
    s = re.sub(r"\\[a-zA-Z]+\*?", " ", s)
    return s.replace("{", " ").replace("}", " ").strip()


def _parse_biblatex(src: str) -> list[BibEntry]:
    entries: list[BibEntry] = []
    pos = 0
    while True:
        m = _ENTRY_RE.search(src, pos)
        if not m:
            break
        end = src.find("\\endentry", m.end())
        block = src[m.end() : end if end != -1 else len(src)]
        title = _plain_latex(_balanced_field(block, "title"))
        author = _plain_latex(_balanced_field(block, "author") or _balanced_field(block, "nameauthor"))
        journal = _plain_latex(
            _balanced_field(block, "journaltitle") or _balanced_field(block, "journal")
        )
        year = _plain_latex(_balanced_field(block, "year") or _balanced_field(block, "date"))
        parts = [p for p in (author, title, journal, year) if p]
        html_txt = _snippet_to_html(". ".join(parts))
        entries.append(BibEntry(key=m.group(1), html=html_txt))
        pos = (end if end != -1 else len(src)) + len("\\endentry")
    return entries


@dataclass
class BibEntry:
    key: str
    html: str


def _snippet_to_html(snippet: str) -> str:
    p = subprocess.run(
        ["pandoc", "-f", "latex", "-t", "html", "--wrap=none", "--no-highlight", "--mathjax"],
        input=snippet.encode("utf-8"),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    return p.stdout.decode("utf-8") if p.returncode == 0 else snippet


def _parse_items(src: str) -> list[BibEntry]:
    matches = list(_BIBITEM_RE.finditer(src))
    entries: list[BibEntry] = []
    for i, m in enumerate(matches):
        key = m.group(1)
        body_end = matches[i + 1].start() if i + 1 < len(matches) else len(src)
        body = src[m.end() : body_end]
        body = re.sub(r"\\end\{thebibliography\}", "", body)
        entries.append(BibEntry(key=key, html=_snippet_to_html(body.strip())))
    return entries


def parse_bbl(path: Path) -> list[BibEntry]:
    src = path.read_text(encoding="utf-8", errors="ignore")
    entries = _parse_items(src)
    if not entries:
        entries = _parse_biblatex(src)  # biblatex 的 .bbl（\entry{key}…\endentry）
    return entries


def parse_embedded_thebibliography(body: str) -> list[BibEntry] | None:
    m = re.search(r"\\begin\{thebibliography\}", body)
    if not m:
        return None
    end = body.find("\\end{thebibliography}", m.start())
    chunk = body[m.start() : end + len("\\end{thebibliography}")] if end != -1 else body[m.start() :]
    return _parse_items(chunk) or None


def _compile_bbl(paper_src: Path, workdir: Path) -> Path | None:
    """临时目录整篇 xelatex 一遍 → bibtex → <jobname>.bbl。不触碰源目录。"""
    try:
        workdir.mkdir(parents=True, exist_ok=True)
        dest = workdir / paper_src.name
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(paper_src, dest)
        from .texsource import find_main_tex

        main_tex = find_main_tex(dest)
        jobname = main_tex.stem
        r1 = subprocess.run(
            ["xelatex", "-interaction=nonstopmode", main_tex.name],
            cwd=dest,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=300,
        )
        if r1.returncode != 0:
            return None
        r2 = subprocess.run(["bibtex", jobname], cwd=dest, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
        bbl = dest / f"{jobname}.bbl"
        if not bbl.is_file():
            return None
        # bibtex 非零退出常因 warning；只要 .bbl 存在且非空即可
        return bbl if bbl.stat().st_size > 0 else None
    except Exception:
        return None


def ensure_bbl(paper, body: str, workdir: Path) -> Path | None:
    """顺序：main.bbl / <jobname>.bbl → body 内嵌 thebibliography（返回 None，由调用方走
    parse_embedded）→ 临时目录 xelatex+bibtex。"""
    bbl = paper.src_dir / "main.bbl"
    if not bbl.is_file():
        try:
            jobname = find_main_tex(paper.src_dir).stem
            cand = paper.src_dir / (jobname + ".bbl")
            if cand.is_file():
                bbl = cand
        except Exception:
            pass  # 无主 tex（测试桩/异常目录）：跳过 jobname 探测
    if bbl.is_file():
        return bbl
    if parse_embedded_thebibliography(body):
        return None  # 有内嵌文献：无 .bbl 需求，调用方直接解析 body
    return _compile_bbl(paper.src_dir, workdir / ("compile-" + paper.paper_id))


def cite_numbers(entries: list[BibEntry]) -> dict[str, int]:
    return {e.key: i + 1 for i, e in enumerate(entries)}
