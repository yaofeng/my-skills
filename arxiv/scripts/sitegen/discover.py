from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

_ARXIV_PREFIX = re.compile(r"^(\d{4}\.\d{4,5})")


@dataclass
class PaperSrc:
    paper_id: str          # 目录名，如 "2501.00001-DemoModel"
    src_dir: Path          # 构建主目录：source/bilingual/<id> 或 source/chinese/<id>
    bilingual: bool
    en_dir: Path | None    # source/english/<id>/；孤儿双语为 None
    arxiv_id: str | None   # "2501.00001"；无 arXiv 编号的论文为 None


def discover_papers(repo_root: Path) -> list[PaperSrc]:
    # 三层源码目录：source/{english,chinese,bilingual}/<paper_id>/
    zh_root = repo_root / "source" / "chinese"
    bi_root = repo_root / "source" / "bilingual"
    en_root = repo_root / "source" / "english"
    # 论文集合 = chinese ∪ bilingual 两层并集（无中文内容的英文层论文不入站），
    # paper_id 统一为目录名（bilingual 层不再带 -bilingual 后缀）
    names: set[str] = set()
    for root in (zh_root, bi_root):
        if root.is_dir():
            names.update(d.name for d in root.iterdir() if d.is_dir())
    papers: list[PaperSrc] = []
    for name in sorted(names):
        bi_dir = bi_root / name
        zh_dir = zh_root / name
        # bilingual 层目录是双语正文（\begin{zh} + \zhstyle）的唯一来源，
        # 且自带 static/ 图与 .bbl —— 存在时以它为构建源
        bilingual = bi_dir.is_dir()
        src_dir = bi_dir if bilingual else zh_dir
        m = _ARXIV_PREFIX.match(name)
        arxiv_id = m.group(1) if m else None
        en_dir = en_root / name
        papers.append(
            PaperSrc(
                paper_id=name,
                src_dir=src_dir,
                bilingual=bilingual,
                en_dir=en_dir if en_dir.is_dir() else None,
                arxiv_id=arxiv_id,
            )
        )
    papers.sort(key=lambda p: p.arxiv_id or "", reverse=True)  # 组内倒序
    papers.sort(key=lambda p: p.arxiv_id is None)              # 无号殿后（稳定排序）
    return papers
