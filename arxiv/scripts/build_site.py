#!/usr/bin/env python3
"""双语论文静态网站构建入口。

用法:
    python3 <skill_dir>/scripts/build_site.py [--out site] [--only ID ...] [--strict]
"""
from __future__ import annotations

import argparse
import html as _html
import json
import re as _re
import shutil
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))

from sitegen import convert as conv_mod
from sitegen import figures as fig_mod
from sitegen import references as ref_mod
from sitegen.assemble import build_index_html, build_paper_html
from sitegen.discover import PaperSrc, discover_papers
from sitegen.mathrender import render_math
from sitegen.metadata import extract_meta
from sitegen.numbering import build_label_numbers, replace_refs
from sitegen.preprocess import mark_cites, mark_zhstyle, normalize_float_envs
from sitegen.texsource import TexSource, find_main_tex, load_tex


@dataclass
class BuildReport:
    built: list = field(default_factory=list)
    skipped: list = field(default_factory=list)  # [(paper_id, 原因)]
    warnings: list = field(default_factory=list)


_PANDOC_MATH_RE = _re.compile(r'<span class="math (inline|display)">(.*?)</span>', _re.S)


def _render_refs_math(refs_html: str) -> str:
    """参考文献中的 pandoc mathjax span（\\(..\\)/\\[..\\]）→ KaTeX 渲染；无数学原样返回。"""
    matches = list(_PANDOC_MATH_RE.finditer(refs_html))
    if not matches:
        return refs_html
    from sitegen.convert import MathItem

    items, spans = [], []
    for i, m in enumerate(matches):
        tex = _html.unescape(m.group(2)).strip()
        if tex.startswith("\\(") and tex.endswith("\\)"):
            tex = tex[2:-2].strip()
        elif tex.startswith("\\[") and tex.endswith("\\]"):
            tex = tex[2:-2].strip()
        items.append(MathItem(item_id=f"rm{i}", tex=tex, display=m.group(1) == "display"))
        spans.append(m.span())
    mapping = render_math(items)
    out, prev = [], 0
    for i, (a, b) in enumerate(spans):
        out.append(refs_html[prev:a])
        out.append(mapping[f"rm{i}"])
        prev = b
    out.append(refs_html[prev:])
    return "".join(out)


def _render_refs_html(entries) -> str:
    items = "\n".join(
        f'<li id="bib-{_html.escape(e.key, quote=True)}">{e.html}</li>' for e in entries
    )
    return _render_refs_math(f'<ol class="refs">\n{items}\n</ol>')


def _convert_cover(paper: PaperSrc, stem: str, out_assets: Path, warns: list) -> str | None:
    """把 meta.cover 指定的图转成 assets/<stem>.png，再产出 ≤640px JPEG 缩略图。
    返回缩略图 stem；任何一步失败返回 None（书架退回占位渐变）。"""
    hit = None
    for f in paper.src_dir.rglob("*"):
        ext = f.suffix.lower() if f.is_file() else ""
        if ext not in fig_mod._BITMAP_EXTS and ext != ".pdf":
            continue
        if "old" in f.relative_to(paper.src_dir).parts:
            continue
        if f.stem == stem:
            hit = f
            break
    if hit is None:
        warns.append(f"封面图未找到: {stem}")
        return None
    out_assets.mkdir(parents=True, exist_ok=True)
    dest = out_assets / f"{stem}.png"
    try:
        if hit.suffix.lower() == ".pdf":
            if not fig_mod._pdf_to_png(hit, dest.with_suffix("")):
                raise RuntimeError("pdftoppm failed")
            if fig_mod._png_width(dest) > 1600 and not fig_mod._pdf_to_png(hit, dest.with_suffix(""), 1600):
                raise RuntimeError("pdftoppm rescale failed")
        else:
            shutil.copyfile(hit, dest)
    except Exception as e:
        warns.append(f"封面转换失败: {stem} ({e})")
        return None
    thumb = fig_mod.make_cover_thumb(dest, out_assets, stem)
    if thumb is None:
        warns.append(f"封面缩略图生成失败（书架用占位渐变）: {stem}")
        return None
    return stem


def render_paper_core(
    paper: PaperSrc, site_root: Path, workdir: Path, assets_dir: Path | None = None
) -> tuple:
    """转换管线核心（封面除外）：返回 (meta, conv, figmap, mathmap, refs_html, out_assets, warns)。
    assets_dir=None 时默认 site_root/papers/<pid>/assets（站内阅读页布局）。"""
    pid = paper.paper_id
    out_assets = assets_dir if assets_dir is not None else site_root / "papers" / pid / "assets"
    warns: list = []

    tex = load_tex(find_main_tex(paper.src_dir))
    body = normalize_float_envs(tex.body)
    body = mark_zhstyle(body)
    body = mark_cites(body)
    labels = build_label_numbers(body)
    body, ref_warns = replace_refs(body, labels)
    warns += [f"未解析引用 label: {w}" for w in ref_warns]

    # 参考文献先行：cite_map 需在 pandoc 转换前就绪（Pre-flight 裁定）
    entries = []
    bbl = ref_mod.ensure_bbl(paper, body, workdir)
    if bbl is not None:
        entries = ref_mod.parse_bbl(bbl)
    else:
        embedded = ref_mod.parse_embedded_thebibliography(body)
        if embedded:
            entries = embedded
        else:
            warns.append("无参考文献来源（无 .bbl 且无内嵌 thebibliography）")
    cite_map = ref_mod.cite_numbers(entries) if entries else {}
    refs_html = _render_refs_html(entries) if entries else ""

    conv = conv_mod.convert_paper(TexSource(body=body, macros=tex.macros, usepackages=tex.usepackages), cite_map=cite_map)
    warns += conv.warnings

    mathmap = render_math(conv.math)
    figmap, fig_warns = fig_mod.prepare_figures(paper.src_dir, conv.images, out_assets, tex.macros, tex.usepackages)
    warns += fig_warns
    for snip in conv.tikz_snippets:
        png = fig_mod.compile_tikz(
            snip["snippet"], tex.macros, tex.usepackages, workdir / f"tikz-{pid}-{snip['idx']}",
            paper_dir=paper.src_dir,
        )
        if png is not None:
            name = f"tikz_{snip['idx']}.png"
            out_assets.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(png, out_assets / name)
            figmap[f"__TIKZ__{snip['idx']}__"] = name
        else:
            figmap[f"__TIKZ__{snip['idx']}__"] = None
            warns.append(f"tikz 片段编译失败: {pid}#{snip['idx']}（已占位降级）")

    meta = extract_meta(paper)
    return meta, conv, figmap, mathmap, refs_html, out_assets, warns


def build_paper(paper: PaperSrc, site_root: Path, workdir: Path, warns_out: list) -> tuple:
    pid = paper.paper_id
    out_paper = site_root / "papers" / pid
    meta, conv, figmap, mathmap, refs_html, out_assets, warns = render_paper_core(paper, site_root, workdir)
    if meta.cover:
        meta.cover = _convert_cover(paper, meta.cover, out_assets, warns)
    build_paper_html(paper, meta, conv, figmap, mathmap, refs_html, out_paper / "index.html")
    warns_out.extend(f"[{pid}] {w}" for w in warns)
    return meta, warns


def build_site(repo_root: Path, out: Path = Path("site"), only: list | None = None, strict: bool = False) -> BuildReport:
    report = BuildReport()
    site_root = Path(out)
    papers = discover_papers(repo_root)
    if only:
        wanted = set(only)
        papers = [p for p in papers if p.paper_id in wanted]

    # 静态资源
    assets_src = Path(__file__).resolve().parent / "sitegen" / "templates" / "assets"
    out_assets = site_root / "assets"
    out_assets.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(assets_src / "site.css", out_assets / "site.css")
    shutil.copyfile(assets_src / "site.js", out_assets / "site.js")
    katex_dist = Path(__file__).resolve().parent / "sitegen" / "node" / "node_modules" / "katex" / "dist"
    katex_out = out_assets / "katex"
    katex_out.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(katex_dist / "katex.min.css", katex_out / "katex.min.css")
    fonts_out = katex_out / "fonts"
    fonts_out.mkdir(parents=True, exist_ok=True)
    for f in (katex_dist / "fonts").glob("*"):
        if f.is_file():
            shutil.copyfile(f, fonts_out / f.name)

    metas = []
    with tempfile.TemporaryDirectory(prefix="sitegen-") as td:
        workdir = Path(td)
        for paper in papers:
            try:
                meta, _ = build_paper(paper, site_root, workdir, report.warnings)
                metas.append(meta)
                report.built.append(paper.paper_id)
            except Exception as e:
                report.skipped.append((paper.paper_id, f"{type(e).__name__}: {e}"))
    metas.sort(key=lambda m: m.arxiv_id or "", reverse=True)
    metas.sort(key=lambda m: m.arxiv_id is None)
    # --only 增量构建：与既有书架数据合并（spec §6.10），避免全站书架被子集覆盖
    idx_path = site_root / "index.html"
    if idx_path.is_file() and only:
        try:
            m = _re.search(r'<script id="paper-data" type="application/json">(.*?)</script>', idx_path.read_text(encoding="utf-8"), _re.S)
            if m:
                old = json.loads(m.group(1).replace("<\\/", "</")).get("papers", [])
                have = {meta.paper_id for meta in metas}
                merged = [meta for meta in metas]
                for entry in old:
                    if entry.get("id") not in have:
                        ns = SimpleNamespace(
                            paper_id=entry.get("id", ""),
                            zh_title=entry.get("zh", ""),
                            en_title=entry.get("en", ""),
                            abstract_zh=entry.get("abs", ""),
                            arxiv_id=entry.get("arxiv") or None,
                            lang=entry.get("lang", "zh"),
                            cover=(entry.get("cover") or "").removesuffix(".jpg") or None,
                        )
                        merged.append(ns)
                metas = merged
                metas.sort(key=lambda m2: m2.arxiv_id or "", reverse=True)
                metas.sort(key=lambda m2: m2.arxiv_id is None)
        except Exception:
            pass  # 既有 index 解析失败 → 退化为仅本次构建
    build_index_html(metas, idx_path)

    for pid, why in report.skipped:
        print(f"[skip] {pid}: {why}")
    for w in report.warnings:
        print(f"[warn] {w}")
    print(f"built={len(report.built)} skipped={len(report.skipped)} warnings={len(report.warnings)}")
    if strict and report.skipped:
        raise SystemExit(1)
    return report


def main() -> None:
    ap = argparse.ArgumentParser(description="构建双语论文静态网站")
    ap.add_argument("--out", default="site")
    ap.add_argument("--only", nargs="*", help="只构建指定论文（paper_id）")
    ap.add_argument("--strict", action="store_true", help="任何一篇失败即非零退出")
    args = ap.parse_args()
    repo_root = Path(__file__).resolve().parents[1]
    build_site(repo_root, out=Path(args.out), only=args.only, strict=args.strict)


if __name__ == "__main__":
    main()
