#!/usr/bin/env python3
"""把 source/index.md 解析成 arxiv_paper_index 的 64 条记录，输出 JSON 与 INSERT SQL。

从论文工程根目录运行（source/index.md 按 CWD 解析）。

用法：
    python3 <skill_dir>/scripts/build_arxiv_index.py            # 生成 json + sql
    python3 <skill_dir>/scripts/build_arxiv_index.py --check    # 只打印统计与抽查
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path.cwd()  # 论文工程根（脚本可在任意位置，从工程根目录运行）
SRC = ROOT / "source" / "index.md"
OUT_JSON = Path("/tmp/arxiv_index_rows.json")
OUT_SQL = Path("/tmp/arxiv_index_insert.sql")

FIELD_HEAD_RE = re.compile(r"^\|\s*\*\*(.+?)\*\*\s*\|(.*)$")
BACKTICK_RE = re.compile(r"`([^`]+)`")
URL_RE = re.compile(r"https?://[^\s（）()<>\"'`，。；、]+")
ARXIV_RE = re.compile(r"\b(\d{4}\.\d{4,5})\b")
D_FULL = re.compile(r"(\d{4})-(\d{2})-(\d{2})")
D_MONTH = re.compile(r"(\d{4})-(\d{2})(?![\d-])")
D_CN = re.compile(r"(\d{4})\s*年\s*(\d{1,2})\s*月")

VENUE_RE = re.compile(
    r"\b(CVPR|ICCV|ECCV|ICML|ICLR|NeurIPS|NIPS|AAAI|ACL|EMNLP|NAACL|COLM|IROS|ICRA|SIGGRAPH)\b"
    r"\s*(\d{4})?"
)
JOURNAL_RE = re.compile(r"(Sci\s*Data|IEEE\s*Access|Nature|Science)", re.I)

VENUE_CANON = {
    "NIPS": "NeurIPS",
    "ICCV": "ICCV",
}


def clean_cell(s: str) -> str:
    """去掉单元格两端的空白与结尾的表格管道噪声。"""
    return s.strip()


def parse_field_line(ln: str):
    """解析 `| **键** | 值 |`。允许行尾缺少收尾管道（原文件第 307 行即如此）。"""
    s = ln.rstrip()
    if not s.startswith("|"):
        return None
    if s.endswith("|"):
        s = s[:-1]
    m = FIELD_HEAD_RE.match(s)
    if not m:
        return None
    return m.group(1).strip(), m.group(2).strip()


def parse_blocks(text: str):
    lines = text.split("\n")
    starts = [i for i, ln in enumerate(lines) if ln.startswith("### ")]
    for idx, start in enumerate(starts):
        end = starts[idx + 1] if idx + 1 < len(starts) else len(lines)
        block = lines[start:end]
        fields = {}
        for ln in block:
            parsed = parse_field_line(ln)
            if parsed:
                key, val = parsed
                if key not in fields:          # 同名取第一次
                    fields[key] = val
        yield {
            "line": start + 1,
            "heading": block[0][4:].strip(),
            "fields": fields,
        }


def split_venue(heading: str):
    """剥离标题前缀【X YYYY】。"""
    m = re.match(r"^【(.+?)】\s*(.+)$", heading)
    if not m:
        return None, None, heading.strip()
    raw, title = m.group(1).strip(), m.group(2).strip()
    vm = VENUE_RE.search(raw)
    if vm:
        return VENUE_CANON.get(vm.group(1), vm.group(1)), vm.group(2), title
    return raw.split()[0] if raw else None, None, title


def parse_dates(raw: str):
    """返回 (arxiv_date, first_date)，格式 YYYY-MM-DD 或 None。"""
    if not raw:
        return None, None
    found = []
    masked = raw
    for m in D_FULL.finditer(raw):
        found.append(f"{m.group(1)}-{m.group(2)}-{m.group(3)}")
    masked = D_FULL.sub(" ", raw)
    for m in D_MONTH.finditer(masked):
        found.append(f"{m.group(1)}-{m.group(2)}-01")
    masked2 = D_MONTH.sub(" ", masked)
    for m in D_CN.finditer(masked2):
        found.append(f"{m.group(1)}-{int(m.group(2)):02d}-01")
    if not found:
        ym = re.search(r"\b(19|20)(\d{2})\b", raw)
        if ym:
            return None, f"{ym.group(1)}{ym.group(2)}-01-01"
        return None, None
    found_sorted = sorted(found)
    arxiv_date = found[0]              # 首个出现的日期 = arXiv v1
    first_date = found_sorted[0]       # 最早日期 = 首次发表
    return arxiv_date, first_date


def parse_authors(raw: str):
    if not raw:
        return None
    s = re.sub(r"（按[^）]*排序）", "", raw)
    s = s.replace("\\*", "*").replace("\\†", "†")
    s = re.sub(r"\s*,\s*", ", ", s.strip())
    return s or None


def parse_keywords(raw: str):
    if not raw:
        return ""
    s = re.sub(r"\s*、\s*", "、", raw.strip())
    return s


def parse_repo(fields):
    for key in ("代码仓库", "项目主页", "项目页面", "项目主页/代码"):
        raw = fields.get(key)
        if not raw:
            continue
        m = URL_RE.search(raw)
        if m:
            return m.group(0).rstrip(".,;")
    return None


def parse_dirs(raw: str):
    """返回 (source_dir, pdf_path)。"""
    if not raw:
        return None, None
    paths = BACKTICK_RE.findall(raw)
    src = None
    for p in paths:
        if p.startswith("release/"):
            continue
        if p.startswith("http"):
            continue
        p = p.rstrip("/")
        p = re.sub(r"^source/", "", p)
        if "/" in p:
            p = p.split("/")[-1]
        src = p
        break
    pdf = None
    for p in paths:
        if p.startswith("release/") and p.lower().endswith(".pdf"):
            pdf = p
            break
    return src, pdf


def venue_status(fields, heading_venue, journal_hit=False):
    blob = " ".join(
        v for k, v in fields.items()
        if k in ("发表", "论文编号", "arXiv 编号", "来源")
    )
    if journal_hit or re.search(r"期刊", blob):
        return "journal"
    if re.search(r"接收|accepted|\bpp\.|DOI", blob, re.I):
        return "accepted"
    if "技术报告" in blob:
        return "tech_report"
    if re.search(r"模板|custom\s*style|preprint", blob, re.I):
        return "preprint"
    if heading_venue:
        return "accepted"
    return "unknown"


def build_note(fields, repo_raw):
    parts = []
    if fields.get("备注"):
        parts.append(fields["备注"].strip())
    if fields.get("机构"):
        parts.append(f"[机构] {fields['机构'].strip()}")
    if fields.get("评价报告"):
        parts.append(f"[评价] {fields['评价报告'].strip()}")
    # 代码仓库的括号补充说明（如 star 数、LICENSE）
    for key in ("代码仓库", "项目主页", "项目页面"):
        raw = fields.get(key, "")
        m = re.search(r"https?://\S*?（(.+?)）", raw)
        if m:
            parts.append(f"[仓库] {m.group(1).strip()}")
    return "\n".join(parts) if parts else None


def build_rows():
    text = SRC.read_text(encoding="utf-8")
    rows = []
    seen = {}
    for blk in parse_blocks(text):
        f = blk["fields"]
        prefix_venue, prefix_year, title = split_venue(blk["heading"])

        arxiv_id = None
        if f.get("arXiv 编号"):
            m = ARXIV_RE.search(f["arXiv 编号"])
            if m:
                arxiv_id = m.group(1)

        source_dir, pdf_path = parse_dirs(f.get("目录", ""))
        paper_key = source_dir
        if not paper_key:
            paper_key = f"unknown-{blk['line']}"
        if paper_key in seen:
            seen[paper_key] += 1
            paper_key = f"{paper_key}-{seen[paper_key]}"
        else:
            seen[paper_key] = 1

        # venue：标题前缀优先，其次发表/论文编号
        venue, venue_year = prefix_venue, prefix_year
        journal_hit = False
        if not venue:
            blob = " ".join(f.get(k, "") for k in ("发表", "论文编号", "来源"))
            vm = VENUE_RE.search(blob)
            if vm:
                venue = VENUE_CANON.get(vm.group(1), vm.group(1))
                venue_year = vm.group(2)
            else:
                jm = JOURNAL_RE.search(blob + " " + f.get("arXiv 编号", ""))
                if jm:
                    venue = re.sub(r"\s+", " ", jm.group(1))
                    journal_hit = True
                    # 期刊年份取原文最后一个年份：IEEE Access, 2024 / Sci Data 9, 739 (2022)
                    years = re.findall(r"\b(19|20)\d{2}\b", blob)
                    ym = re.findall(r"\b((?:19|20)\d{2})\b", blob)
                    venue_year = ym[-1] if ym else None
        if venue_year:
            try:
                venue_year = int(venue_year)
            except ValueError:
                venue_year = None

        pub_raw = f.get("发表", "")
        arxiv_date, first_date = parse_dates(pub_raw)

        indexed_on = None
        if f.get("创建日期"):
            dm = D_FULL.search(f["创建日期"])
            if dm:
                indexed_on = f"{dm.group(1)}-{dm.group(2)}-{dm.group(3)}"

        rows.append({
            "paper_key": paper_key,
            "arxiv_id": arxiv_id,
            "title": title[:512],
            "authors": (parse_authors(f.get("作者")) or "")[:1024] or None,
            "keywords": parse_keywords(f.get("关键字"))[:512],
            "abstract": f.get("摘要"),
            "contribution": f.get("核心贡献"),
            "venue": venue,
            "venue_year": venue_year,
            "venue_status": venue_status(f, prefix_venue, journal_hit),
            "arxiv_published_on": arxiv_date,
            "first_published_on": first_date,
            "indexed_on": indexed_on,
            "repo_url": parse_repo(f),
            "source_dir": source_dir,
            "pdf_path": pdf_path,
            "note": build_note(f, f.get("代码仓库")),
            "source_line": blk["line"],
        })
    return rows


def esc(v):
    if v is None:
        return "NULL"
    if isinstance(v, int):
        return str(v)
    s = str(v)
    s = s.replace("\\", "\\\\").replace("'", "\\'")
    s = s.replace("\0", "\\0").replace("\n", "\\n").replace("\r", "\\r")
    return "'" + s + "'"


COLS = [
    "paper_key", "arxiv_id", "title", "authors", "keywords", "abstract",
    "contribution", "venue", "venue_year", "venue_status",
    "arxiv_published_on", "first_published_on", "indexed_on",
    "repo_url", "source_dir", "pdf_path", "note", "source_line",
]


def to_sql(rows, chunk=8):
    stmts = []
    for i in range(0, len(rows), chunk):
        part = rows[i:i + chunk]
        values = []
        for r in part:
            values.append("(" + ", ".join(esc(r[c]) for c in COLS) + ")")
        stmts.append(
            "INSERT INTO arxiv_paper_index (" + ", ".join(COLS) + ") VALUES\n"
            + ",\n".join(values) + ";"
        )
    return "\n\n".join(stmts)


def main():
    rows = build_rows()
    OUT_JSON.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    OUT_SQL.write_text(to_sql(rows), encoding="utf-8")

    print(f"rows = {len(rows)}")
    print(f"arxiv_id NULL = {sum(1 for r in rows if not r['arxiv_id'])}")
    print(f"abstract NULL = {sum(1 for r in rows if not r['abstract'])}")
    print(f"keywords empty = {sum(1 for r in rows if not r['keywords'])}")
    key_with_n = [r["paper_key"] for r in rows if re.search(r"-\d+$", r["paper_key"] or "")]
    print(f"paper_key 带 -N = {key_with_n}")
    print(f"venue 分布 = {sorted({(r['venue'], r['venue_status']) for r in rows}, key=str)}")
    print(f"first_published NULL = {sum(1 for r in rows if not r['first_published_on'])}")
    print(f"sql 语句数 = {len(to_sql(rows).split(chr(10) + chr(10)))}")


if __name__ == "__main__":
    main()
