#!/usr/bin/env python3
"""从 arxiv_paper_index 表重建 source/index.md，按 arXiv 发布日期倒序。

从论文工程根目录运行（source/index.md 按 CWD 解析）。

用法：
    uv run --with pymysql python3 <skill_dir>/scripts/rebuild_index_md.py            # 生成 /tmp/index_rebuilt.md
    uv run --with pymysql python3 <skill_dir>/scripts/rebuild_index_md.py --write    # 直接覆盖 source/index.md
"""

import os
import re
import sys
from pathlib import Path

import pymysql

ROOT = Path.cwd()  # 论文工程根（脚本可在任意位置，从工程根目录运行）
TARGET = ROOT / "source" / "index.md"
STAGE = Path("/tmp/index_rebuilt.md")

STATUS_CN = {
    "accepted": "已接收",
    "journal": "期刊",
    "tech_report": "技术报告",
    "preprint": "预印本",
    "dataset": "数据集",
}

ORDER_SQL = """
SELECT paper_key, arxiv_id, title, authors, keywords, abstract, contribution,
       venue, venue_year, venue_status,
       arxiv_published_on, first_published_on, indexed_on,
       repo_url, source_dir, pdf_path, note
  FROM arxiv_paper_index
 ORDER BY COALESCE(arxiv_published_on, first_published_on) DESC,
          indexed_on DESC, id
"""


def conn_params():
    cfg = Path(os.path.expanduser("~/.workbuddy/mcp.json"))
    env = __import__("json").loads(cfg.read_text(encoding="utf-8"))["mcpServers"]["mysql"]["env"]
    return dict(
        host=env["MYSQL_HOST"], port=int(env["MYSQL_PORT"]),
        user=env["MYSQL_USER"], password=env["MYSQL_PASSWORD"],
        database=env["MYSQL_DATABASE"], charset="utf8mb4",
    )


def cell(s):
    """把值渲染成单行表格单元格：换行转 <br>，未转义的 | 转义为 \\|。"""
    if s is None:
        return ""
    s = str(s).replace("\r\n", "\n").replace("\r", "\n").replace("\n", "<br>")
    s = re.sub(r"(?<!\\)\|", r"\\|", s)
    return s.strip()


def fmt_authors(s):
    if not s:
        return ""
    return re.sub(r"(?<!\\)\*", r"\\*", str(s))


def fmt_pub(r):
    parts = []
    ap, fp = r["arxiv_published_on"], r["first_published_on"]
    if ap:
        parts.append(f"{ap}（arXiv v1）")
    if fp and fp != ap:
        parts.append(f"首次发表 {fp}")
    if r["venue"]:
        v = r["venue"]
        if r["venue_year"]:
            v += f" {r['venue_year']}"
        st = STATUS_CN.get(r["venue_status"])
        if st:
            v += f"（{st}）"
        parts.append(v)
    return "；".join(parts)


def fmt_dirs(r):
    parts = []
    if r["source_dir"]:
        parts.append(f"`{r['source_dir']}/`（源码）")
    if r["pdf_path"]:
        parts.append(f"成品 `{r['pdf_path']}`")
    return "；".join(parts)


def render_entry(r):
    rows = [
        ("arXiv 编号", r["arxiv_id"] or "非 arXiv 论文"),
        ("目录", fmt_dirs(r)),
        ("作者", fmt_authors(r["authors"])),
        ("发表", fmt_pub(r)),
        ("关键字", cell(r["keywords"])),
        ("核心贡献", cell(r["contribution"])),
        ("摘要", cell(r["abstract"])),
        ("代码仓库", cell(r["repo_url"])),
        ("创建日期", str(r["indexed_on"]) if r["indexed_on"] else ""),
        ("备注", cell(r["note"])),
    ]
    lines = [f"### {r['title']}", "", "| 字段 | 内容 |", "|------|------|"]
    for label, val in rows:
        if val:
            lines.append(f"| **{label}** | {val} |")
    return "\n".join(lines)


def main():
    conn = pymysql.connect(**conn_params())
    try:
        with conn.cursor(pymysql.cursors.DictCursor) as cur:
            cur.execute(ORDER_SQL)
            rows = cur.fetchall()
    finally:
        conn.close()

    body = "\n\n---\n\n".join(render_entry(r) for r in rows)

    doc = f"""# Papers Index - arXiv

> 本索引记录 `papers/source/` 目录下的所有论文，格式：**arXiv 编号 - 名称 - 目录 - 关键字 - 摘要**

---

## 论文列表

> 按发布日期倒序排列：优先取 arXiv 发布日期，缺失时回退到首次发表日期；两者均缺失的条目置于末尾，按索引录入日期倒序。

---

{body}

---

## 使用说明

1. **技术问题检索**：回答技术问题时，优先检索此索引，确认本地是否有相关论文
2. **索引更新**：每次下载新论文后，同步更新此文件
3. **排序规则**：按发布日期倒序排列（arXiv 发布日期优先，缺失时用首次发表日期）；两者均缺失的条目置于末尾，按索引录入日期倒序
4. **字段来源**：本文件由 `arxiv_paper_index` 表生成，不再手工维护字段顺序

---

*最后更新：2026-11-05*
"""

    STAGE.write_text(doc, encoding="utf-8")
    print(f"生成 {len(rows)} 条 → {STAGE}（{len(doc)} 字符）")
    if "--write" in sys.argv:
        TARGET.write_text(doc, encoding="utf-8")
        print(f"已覆盖 {TARGET}")


if __name__ == "__main__":
    main()
