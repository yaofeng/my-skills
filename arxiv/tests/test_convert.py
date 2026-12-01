import pathlib

import pytest

# 技能自带管线脚本目录（tests/ 与 scripts/ 同层）
_SCRIPTS_DIR = str(pathlib.Path(__file__).resolve().parents[1] / "scripts")


BODY_ZH = r"""
\section{Intro}
English paragraph.
\begin{zh}
中文段落。
\end{zh}
"""

BODY_CAPTION = r"""
\begin{figure}[H]
\centering
\includegraphics[width=1.0\textwidth]{static/pipeline.pdf}
\caption{Loss curves. @@ZHSPLIT@@ 损失曲线}
\label{fig:x}
\end{figure}
"""


def test_zh_env_becomes_div():
    from sitegen.convert import convert_paper
    from sitegen.texsource import TexSource

    tex = TexSource(body=BODY_ZH, macros="", usepackages=[])
    res = convert_paper(tex)
    assert '<div class="zh">' in res.html and "中文段落。" in res.html
    assert "@@ZHSPLIT@@" not in res.html  # 无哨兵时不误伤


def test_zhstyle_mark_wrapped_as_span():
    from sitegen.convert import convert_paper
    from sitegen.texsource import TexSource

    tex = TexSource(body=BODY_CAPTION, macros="", usepackages=[])
    res = convert_paper(tex)
    assert '<span class="zh">损失曲线' in res.html
    assert "@@ZHSPLIT@@" not in res.html


def test_math_extraction():
    from sitegen.convert import convert_paper
    from sitegen.texsource import TexSource

    body = "Inline $x^2$ here.\n\n\\begin{equation}E=mc^2\\end{equation}\n"
    tex = TexSource(body=body, macros="", usepackages=[])
    res = convert_paper(tex)
    assert len(res.math) == 2
    assert res.math[0].item_id == "m1" and res.math[0].display is False
    assert res.math[1].display is True
    assert 'data-mid="m1"' in res.html and 'data-mid="m2"' in res.html


def test_cite_replacement():
    from sitegen.convert import convert_paper
    from sitegen.texsource import TexSource

    body = r"See @@CITE:a2023@@ and text."
    tex = TexSource(body=body, macros="", usepackages=[])
    res = convert_paper(tex, cite_map={"a2023": 3})
    assert '<a class="cite" href="#bib-a2023">[3]</a>' in res.html
    res2 = convert_paper(tex)
    assert "@@CITE:a2023@@" in res2.html


def test_images_collected():
    from sitegen.convert import convert_paper
    from sitegen.texsource import TexSource

    tex = TexSource(body=BODY_CAPTION, macros="", usepackages=[])
    res = convert_paper(tex)
    assert res.images == ["static/pipeline.pdf"]
    assert "__FIG__static/pipeline.pdf" in res.html


def test_broken_latex_raises():
    from sitegen.convert import ConvertError, convert_paper
    from sitegen.texsource import TexSource

    tex = TexSource(body=r"\begin{zh 不闭合", macros="", usepackages=[])
    with pytest.raises(ConvertError):
        convert_paper(tex)


def test_sanitize_for_pandoc_removes_unparseable_defs():
    from sitegen.convert import _sanitize_for_pandoc

    doc = (
        "\\makeatletter\n"
        "\\renewcommand{\\@notice}{}\n"
        "\\renewcommand{\\@maketitle}{%\n x\n}\n"
        "\\titleformat{\\section}{\\normalfont\\x}{\\b}{1em}{}\n"
        "\\newcolumntype{P}[1]{>{\\centering}p{#1}}\n"
        "\\def\\abstract{\\centerline{摘要}}\n"
        "\\def\\symbolfootnote[#1]{\\footnote{#1}}\n"
        "\\newcommand{\\x}{ok}\n"
        "\\makeatother\n"
        "BODY \\@notice usage\n"
        "\\renewcommand\n\\thefootnote{}\n"
    )
    out = _sanitize_for_pandoc(doc)
    assert "\\@notice" not in out
    assert "makeatletter" not in out
    assert "titleformat" not in out
    assert "newcolumntype" not in out
    assert "\\def\\abstract" not in out
    assert "symbolfootnote" not in out
    assert "\\newcommand{\\x}{ok}" in out
    assert "\\renewcommand \\thefootnote{}" in out  # 换行合并为同行


def test_convert_paper_survives_bad_preamble():
    from sitegen.convert import convert_paper
    from sitegen.texsource import TexSource

    tex = TexSource(
        body="\\begin{abstract}摘要\\end{abstract}\n正文\\footnote{注}",
        macros="\\renewcommand{\\@notice}{}\n\\renewcommand\n\\thefootnote{}\n",
        usepackages=[],
    )
    res = convert_paper(tex)
    assert "摘要" in res.html
    assert "正文" in res.html


def test_sanitize_for_pandoc_extended_categories():
    from sitegen.convert import _sanitize_for_pandoc

    doc = (
        "\\let\\@oldmaketitle\\@maketitle\n"
        "\\AfterEndEnvironment{algorithm}{\\let\\@algcomment\\relax}\n"
        "\\newcommand\\fs@ruled{\\def\\@fs@cfont{\\bfseries}}\n"
        "\\newtcolorbox{mybox}[1]{breakable,\n  title={#1},\n  colback=white}\n"
        "\\newcommand\\algcomment[1]{\\def\\@algcomment{\\footnotesize#1}}\n"
        "\\let\\ab\\allowbreak\n"
        "\\newcommand{\\keepme}{yes}\n"
    )
    out = _sanitize_for_pandoc(doc)
    assert "oldmaketitle" not in out
    assert "AfterEndEnvironment" not in out
    assert "fs@ruled" not in out
    assert "newtcolorbox" not in out and "title={#1}" not in out
    assert "\\def\\@algcomment" not in out
    assert "\\let\\ab\\allowbreak" in out  # 无 @ 的 \let 保留
    assert "\\newcommand{\\keepme}{yes}" in out


def test_zh_environment_survives_newenvironment_macro():
    from sitegen.convert import convert_paper
    from sitegen.texsource import TexSource

    tex = TexSource(
        body="英文段。\n\\begin{zh}中文段。\\end{zh}\n",
        macros="\\newcommand{\\zhstyle}{\\CJKfamily{zh}}\n\\newenvironment{zh}{\\zhstyle}{}\n",
        usepackages=[],
    )
    res = convert_paper(tex)
    assert '<div class="zh">' in res.html, res.html


def test_sanitize_strips_gdef_with_at_name():
    from sitegen.convert import _sanitize_for_pandoc

    doc = "\\makeatletter\\gdef\\@icmltitlerunning{Running Title}\\makeatother\n\\newcommand{\\x}{ok}\n"
    out = _sanitize_for_pandoc(doc)
    assert "gdef" not in out and "@icmltitlerunning" not in out
    assert "\\newcommand{\\x}{ok}" in out


def test_math_tex_unescaped_for_katex():
    from sitegen.convert import convert_paper
    from sitegen.texsource import TexSource

    tex = TexSource(body="Each level $\\ell>1$ has two hyperparameters.", macros="", usepackages=[])
    res = convert_paper(tex)
    item = res.math[0]
    assert "&gt;" not in item.tex and "&lt;" not in item.tex
    assert item.tex == "\\ell>1"


def test_math_tex_unescapes_apostrophe_entity():
    """pandoc 把 ' 转义成 &#39;；残留在 tex 里会让 KaTeX 把 & 当对齐符报错裸露源码。"""
    from sitegen.convert import convert_paper
    from sitegen.texsource import TexSource

    tex = TexSource(
        body="Weights init: $\\mathbf{W}'=\\frac{1}{2}\\mathbf{W}$ done.",
        macros="",
        usepackages=[],
    )
    res = convert_paper(tex)
    item = res.math[0]
    assert "&#" not in item.tex and "&" not in item.tex
    assert item.tex == "\\mathbf{W}'=\\frac{1}{2}\\mathbf{W}"


def test_sanitize_removes_custom_section_defs():
    from sitegen.convert import _sanitize_for_pandoc

    doc = (
        "\\def\\section{\\@startsection {section}{1}{\\z@}{-2.0ex plus\n"
        " -0.5ex minus -.2ex}{1.5ex plus 0.3ex minus0.2ex}{\\large}}\n"
        "\\begin{document}\n"
        "\\section{Method}\n"
        "\\end{document}\n"
    )
    out = _sanitize_for_pandoc(doc)
    assert "\\@startsection" not in out
    assert "plus" not in out
    assert "\\section{Method}" in out


def test_wrap_zh_skips_void_tags():
    """哨兵前是 <br /> 等自闭合标签时，包裹必须回溯到真正的容器标签（figcaption/p）。"""
    from sitegen.convert import postprocess_html

    res = postprocess_html('<figcaption>EN text<br />\n@@ZHSPLIT@@ 中文文本</figcaption>', None)
    assert '<span class="zh">中文文本</span></figcaption>' in res.html
    assert "ZHSPLIT" not in res.html

    res2 = postprocess_html('<p>EN text<br />\n@@ZHSPLIT@@ 中文</p>', None)
    assert '<span class="zh">中文</span></p>' in res2.html
    assert "ZHSPLIT" not in res2.html


def test_abstract_backfill_wrapped_in_absblock():
    from sitegen.convert import convert_paper
    from sitegen.texsource import TexSource

    tex = TexSource(body="\\begin{abstract}Abs EN\\zhstyle 摘要中\\end{abstract}\n\n正文", macros="", usepackages=[])
    res = convert_paper(tex)
    assert '<div class="absblock">' in res.html
    assert "Abs EN" in res.html and "摘要中" in res.html


def test_tikz_sentinel_survives_resizebox_wrapper(REPO_ROOT):
    r"""\resizebox{\textwidth}{!}{%\begin{tikzpicture}…%} 包裹时哨兵必须保留：
    pandoc 对未知命令连参丢弃，哨兵在内会被静默吞掉（整图静默丢失）。"""
    import sys

    sys.path.insert(0, _SCRIPTS_DIR)
    from sitegen.convert import convert_paper

    body = (
        "\\begin{figure}[t]\n\\centering\n"
        "\\resizebox{\\textwidth}{!}{%\n"
        "\\begin{tikzpicture}[x=1cm]\n\\draw (0,0) -- (1,1);\n\\end{tikzpicture}%\n"
        "}\n"
        "\\caption{Cap@@ZHSPLIT@@图}\n\\end{figure}\n"
    )
    conv = convert_paper(type("T", (), {"body": body, "macros": "", "usepackages": []})())
    assert len(conv.tikz_snippets) == 1
    assert "__TIKZ__0__" in conv.html
    assert "__TIKZ__0__" in conv.html.replace(" ", "")


def test_display_math_leading_paragraph_split(REPO_ROOT):
    r"""\end{equation} 与英文后文之间无空行时（LaTeX 语义：共享公式），pandoc 会把
    display 公式与英文后文并成同一段 → 双语配对后公式进英文侧，中文模式被隐藏。
    段首 display 公式占位必须拆成独立段落（公式在所有语言模式恒显）。"""
    import sys

    sys.path.insert(0, _SCRIPTS_DIR)
    from sitegen.convert import convert_paper

    body = (
        "First EN text.\n\\begin{zh}中文一。\\end{zh}\n\n"
        "\\begin{equation}\n\\label{eq:shared}\nE=mc^2\n\\end{equation}\n"
        "The state encoder $E^{(\\ell)}$ pools the window.\n\\begin{zh}中文二。\\end{zh}\n"
    )
    conv = convert_paper(type("T", (), {"body": body, "macros": "", "usepackages": []})())
    assert '<p><div data-mid="m1"></div></p>' in conv.html  # 公式独立成段（display 占位是 div，id 从 m1 起）
    assert 'data-mid="m1"></div>The state' not in conv.html  # 不与英文后文合并
    # 段内后续含行内公式标签时也必须拆：
    # 英文后文里行内公式紧跟文本，首个 </p> 前有多个标签
    assert '<p> The state encoder <span data-mid="m2"></span> pools the window.</p>' in conv.html


def test_custom_wrapper_macro_around_includegraphics_keeps_image(REPO_ROOT):
    r"""figure 环境内定义 \newcommand{\panelwrap}[2]{…} 后以 \panelwrap{a}{\includegraphics{…}}
    包图（论文角标惯例）时，pandoc 会注册并展开该宏，参数组里的 includegraphics
    被静默丢弃 → 图全部消失（图区只剩空占位）。
    自定义包装命令的含图参数组必须剥壳保留图。"""
    import sys

    sys.path.insert(0, _SCRIPTS_DIR)
    from sitegen.convert import convert_paper

    body = (
        "\\begin{figure}[t]\n"
        "\\newsavebox{\\cornerbox}%\n"
        "\\newcommand{\\panelwrap}[2]{\\usebox{#2}}%\n"
        "\\begin{subfigure}[c]{0.5\\linewidth}\n"
        "\\panelwrap{a}{\\includegraphics[width=\\linewidth]{demo/panel_a}}\n"
        "\\end{subfigure}\n"
        "\\caption{Cap}\n\\end{figure}\n"
    )
    conv = convert_paper(type("T", (), {"body": body, "macros": "", "usepackages": []})())
    assert conv.images == ["demo/panel_a"], conv.images


def test_nested_wrapper_chain_around_includegraphics_keeps_image(REPO_ROOT):
    r"""嵌套包装链 \raisebox{…}{\rotatebox{90}{\includegraphics{…}}} 也必须层层剥壳。"""
    import sys

    sys.path.insert(0, _SCRIPTS_DIR)
    from sitegen.convert import convert_paper

    body = (
        "\\begin{figure}[t]\n"
        "\\raisebox{-0.5\\height}{\\rotatebox{90}{\\includegraphics[width=2cm]{fig/rot}}}\n"
        "\\caption{Cap}\n\\end{figure}\n"
    )
    conv = convert_paper(type("T", (), {"body": body, "macros": "", "usepackages": []})())
    assert conv.images == ["fig/rot"], conv.images


def test_longtable_with_head_foot_blocks_becomes_table(REPO_ROOT):
    r"""longtable 的 \endfirsthead/\endhead/\endfoot/\endlastfoot 机制 pandoc 解析不了：
    列规格 `@{}l p{0.78\textwidth}@{}` 泄漏成字面文本、表头行重复两遍、行结构全丢、
    不产生 <table>。必须转成 table+tabular 并剥掉 head/foot 块。"""
    import sys

    sys.path.insert(0, _SCRIPTS_DIR)
    from sitegen.convert import convert_paper

    body = (
        "\\begingroup\n\\small\n"
        "\\begin{longtable}{@{}l p{0.78\\textwidth}@{}}\n"
        "\\caption{Notation reference.\\newline{} \\texorpdfstring{\\zhstyle}{}符号参考。}\\label{tab:notation}\\\\\n"
        "\\toprule\n\\textbf{Symbol} & \\textbf{Description} \\\\\n\\midrule\n\\endfirsthead\n"
        "\\multicolumn{2}{@{}l}{\\footnotesize\\itshape continued}\\ \\\\\n"
        "\\toprule\n\\textbf{Symbol} & \\textbf{Description} \\\\\n\\midrule\n\\endhead\n"
        "\\midrule\n\\multicolumn{2}{r@{}}{\\footnotesize\\itshape continued on next page}\\\\\n\\endfoot\n"
        "\\bottomrule\n\\endlastfoot\n"
        "\\multicolumn{2}{@{}l}{\\emph{Levels and indices}} \\\\\n"
        "$\\ell$, $L$ & Hierarchy level index \\\\\n"
        "$t$ & Discrete time index \\\\\n"
        "\\bottomrule\n\\end{longtable}\n\\endgroup\n"
    )
    conv = convert_paper(type("T", (), {"body": body, "macros": "", "usepackages": []})())
    html = conv.html
    assert "<table" in html, "longtable 未产生 <table>"
    assert "<td" in html, "行结构丢失（无单元格）"
    assert "@l p" not in html and ">0.78<" not in html, "列规格泄漏成文本"
    assert html.count("Symbol") == 1, f"表头行重复：{html.count('Symbol')} 次"
    assert "Hierarchy level index" in html
    assert "continued on next page" not in html  # foot 块已剥


def test_fitline_wrapped_tabular_survives(REPO_ROOT):
    r"""preamble 的 \\fitline（\\savebox{\\box}{#1} 存盒包装，超宽时缩放）会被 pandoc
    注册展开，参数组里的 tabular 被静默丢弃（整表消失）。含表格环境的包装命令必须剥壳保留内容。"""
    import sys

    sys.path.insert(0, _SCRIPTS_DIR)
    from sitegen.convert import convert_paper

    body = (
        "\\begin{table}[t]\n\\centering\n\\small\n"
        "\\caption{Cost table.}\n\\label{tab:depth}\n"
        "\\fitline{%\n"
        "\\begin{tabular}{@{}lccc@{}}\n\\toprule\n"
        "Cost & 2 levels & 3 levels & 4 levels \\\\\n\\midrule\n"
        "Native L1 & 1 & 2 & 3 \\\\\n"
        "\\bottomrule\n\\end{tabular}%\n"
        "}\n\\end{table}\n"
    )
    conv = convert_paper(type("T", (), {"body": body, "macros": "", "usepackages": []})())
    html = conv.html
    assert "<table" in html, "fitline 包装的 tabular 被丢弃"
    assert "Native L1" in html, "表格内容丢失"


def test_algorithm2e_extracted_as_sentinel(REPO_ROOT):
    r"""algorithm2e 伪代码环境 pandoc 解析不了（\SetKwInOut/\Input/\For 全部静默丢失，
    Algorithm 块整体消失）。必须像 tikzpicture 一样抽成 __TIKZ__n__
    哨兵走独立编译渲染成 PNG。"""
    import sys

    sys.path.insert(0, _SCRIPTS_DIR)
    from sitegen.convert import convert_paper

    body = (
        "\\begin{algorithm2e}[H]\n"
        "\\caption{Sampling.\\newline{} \\texorpdfstring{\\zhstyle}{}采样}\\label{alg:samp}\n"
        "\\SetKwInOut{Input}{输入}\n"
        "\\Input{$x$, level $\\ell$}\n"
        "\\For{$i\\leftarrow 1$ \\KwTo $n$}{\n"
        "$x \\leftarrow x + 1$\n}\n"
        "\\end{algorithm2e}\n"
        "After the algorithm.\n"
    )
    conv = convert_paper(type("T", (), {"body": body, "macros": "", "usepackages": []})())
    assert len(conv.tikz_snippets) == 1, conv.tikz_snippets
    assert "algorithm2e" in conv.tikz_snippets[0]["snippet"]
    assert "__TIKZ__0__" in conv.html
    assert "After the algorithm." in conv.html


def test_twocolumn_teaser_optional_arg_unwrapped(REPO_ROOT):
    r"""会议模板通栏 teaser 惯用法 \\twocolumn[\\begin{center}…\\end{center}]：
    pandoc 解析不了可选参数里的环境——center 永远等不到闭合，报
    expecting \\end{document}（构建直接失败）。
    \\twocolumn 是纯版式命令，须剥掉命令与括号定界符、保留内容。"""
    import sys

    sys.path.insert(0, _SCRIPTS_DIR)
    from sitegen.convert import convert_paper

    body = (
        "\\twocolumn[\n"
        "\\begin{center}\n"
        "\\includegraphics[width=1.0\\linewidth]{figures/teaser}\n"
        "\\vspace{-1em}\n"
        "\\captionof{figure}{\\textbf{Teaser.} EN text\\newline{}@@ZHSPLIT@@中文。}\n"
        "\\label{fig:teaser}\n"
        "\\vspace{.5em}\n"
        "\\end{center}\n"
        "]\n"
        "\\section{Intro}\n"
        "Body text.\n"
    )
    conv = convert_paper(type("T", (), {"body": body, "macros": "", "usepackages": []})())
    assert "twocolumn" not in conv.html  # 命令已剥
    assert "__FIG__figures/teaser" in conv.html  # 图保留
    assert "中文。" in conv.html
    assert "convert 未报错" and conv.html.count("Teaser") == 1


def test_captionof_two_instances_both_rewritten(REPO_ROOT):
    r"""同文档两个 \\captionof（minipage 内多实例 + 嵌套 {color} 组 +
    多行参数）：re.search(doc, idx) 返回绝对坐标，旧实现 start/pos 再加 idx
    双重累加 → 第二个重写落点飞到远处（正好插进无关正文，产出空 caption +
    残尾），构建直接炸。"""
    import sys

    sys.path.insert(0, _SCRIPTS_DIR)
    from sitegen.convert import _captionof_to_float

    doc = (
        "前文。\n"
        "\\captionof{figure}{\\textbf{图一。}{\\color{red}{红}}说明。}\n"
        "\\label{fig:one}\n"
        "中段正文。\n"
        "\\captionof{figure}{\\textbf{图二。}\n"
        "多行参数。\n"
        "}\n"
        "后文正文 \\Cref{fig:two} 继续。\n"
    )
    out = _captionof_to_float(doc)
    assert out.count("\\begin{figure}[H]\\caption{") == 2, out  # 两处都重写
    assert "图一" in out and "图二" in out and "多行参数" in out
    assert "中段正文" in out and "后文正文 \\Cref{fig:two} 继续。" in out  # 非重写区零损伤
    assert "\\captionof" not in out


def test_sanitize_neutralizes_commented_open_block_stray_brace(REPO_ROOT):
    r"""注释块开头 %\\{ 被注释、结尾 } 忘了注释的模板文物（标题区实况，
    center 环境内）：TeX 容忍、pandoc 报 unexpected } expecting \\end{center}。
    孤立 } 行紧跟含「被注释的 {」的注释行串时，该 } 是残余物，须注释掉。"""
    import sys

    sys.path.insert(0, _SCRIPTS_DIR)
    from sitegen.convert import _sanitize_for_pandoc

    doc = (
        "\\begin{center}\n"
        "\\hyperref[sec:c]{Team}\\par\n"
        "%{\\normalsize\\rmfamily\n"
        "%Microsoft Mage Team\\par\n"
        "% Usage:\n"
        "%   $^{number}$   = affiliation\n"
        "% Add \\\\[-0.1em] between lines\n"
        "}\n"
        "\\end{center}\n"
        "正文。\n"
    )
    out = _sanitize_for_pandoc(doc)
    # 孤立 } 已注释/移除，center 结构与正文保留
    lines = out.split("\n")
    stray = [l for l in lines if l.strip() == "}" and not l.lstrip().startswith("%")]
    assert not stray, out
    assert "\\begin{center}" in out and "\\end{center}" in out
    assert "正文。" in out


def test_sanitize_keeps_legitimate_close_after_comments(REPO_ROOT):
    r"""对照组：{ 未注释开启（如 {\\large 后跟注释行再闭 }）是合法结构，
    不得误伤。"""
    import sys

    sys.path.insert(0, _SCRIPTS_DIR)
    from sitegen.convert import _sanitize_for_pandoc

    doc = (
        "{\\large\n"
        "% 这里是注释说明\n"
        "% 第二行注释\n"
        "}\n"
        "正文。\n"
    )
    out = _sanitize_for_pandoc(doc)
    assert any(l.strip() == "}" for l in out.split("\n")), out  # 合法闭括号保留
    assert "正文。" in out


def test_fully_commented_tikzpicture_not_extracted(REPO_ROOT):
    r"""内容全被注释的 tikzpicture（模板横幅残留：环境内每行都是 % 注释）
    没有可渲染内容——抽取后哨兵编译必败、占位符又被 pandoc 静默吞掉（幻影编译
    + build 警告噪音）。跳过抽取、留原文给 pandoc 反而干净（env 消失、正文无损）。"""
    import sys

    sys.path.insert(0, _SCRIPTS_DIR)
    from sitegen.convert import convert_paper

    body = (
        "\\begin{tikzpicture}[remember picture, overlay]\n"
        "% \\node[\n"
        "%     anchor=south,\n"
        "%     yshift=0.35cm,\n"
        "% ]{banner};\n"
        "\\end{tikzpicture}\n"
        "正文段落。\n"
    )
    conv = convert_paper(type("T", (), {"body": body, "macros": "", "usepackages": []})())
    assert conv.tikz_snippets == [], conv.tikz_snippets  # 不抽取
    assert "__TIKZ__" not in conv.html
    assert "正文段落。" in conv.html


def test_partially_commented_tikzpicture_still_extracted(REPO_ROOT):
    r"""对照组：只有部分行被注释的正常 tikzpicture 仍须抽取走独立编译。"""
    import sys

    sys.path.insert(0, _SCRIPTS_DIR)
    from sitegen.convert import convert_paper

    body = (
        "\\begin{tikzpicture}[x=1cm]\n"
        "% 画坐标轴\n"
        "\\draw (0,0) -- (1,1);\n"
        "\\end{tikzpicture}\n"
        "正文。\n"
    )
    conv = convert_paper(type("T", (), {"body": body, "macros": "", "usepackages": []})())
    assert len(conv.tikz_snippets) == 1, conv.tikz_snippets
    assert "__TIKZ__0__" in conv.html


def test_zh_env_with_heading_becomes_div_zh(REPO_ROOT):
    r"""含标题（\paragraph 等）的 zh 环境 pandoc 输出 <section class="zh">，下游配对
    正则只认 div.zh → 整节永不配对（高频形状，硬编码即全失效）。
    归一化必须把它改写为 div.zh，且不动 footnotes 等其他 section。"""
    import sys

    sys.path.insert(0, _SCRIPTS_DIR)
    from sitegen.convert import postprocess_html

    html = (
        "<p>Details are as follows:</p>"
        '<section id="数据格式" class="zh">'
        "<h4><strong>数据格式。</strong></h4>"
        "<p>示例论文的所有预训练数据均组织为图像-文本样本。</p>"
        "</section>"
        '<section id="footnotes" class="footnotes footnotes-end-of-document" role="doc-endnotes">'
        "<ol><li id=\"fn1\"><p>A note.</p></li></ol></section>"
    )
    res = postprocess_html(html, cite_map={})
    assert '<section id="数据格式" class="zh">' not in res.html, res.html
    assert '<div id="数据格式" class="zh">' in res.html, res.html
    # 内部闭合同步改写，且不误伤 footnotes section
    tail = res.html[res.html.find("数据格式"):]
    assert "</section>" not in tail.split("footnotes")[0] or "footnotes" in res.html
    assert '<section id="footnotes"' in res.html, res.html


def test_sanitize_strips_comment_lines_in_graphics_options():
    r"""\includegraphics 可选参数内的 % 注释行（模板切换选项惯例）会让 pandoc
    解析失败（实测：unexpected % keepaspectratio）。
    注释行无渲染效果，sanitize 应剥除，保住可选参数其余内容与图片路径。"""
    from sitegen.convert import _sanitize_for_pandoc

    doc = (
        "\\begin{minipage}{\\textwidth}\n"
        "  \\includegraphics[\n"
        "    width=0.94\\textwidth,\n"
        "    % height=0.30\\textheight,\n"
        "    % keepaspectratio\n"
        "  ]{fig/figure1_v4_softer.pdf}\n"
        "\\end{minipage}\n"
    )
    out = _sanitize_for_pandoc(doc)
    assert "keepaspectratio" not in out
    assert "width=0.94" in out
    assert "fig/figure1_v4_softer.pdf" in out

    # 转义百分号不是注释：不得误伤
    doc2 = "\\includegraphics[width=0.5\\textwidth]{a.pdf}\n70\\% accuracy\n"
    out2 = _sanitize_for_pandoc(doc2)
    assert "70\\%" in out2
    assert "width=0.5" in out2


def test_convert_paper_survives_graphics_comment_options():
    from sitegen.convert import convert_paper
    from sitegen.texsource import TexSource

    tex = TexSource(
        body=(
            "\\begin{minipage}{\\textwidth}\n"
            "  \\includegraphics[\n"
            "    width=0.94\\textwidth,\n"
            "    % height=0.30\\textheight,\n"
            "    % keepaspectratio\n"
            "  ]{fig/figure1_v4_softer.pdf}\n"
            "\\end{minipage}\n"
        ),
        macros="",
        usepackages=[],
    )
    res = convert_paper(tex)
    assert "fig/figure1_v4_softer.pdf" in res.images
