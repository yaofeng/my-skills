import subprocess
from pathlib import Path

import pytest


def test_tikz_extracted_as_placeholder():
    from sitegen.convert import convert_paper
    from sitegen.texsource import TexSource

    body = "\\begin{tikzpicture}\\draw (0,0) -- (1,1);\\end{tikzpicture}\n\nAfter."
    res = convert_paper(TexSource(body=body, macros="", usepackages=[]))
    assert "__TIKZ__0__" in res.html
    assert len(res.tikz_snippets) == 1
    assert "tikzpicture" in res.tikz_snippets[0]["snippet"]


def test_diagbox_table_extracted():
    from sitegen.convert import convert_paper
    from sitegen.texsource import TexSource

    body = "\\begin{table}\n\\begin{tabular}{cc}\\diagbox{A}{B} & C\\\\\n\\end{tabular}\\end{table}"
    res = convert_paper(TexSource(body=body, macros="", usepackages=[]))
    assert "__TIKZ__0__" in res.html
    assert len(res.tikz_snippets) == 1
    assert "tabular" in res.tikz_snippets[0]["snippet"]


def test_compile_tikz_ok_and_broken(tmp_path):
    from sitegen.figures import compile_tikz

    ok = compile_tikz("\\tikz \\draw (0,0) -- (1,1);", "", ["tikz"], tmp_path / "w1")
    assert ok is not None and ok.exists()
    bad = compile_tikz("\\tikz \\draw nonsense;", "", ["tikz"], tmp_path / "w2")
    assert bad is None


def test_compile_tikz_copies_sty_and_adapts_table(tmp_path):
    """论文自带 .sty 复制进编译目录；表格片段适配 standalone：
    双语哨兵→换行、table 浮动→center、\\caption→\\captionof（caption 包外可用）。"""
    from sitegen.figures import compile_tikz

    paper_dir = tmp_path / "src"
    paper_dir.mkdir()
    (paper_dir / "mybrand.sty").write_text(
        "\\ProvidesPackage{mybrand}\n\\newcommand{\\brandmark}{BRAND}\n", encoding="utf-8"
    )
    snippet = (
        "\\begin{table}[t]\\centering\\caption{EN text.@@ZHSPLIT@@中文说明}\n"
        "\\brandmark\\\\\n\\begin{tabular}{c}x\\end{tabular}\\end{table}"
    )
    out = compile_tikz(
        snippet, "\\usepackage{mybrand}\n", ["tikz"], tmp_path / "w", paper_dir=paper_dir
    )
    assert out is not None and out.exists()
    tex = (tmp_path / "w" / "main.tex").read_text(encoding="utf-8")
    assert "@@ZHSPLIT@@" not in tex
    assert "\\begin{table}" not in tex and "\\begin{center}" in tex
    assert "\\captionof{table}{" in tex
    assert "\\usepackage{caption}" in tex


def test_prepare_figures_real_pdf(REPO_ROOT, tmp_path):
    from sitegen.figures import prepare_figures

    # 任选一个双语层真实工程验证真实 PDF → PNG 转换（数据驱动，不锚定具体论文）
    paper = next(
        d for d in sorted((REPO_ROOT / "source" / "bilingual").iterdir())
        if d.is_dir() and (d / "main.tex").is_file()
    )
    cand = None
    for pat in ("static/*.pdf", "figures/*.pdf", "*.pdf"):
        hits = sorted(paper.glob(pat))
        if hits:
            cand = hits[0].relative_to(paper).as_posix()
            break
    assert cand, f"{paper} 下未找到 PDF 图"
    figmap, warns = prepare_figures(paper, [cand], tmp_path, "", [])
    assert figmap[cand].endswith(".png")
    assert (tmp_path / figmap[cand]).exists()
    assert warns == []


def test_prepare_figures_honors_graphicspath(tmp_path):
    from sitegen.figures import prepare_figures

    paper = tmp_path / "2601.00003-Test"
    (paper / "figures" / "planning").mkdir(parents=True)
    minimal_pdf = (
        b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
        b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
        b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 72 72]>>endobj\n"
        b"xref\n0 4\n0000000000 65535 f \ntrailer<</Size 4/Root 1 0 R>>\nstartxref\n9\n%%EOF\n"
    )
    (paper / "figures" / "planning" / "teaser.pdf").write_bytes(minimal_pdf)
    figmap, warns = prepare_figures(
        paper, ["planning/teaser"], tmp_path / "out", "\\graphicspath{{figures/}}", []
    )
    assert warns == []
    key = [k for k in figmap if k.endswith("teaser")][0]
    assert (tmp_path / "out" / figmap[key]).exists()


def test_pdf_to_png_crops_page_margins(tmp_path):
    """article 类整页 PDF（大白边）转 PNG 必须裁掉页边距，只留内容区。"""
    import subprocess
    from sitegen.figures import _pdf_to_png, _png_width

    tex = (
        "\\documentclass{article}\n\\usepackage{tikz}\n"
        "\\begin{document}\n\\begin{tikzpicture}\\draw (0,0) -- (2,1);\\end{tikzpicture}\n\\end{document}\n"
    )
    (tmp_path / "big.tex").write_text(tex, encoding="utf-8")
    subprocess.run(["xelatex", "-interaction=nonstopmode", "big.tex"], cwd=tmp_path,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
    big = tmp_path / "big.pdf"
    assert big.is_file()
    assert _pdf_to_png(big, tmp_path / "out"), "转换失败"
    w = _png_width(tmp_path / "out.png")
    assert 0 < w < 900, f"白边未裁：宽度 {w}px（A4@150dpi 约 1240px）"


def test_extract_macros_carries_usetikzlibrary():
    r"""\usetikzlibrary{arrows.meta} 必须进宏提取：compile_tikz 独立编译时缺库
    会报 Unknown arrow tip kind 'Stealth'（独立编译失败）。"""
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
    from sitegen.texsource import extract_macros

    src = "\\usepackage{tikz}\n\\usetikzlibrary{arrows.meta,positioning}\n\\newcommand{\\x}{y}\n"
    m = extract_macros(src)
    assert "\\usetikzlibrary{arrows.meta,positioning}" in m


def test_compile_tikz_copies_includegraphics_assets(tmp_path):
    r"""tikzpicture 内嵌 \includegraphics 时，被引用图片必须复制进编译目录
    （只复制 .sty/.cls 时报 File not found）。"""
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
    from sitegen.figures import compile_tikz

    paper = tmp_path / "paper"
    (paper / "static").mkdir(parents=True)
    # 标准 1x1 PNG（合法字节，xdvipdfmx 可嵌入）
    import base64

    png = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="
    )
    (paper / "static" / "pic.png").write_bytes(png)
    snippet = (
        "\\begin{tikzpicture}\n"
        "\\node at (0,0) {\\includegraphics[width=2cm]{static/pic.png}};\n"
        "\\end{tikzpicture}"
    )
    out = compile_tikz(snippet, "", ["tikz"], tmp_path / "work", paper_dir=paper)
    assert out is not None and out.is_file()


def test_compile_tikz_suppresses_paper_sty_page_furniture(tmp_path):
    r"""论文自带 .sty 的排版副作用不得进渲染：lineno 行号（\AtBeginDocument 钩子
    开启，页首 \pagestyle{empty} 管不住）与 fancyhdr 页码（sty 内 \pagestyle{fancy}
    覆盖 empty）都是墨迹，pdfcrop 会把它们裁进图里 → 整页高度的空白图（行号+页码+大片空白）。"""
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
    from sitegen.figures import _png_height, compile_tikz

    paper = tmp_path / "src"
    paper.mkdir()
    (paper / "pollute.sty").write_text(
        "\\ProvidesPackage{pollute}\n"
        "\\RequirePackage{lineno}\n"
        "\\RequirePackage{fancyhdr}\n"
        "\\pagestyle{fancy}\n\\fancyhf{}\n\\cfoot{\\thepage}\n"
        "\\AtBeginDocument{\\linenumbers}\n"
        "\\newcommand{\\pollmark}{M}\n",
        encoding="utf-8",
    )
    out = compile_tikz(
        "\\pollmark", "\\usepackage{pollute}\n", ["tikz"], tmp_path / "work", paper_dir=paper
    )
    assert out is not None and out.is_file()
    h = _png_height(out)
    assert 0 < h < 500, f"页面家具未压制：高度 {h}px（行号/页码污染时约 1700px）"


def _write_png(path, w, h):
    """纯 stdlib 生成合法 PNG（RGBA 实心块），用于测裁剪比例。"""
    import struct
    import zlib

    def chunk(typ, data):
        c = struct.pack(">I", len(data)) + typ + data
        return c + struct.pack(">I", zlib.crc32(typ + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    raw = b"".join(b"\x00" + b"\x33\x66\x99\xff" * w for _ in range(h))
    data = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))
    path.write_bytes(data)


def test_compile_tikz_suppresses_shipout_overlay_ruler(tmp_path):
    r"""会议模板的竖尺/行号（ICLR/CVPR 系：\AddToShipoutPicture + \ifxxxfinal\else
    在每次 shipout 画页边零填充行号尺）是墨迹，\thispagestyle 管不住、pdfcrop
    会裁进图里（行号尺污染整图）。构建必须清掉 shipout 覆盖层。"""
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
    from sitegen.figures import _png_height, compile_tikz

    paper = tmp_path / "src"
    paper.mkdir()
    (paper / "rulerpollute.sty").write_text(
        "\\ProvidesPackage{rulerpollute}\n"
        "\\RequirePackage{eso-pic}\n"
        "\\RequirePackage{xcolor}\n"
        "\\newif\\ifrpfinal\n"
        "\\AddToShipoutPicture{%\n"
        "  \\ifrpfinal\\else\n"
        "    \\color[rgb]{.7,.7,.7}%\n"
        "    \\AtTextUpperLeft{\\put(\\LenToUnit{-30pt},\\LenToUnit{-760pt}){\\rule{8pt}{760pt}}}%\n"
        "  \\fi}\n"
        "\\newcommand{\\rulermark}{R}\n",
        encoding="utf-8",
    )
    out = compile_tikz(
        "\\rulermark", "\\usepackage{rulerpollute}\n", ["tikz"], tmp_path / "work", paper_dir=paper
    )
    assert out is not None and out.is_file()
    h = _png_height(out)
    assert 0 < h < 500, f"shipout 覆盖层未压制：高度 {h}px（竖尺污染时约 1500px）"


def test_compile_tikz_wide_linewidth_figure_not_clipped(tmp_path):
    r"""论文模板把文本块改窄并放在页中时，tikz 内嵌 \includegraphics[width=\linewidth]
    会从文本左边距起排：图宽若按 \paperwidth/默认版式计算就超出右页边被**裁掉**
    （图例被竖直截断）。构建须把文本块拉满页宽、左边距归零，
    让整张图完整落在页内（pdfcrop 再裁到内容区）。"""
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
    from sitegen.figures import _png_height, _png_width, compile_tikz

    paper = tmp_path / "src2"
    paper.mkdir()
    (paper / "narrowtex.sty").write_text(
        "\\ProvidesPackage{narrowtex}\n"
        "\\setlength{\\textwidth}{5.5true in}\n"
        "\\setlength{\\linewidth}{\\textwidth}\n"
        "\\setlength{\\oddsidemargin}{3in}\n",
        encoding="utf-8",
    )
    img = tmp_path / "wide.png"
    _write_png(img, 200, 80)  # 宽高比 2.5
    snippet = "\\includegraphics[width=\\linewidth]{" + str(img) + "}"
    out = compile_tikz(
        snippet, "\\usepackage{narrowtex}\n", ["tikz", "graphicx"], tmp_path / "work2",
        paper_dir=paper,
    )
    assert out is not None and out.is_file()
    ratio = _png_width(out) / max(1, _png_height(out))
    assert abs(ratio - 2.5) / 2.5 < 0.12, f"图被页面裁切：宽高比 {ratio:.2f}（期望 ≈2.5）"


def test_compile_tikz_algorithm2e_renders(tmp_path):
    r"""texsource 抽 usepackages 时剥掉了 algorithm2e 的选项（[lined,boxed,ruled,
    norelsize,algo2e,linesnumbered]），standalone 编译 `\usepackage{algorithm2e}`
    无 algo2e 选项时环境名是 algorithm 而非 algorithm2e → Undefined environment，
    PNG 编不出来（哨兵占位降级根因）。含 algorithm2e 环境的
    片段编译时必须重新注入选项。"""
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
    from sitegen.figures import compile_tikz

    snippet = (
        "\\begin{algorithm2e}[H]\n"
        "\\caption{Sampling.\\newline{} \\texorpdfstring{\\zhstyle}{}采样}\n"
        "\\SetKwInOut{Input}{输入}\n"
        "\\Input{$x$, level $\\ell$}\n"
        "\\For{$i\\leftarrow 1$ \\KwTo $n$}{\n"
        "$x \\leftarrow x + 1$\n}\n"
        "\\end{algorithm2e}"
    )
    macros = "\\newcommand{\\zhstyle}{}\n"
    out = compile_tikz(snippet, macros, ["algorithm2e", "hyperref"], tmp_path / "w")
    assert out is not None and out.is_file(), "algorithm2e 片段编译失败"
    tex = (tmp_path / "w" / "main.tex").read_text(encoding="utf-8")
    assert "algo2e" in tex, "未注入 algo2e 选项（环境名对不上）"


def test_compile_tikz_prunes_unused_icon_font_packages(tmp_path):
    r"""usepackages 里的 fontawesome/fontawesome5 依赖系统装好的图标字体，
    缺字体时整个 standalone 编译直接炸。
    片段里没有任何 \fa 命令时必须剔除这两个包。"""
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
    from sitegen.figures import compile_tikz

    snippet = (
        "\\begin{algorithm2e}[H]\n"
        "\\caption{Sampling.\\newline{} \\texorpdfstring{\\zhstyle}{}采样}\n"
        "\\SetKwInOut{Input}{输入}\n"
        "\\Input{$x$}\n"
        "\\end{algorithm2e}"
    )
    macros = "\\newcommand{\\zhstyle}{}\n"
    pkgs = ["algorithm2e", "hyperref", "fontawesome", "fontawesome5"]
    out = compile_tikz(snippet, macros, pkgs, tmp_path / "w")
    assert out is not None and out.is_file(), "fontawesome 缺字体导致编译失败"
    tex = (tmp_path / "w" / "main.tex").read_text(encoding="utf-8")
    assert "fontawesome" not in tex, "未用的图标字体包应剔除"


def test_compile_tikz_zh_mark_at_group_start_not_linebreak(tmp_path):
    r"""算法行首的 {\zhstyle …} 组（双语续行惯例）里的双语哨兵不能替换成 \\：
    \\ 落在 algorithm2e 行首的竖直模式会报 'There's no line here to end'
    （独立编译失败根因之一）。组首/行首哨兵直接删除，
    行中哨兵维持 \\ 换行。"""
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
    from sitegen.figures import compile_tikz

    snippet = (
        "\\begin{algorithm2e}[H]\n"
        "\\caption{Cap@@ZHSPLIT@@题}\n"
        "$x \\leftarrow 1$\;\n"
        "{@@ZHSPLIT@@ 给定前缀 $x$，继续。}\;\n"
        "@@ZHSPLIT@@ 行首续行。\;\n"
        "\\end{algorithm2e}"
    )
    out = compile_tikz(snippet, "", ["algorithm2e"], tmp_path / "w")
    assert out is not None and out.is_file(), "组首哨兵变 \\\\ 导致编译失败"
    tex = (tmp_path / "w" / "main.tex").read_text(encoding="utf-8")
    assert "{\\\\ 给定前缀" not in tex, "组首哨兵不得变成 \\\\"
    assert "Cap\\\\题" in tex, "行中哨兵维持换行"


def test_prepare_figures_substitutes_eps_with_pdf(tmp_path):
    """EN 源引用 .eps（arXiv 常见）而工程内只有同名 .pdf（C2 转换产物）：
    扩展名回退必须按同基名替换匹配，而不是把扩展名追加到引用尾部——
    否则该图 __MISSING__（整篇 eps 引用的论文图全丢）。"""
    from sitegen.figures import prepare_figures

    paper = tmp_path / "2601.00004-Test"
    paper.mkdir()
    minimal_pdf = (
        b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
        b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
        b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 72 72]>>endobj\n"
        b"xref\n0 4\n0000000000 65535 f \ntrailer<</Size 4/Root 1 0 R>>\nstartxref\n9\n%%EOF\n"
    )
    (paper / "figure1.pdf").write_bytes(minimal_pdf)
    figmap, warns = prepare_figures(paper, ["figure1.eps"], tmp_path / "out", "", [])
    assert warns == [], warns
    assert (tmp_path / "out" / "figure1.png").is_file()


def test_compile_tikz_eps_reference_uses_pdf(tmp_path):
    """tikz 片段内嵌 \\includegraphics 引用 .eps 而工程内只有 .pdf：
    复制时按替换式解析（xelatex/graphicx 无法直接收 eps），
    并把片段内引用改写为实际复制名，否则编译 File not found。"""
    from sitegen.figures import compile_tikz

    import subprocess

    paper_dir = tmp_path / "src"
    paper_dir.mkdir()
    # xdvipdfmx 拒收手工构造的退化 PDF：用 xelatex 现场生成真 PDF 作图源
    gen = (
        "\\documentclass{standalone}\\usepackage{tikz}\n"
        "\\begin{document}\\begin{tikzpicture}\\draw (0,0) -- (2,1);\\end{tikzpicture}\\end{document}\n"
    )
    (paper_dir / "gen.tex").write_text(gen, encoding="utf-8")
    subprocess.run(
        ["xelatex", "-interaction=nonstopmode", "gen.tex"], cwd=paper_dir,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120,
    )
    assert (paper_dir / "gen.pdf").is_file(), "测试自备 PDF 生成失败"
    (paper_dir / "figx.pdf").write_bytes((paper_dir / "gen.pdf").read_bytes())
    snippet = "\\begin{tikzpicture}\\node{\\includegraphics[width=2cm]{figx.eps}};\\end{tikzpicture}"
    out = compile_tikz(snippet, "", ["tikz"], tmp_path / "w", paper_dir=paper_dir)
    assert out is not None, "eps 引用未被解析为 pdf，编译失败"
    tex = (tmp_path / "w" / "main.tex").read_text(encoding="utf-8")
    assert "figx.eps" not in tex and "figx.pdf" in tex
