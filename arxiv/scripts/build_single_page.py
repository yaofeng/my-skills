#!/usr/bin/env python3
"""输出双语 HTML（单页自包含）：一篇论文 → 一个 .html 文件 + 同级 <paper_id>/assets/ 图片。

用法:
    python3 <skill_dir>/scripts/build_single_page.py <paper_id> [--out-dir site/papers]

单页在站内阅读页能力（三态语言切换、字体方案、字号、图片悬浮驻留）之上增加：
  1. 右上角「样式」面板：字体配置 + 布局配置（标准 / 宽屏，图片宽度自适应）；
  2. 目录固定不随正文滚动（sticky + 独立滚动条）；
  3. 正文引用序号鼠标悬浮直接显示参考文献条目。

自包含约束：CSS/JS/KaTeX 全部内联，KaTeX 字体内嵌 base64 woff2，
打开页面零网络请求（file:// 可直接打开）。图片走同级 assets 目录相对路径。
"""
from __future__ import annotations

import argparse
import base64
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from build_site import render_paper_core
from sitegen.assemble import build_paper_html
from sitegen.discover import discover_papers

_TEMPLATES = Path(__file__).resolve().parent / "sitegen" / "templates"


def _inline_katex_css() -> str:
    """katex.min.css → 字体内嵌 base64（仅保留 woff2 源），其余 url 全消灭。"""
    dist = Path(__file__).resolve().parent / "sitegen" / "node" / "node_modules" / "katex" / "dist"
    css = (dist / "katex.min.css").read_text(encoding="utf-8")

    def repl(m: "re.Match") -> str:
        font = dist / m.group(1)
        b64 = base64.b64encode(font.read_bytes()).decode("ascii")
        return f'url(data:font/woff2;base64,{b64}) format("woff2")'

    return re.sub(
        r'url\((fonts/[^)]+\.woff2)\)\s*format\("woff2"\)'
        r"(?:\s*,\s*url\([^)]+\)\s*format\(\"(?:woff|truetype|opentype)\"\))*",
        repl,
        css,
    )


def build_single_page(repo_root: Path, paper_id: str, out_dir: Path) -> Path:
    papers = {p.paper_id: p for p in discover_papers(repo_root)}
    if paper_id not in papers:
        raise SystemExit(f"未找到论文: {paper_id}")
    paper = papers[paper_id]
    out_dir.mkdir(parents=True, exist_ok=True)
    assets_dir = out_dir / paper_id / "assets"

    with tempfile.TemporaryDirectory(prefix="singlepage-") as td:
        meta, conv, figmap, mathmap, refs_html, _out_assets, warns = render_paper_core(
            paper, out_dir, Path(td), assets_dir=assets_dir
        )
    for w in warns:
        print(f"[warn] [{paper_id}] {w}")

    out_path = out_dir / f"{paper_id}.html"
    fig_prefix = f"{paper_id}/assets/"
    build_paper_html(
        paper, meta, conv, figmap, mathmap, refs_html, out_path,
        fig_prefix=fig_prefix, template="paper_single.html.tmpl",
    )

    # 内联：站点 CSS / KaTeX（字体 base64）/ 站点 JS
    css = (_TEMPLATES / "assets" / "site.css").read_text(encoding="utf-8")
    js = (_TEMPLATES / "assets" / "site.js").read_text(encoding="utf-8")
    page = (
        out_path.read_text(encoding="utf-8")
        .replace("__KATEX_CSS__", _inline_katex_css())
        .replace("__CSS__", css)
        .replace("__JS__", js)
    )
    out_path.write_text(page, encoding="utf-8")
    print(f"OK {out_path}（图片目录: {assets_dir}）")
    return out_path


def main() -> None:
    ap = argparse.ArgumentParser(description="输出单页自包含双语 HTML")
    ap.add_argument("paper_id", help="论文 ID，如 2501.00001-DemoModel")
    ap.add_argument("--out-dir", default="site/papers", help="输出目录（默认 site/papers）")
    args = ap.parse_args()
    repo_root = Path(__file__).resolve().parents[1]
    build_single_page(repo_root, args.paper_id, Path(args.out_dir))


if __name__ == "__main__":
    main()
