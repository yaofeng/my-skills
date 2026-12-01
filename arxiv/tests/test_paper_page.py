import pathlib
import re

# 技能自带管线脚本目录（tests/ 与 scripts/ 同层）
_SCRIPTS_DIR = str(pathlib.Path(__file__).resolve().parents[1] / "scripts")


def test_paper_page_structure(REPO_ROOT, tmp_path):
    """端到端：小论文 fixture → build_paper_html 结构断言。"""
    import sys

    sys.path.insert(0, _SCRIPTS_DIR)
    from sitegen.assemble import build_paper_html, make_toc
    from sitegen.convert import convert_paper
    from sitegen.discover import PaperSrc
    from sitegen.metadata import PaperMeta
    from sitegen.preprocess import mark_cites, mark_zhstyle
    from sitegen.numbering import build_label_numbers, replace_refs
    from sitegen.references import BibEntry

    body = (
        "\\section{Intro\\texorpdfstring{\\zhstyle}{}引言}\n"
        "English paragraph one.\n"
        "\\begin{zh}中文段落一。\n\\end{zh}\n"
        "\\section{Method\\texorpdfstring{\\zhstyle}{}方法}\n"
        "See figure~\\ref{fig:a} and equation~\\eqref{eq:e}~\\cite{a2023}.\n"
        "\\begin{figure}\\includegraphics{static/pipeline.pdf}\\caption{Fig.@@ZHSPLIT@@图}\n"
        "\\label{fig:a}\\end{figure}\n"
        "\\begin{equation}E=mc^2\\label{eq:e}\\end{equation}\n"
        "$x^2$ inline math.\n"
    )
    body = mark_zhstyle(body)
    body = mark_cites(body)
    body, _ = replace_refs(body, build_label_numbers(body))
    conv = convert_paper(
        type("T", (), {"body": body, "macros": "", "usepackages": []})(),
        cite_map={"a2023": 1},
    )
    mathmap = {"m1": '<span class="katex">…</span>', "m2": '<span class="katex">…</span>'}
    figmap = {"static/pipeline.pdf": "static_pipeline.png"}
    entries = [BibEntry(key="a2023", html="<p>Author. 2023.</p>")]
    refs_html = '<ol class="refs"><li id="bib-a2023">Author. 2023.</li></ol>'
    meta = PaperMeta(
        paper_id="0000.00000-Test", zh_title="测试论文", en_title="Test",
        abstract_zh="摘要", abstract_en="Abs", arxiv_id="0000.00000", lang="bi", cover=None,
    )
    paper = PaperSrc(
        paper_id="0000.00000-Test", src_dir=tmp_path, bilingual=True, en_dir=None, arxiv_id="0000.00000"
    )
    out = tmp_path / "index.html"
    build_paper_html(paper, meta, conv, figmap, mathmap, refs_html, out)
    html = out.read_text(encoding="utf-8")

    assert '<body class="page-reader lang-zh"' in html  # 双语论文默认中文模式
    assert html.count('<div class="pair">') >= 1
    toc_ids = re.findall(r'<a href="#(sec-[^"]+)"', html)
    assert len(toc_ids) >= 2
    assert all(f'id="{i}"' in html for i in toc_ids)
    assert 'class="katex"' in html
    assert 'id="bib-' in html and 'class="cite"' in html
    assert "assets/site.css" in html and 'src="/' not in html and 'href="http' not in html
    assert "@@CITE" not in html and "__FIG__" not in html and "__TIKZ__" not in html
    assert "assets/static_pipeline.png" in html
    assert "如图" not in html  # 哨兵不应残留
    # 语言切换控件存在，顺序 = 中文、English、双语（默认中文）
    assert '<span class="on" data-m="zh">中文</span><span data-m="en">English</span><span data-m="bi">双语</span>' in html
    # Aa 字体面板
    assert "fontpanel" in html
    _ = make_toc  # 引用避免未用告警


def test_zh_only_disables_switch(REPO_ROOT, tmp_path):
    """zh-only 论文：lang-zh 且语言切换禁用。"""
    from sitegen.assemble import build_paper_html
    from sitegen.convert import convert_paper
    from sitegen.discover import PaperSrc
    from sitegen.metadata import PaperMeta

    conv = convert_paper(type("T", (), {"body": "纯中文正文。", "macros": "", "usepackages": []})())
    meta = PaperMeta(
        paper_id="0000.00000-Zh", zh_title="纯中文论文", en_title="",
        abstract_zh="摘要", abstract_en="", arxiv_id="0000.00000", lang="zh", cover=None,
    )
    paper = PaperSrc(
        paper_id="0000.00000-Zh", src_dir=tmp_path, bilingual=False, en_dir=None, arxiv_id="0000.00000"
    )
    out = tmp_path / "index.html"
    build_paper_html(paper, meta, conv, {}, {}, "", out)
    html = out.read_text(encoding="utf-8")
    assert '<body class="page-reader lang-zh"' in html
    assert 'class="seg disabled"' in html


def test_zen_wrap_bare_when_no_zh_span():
    from sitegen.assemble import make_toc

    # 纯中文标题（无 zh span）：不得整体包 .zen（lang-zh 下会被隐藏）
    html = '<h2 id="old">引言</h2><p>x</p><figcaption>流程图</figcaption>'
    toc, out = make_toc(html)
    assert '<span class="zen">引言</span>' not in out
    assert ">引言</h2>" in out


def test_tables_get_data_table_class():
    from sitegen.assemble import _postprocess_reader_html

    html = '<table><thead><tr><th>A</th></tr></thead></table>'
    out = _postprocess_reader_html(html, {}, {})
    assert '<table class="data-table">' in out
    # 表格自适应宽度：包一层 .tblwrap（超宽横向滚动），表格本体撑满列宽
    assert '<div class="tblwrap"><table class="data-table">' in out
    assert "</table></div>" in out


def test_pair_block_has_no_stray_close_tag():
    from sitegen.assemble import _postprocess_reader_html

    html = '<p>English text.</p><div class="zh"><p>中文段落。</p></div>'
    out = _postprocess_reader_html(html, {}, {})
    assert "</p></p>" not in out
    assert '<p class="zhblock">中文段落。</p>' in out
    assert '<p class="enp">English text.</p>' in out


def test_reader_page_links_katex_and_back(REPO_ROOT, tmp_path):
    import sys

    sys.path.insert(0, _SCRIPTS_DIR)
    from sitegen.assemble import build_paper_html
    from sitegen.convert import ConvertResult
    from sitegen.discover import PaperSrc
    from sitegen.metadata import PaperMeta

    paper = PaperSrc(paper_id="0000.00000-Test", src_dir=tmp_path, bilingual=True, en_dir=None, arxiv_id="0000.00000")
    meta = PaperMeta(
        paper_id="0000.00000-Test", zh_title="测 titles", en_title="T",
        abstract_zh="摘要", abstract_en="Abs", arxiv_id="0000.00000", lang="bi", cover=None,
    )
    conv = ConvertResult(html="<p>x</p>", math=[], images=[], warnings=[], tikz_snippets=[])
    out = tmp_path / "index.html"
    build_paper_html(paper, meta, conv, {}, {}, "", out)
    h = out.read_text(encoding="utf-8")
    # C1: KaTeX 样式必须被引用（否则公式无布局）
    assert "katex.min.css" in h
    # C5: 返回链接必须落在 site/index.html（papers/<id>/ → ../../）
    assert 'href="../../"' in h


def test_figure_images_get_imgzoom_class():
    from sitegen.assemble import _postprocess_reader_html

    html = '<figure><img src="__FIG__static/pipeline.pdf" alt=""></figure>'
    out = _postprocess_reader_html(html, {"static/pipeline.pdf": "static_pipeline.png"}, {})
    assert 'class="imgzoom"' in out


def test_inline_zh_becomes_pair():
    """行内双语（EN<br/><span.zh>ZH</span>）→ 标准 pair 结构，两种语言可独立切换。"""
    from sitegen.assemble import _postprocess_reader_html

    out = _postprocess_reader_html('<p>EN text<br />\n<span class="zh">中文文本</span></p>', {}, {})
    assert '<div class="pair"><p class="enp">EN text</p><p class="zhblock">中文文本</p></div>' in out


def test_li_inline_zh_becomes_pair():
    from sitegen.assemble import _postprocess_reader_html

    out = _postprocess_reader_html('<li>EN item<br />\n<span class="zh">中文项</span></li>', {}, {})
    assert '<li><div class="pair"><p class="enp">EN item</p><p class="zhblock">中文项</p></div></li>' in out


def test_figcaption_numbered():
    from sitegen.assemble import _postprocess_reader_html

    html = (
        '<figure><img src="assets/a.png">'
        '<figcaption><span class="zen">EN cap</span><span class="zh">中文图注</span></figcaption></figure>'
        '<figure><figcaption><span class="zen">EN two</span><span class="zh">中二</span></figcaption></figure>'
    )
    out = _postprocess_reader_html(html, {}, {})
    assert "Figure 1: EN cap" in out and "图 1：中文图注" in out
    assert "Figure 2: EN two" in out and "图 2：中二" in out


def test_table_caption_numbered():
    from sitegen.assemble import _postprocess_reader_html

    html = (
        '<table class="data-table"><caption>Tbl EN <span class="zh">表题</span></caption>'
        "<tbody><tr><td>a</td></tr></tbody></table>"
        '<table class="data-table"><caption>Two <span class="zh">表二</span></caption>'
        "<tbody><tr><td>b</td></tr></tbody></table>"
    )
    out = _postprocess_reader_html(html, {}, {})
    assert "Table 1: Tbl EN" in out and "表 1：表题" in out
    assert "Table 2: Two" in out


def test_heading_numbers_in_body_and_toc():
    from sitegen.assemble import make_toc

    html = "<h1>Intro</h1><h2>Sub A</h2><h3>Deep</h3><h2>Sub B</h2><h1>Next</h1>"
    toc, out = make_toc(html)
    assert '<span class="secnum">1 </span>Intro' in out
    assert '<span class="secnum">1.1 </span>Sub A' in out
    assert '<span class="secnum">1.1.1 </span>Deep' in out
    assert '<span class="secnum">1.2 </span>Sub B' in out
    assert '<span class="secnum">2 </span>Next' in out
    assert [t.get("num") for t in toc] == ["1", "1.1", "1.1.1", "1.2", "2"]


def test_abstract_heading_inserted(REPO_ROOT):
    """摘要标题：正文 absblock 前插入不编号的 摘要/Abstract 标题，并进目录首项。"""
    import tempfile
    from pathlib import Path

    from sitegen.assemble import build_paper_html
    from sitegen.convert import ConvertResult
    from types import SimpleNamespace

    conv = ConvertResult(html='<div class="absblock">\n<p>Abs EN</p>\n</div>\n<h1>Intro</h1>')
    meta = SimpleNamespace(paper_id="p", zh_title="T", en_title="E", lang="bi")
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / "x.html"
        build_paper_html(None, meta, conv, {}, {}, "", out)
        h = out.read_text(encoding="utf-8")
    assert '<h2 id="sec-abs"><span class="zen">Abstract</span><span class="zh">摘要</span></h2>' in h
    assert 'href="#sec-abs"' in h  # 目录里可跳转
    # 摘要标题不得占用章节编号：Intro 仍是 1
    assert '<span class="secnum">1 </span>Intro' in h


def test_block_level_bilingual_becomes_pair():
    """块级双语（英文 div 块 + div.zh 相邻，如 itemize/tcolorbox 列表）→ pair，中文模式可隐藏英文块。"""
    from sitegen.assemble import _postprocess_reader_html

    html = (
        '<div class="minipage">\n<div class="tcolorbox">\n<ul>\n<li><p>EN item one</p></li>\n</ul>\n</div>\n'
        '<div class="zh">\n<ul>\n<li><p>中文项一</p></li>\n</ul>\n</div>\n</div>'
    )
    out = _postprocess_reader_html(html, {}, {})
    assert '<div class="pair">' in out and 'class="enz"' in out
    assert "EN item one" in out and "中文项一" in out


def test_tikz_missing_placeholder_wrapped_in_figure():
    """tikz 失败占位也带 figure 壳：占住 LaTeX figure 编号，避免后续图编号错位。"""
    from sitegen.assemble import _postprocess_reader_html

    out = _postprocess_reader_html("__TIKZ__0__", {"__TIKZ__0__": None}, {})
    assert out.count("<figure") == 1
    assert "fig-missing" in out


def test_figcaption_number_counts_figures_not_captions():
    """编号按前置 figure 元素数（含无 caption 的 tikz figure），与正文 Figure N 引用一致。"""
    from sitegen.assemble import _postprocess_reader_html

    html = (
        '<figure class="paperfig"><img src="assets/t.png"></figure>'  # tikz 图：无 caption，占号
        '<figure id="fig:a"><figcaption><span class="zen">EN cap</span><span class="zh">中文</span></figcaption></figure>'
    )
    out = _postprocess_reader_html(html, {}, {})
    assert "Figure 2: EN cap" in out and "图 2：中文" in out


def test_pair_block_zh_uses_div_wrapper():
    """zh 侧为块级内容（tcolorbox/minipage）时 zhblock 必须用 div：
    p 内嵌块级元素会被浏览器拆散 DOM，中文内容逃出语言切换控制。
    输入取自真实 pandoc 输出形状（自定义盒子宏展开结果）。"""
    from sitegen.assemble import _postprocess_reader_html

    html = (
        '<div class="minipage">\n'
        '<div class="tcolorbox">\n'
        "<ul>\n<li><p><strong>Note 1.</strong> <em>EN item</em></p></li>\n</ul>\n"
        "</div>\n"
        '<div class="zh">\n'
        '<div class="tcolorbox">\n'
        "<ul>\n<li><p><strong>Note 1.</strong> <em>中文项</em></p></li>\n</ul>\n"
        "</div>\n</div>\n</div>"
    )
    out = _postprocess_reader_html(html, {}, {})
    assert '<div class="zhblock"><div class="tcolorbox">' in out
    assert '<p class="zhblock">' not in out
    assert out.count("<div") == out.count("</div>")  # 配对后 div 依然平衡
    assert "EN item" in out and "中文项" in out


def test_li_interleaved_bilingual_becomes_pair():
    """列表项双语（EN li + 相邻 div.zh li）→ 合并为单 li 内 pair。"""
    from sitegen.assemble import _postprocess_reader_html

    html = (
        "<ul>\n<li><p>EN item one</p></li>\n"
        '<li><div class="zh">\n<p>中文项一</p>\n</div></li>\n'
        "<li><p>EN item two</p></li>\n"
        '<li><div class="zh">\n<p>中文项二</p>\n</div></li>\n</ul>'
    )
    out = _postprocess_reader_html(html, {}, {})
    assert out.count('<div class="pair"><p class="enp">EN item') == 2
    assert '<li><p>EN item one</p></li>' not in out
    assert "中文项一" in out and "中文项二" in out


def test_refs_math_rendered_as_katex(REPO_ROOT):
    """参考文献里的 pandoc mathjax span（\(\alpha\)）→ KaTeX 渲染，不再裸露分隔符。"""
    import sys

    sys.path.insert(0, _SCRIPTS_DIR)
    from build_site import _render_refs_math

    refs = (
        '<ol class="refs"><li id="bib-x">Pixart-<span class="math inline">\\(\\alpha\\)</span>'
        ": Fast training.</li></ol>"
    )
    out = _render_refs_math(refs)
    assert "\\(" not in out and 'class="math inline">' not in out
    assert "katex" in out
    # 无数学时原样返回
    assert _render_refs_math("<p>plain</p>") == "<p>plain</p>"


def test_toc_number_inline_with_zh_en_on_second_line():
    """目录项：序号与中文同一行，英文在第二行（tnum 不得独占一行）。"""
    import tempfile
    from pathlib import Path
    from types import SimpleNamespace

    from sitegen.assemble import build_paper_html
    from sitegen.convert import ConvertResult

    conv = ConvertResult(html='<h1>Intro<span class="zh">引言</span></h1>')
    meta = SimpleNamespace(paper_id="p", zh_title="T", en_title="E", lang="bi")
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / "x.html"
        build_paper_html(None, meta, conv, {}, {}, "", out)
        h = out.read_text(encoding="utf-8")
    assert '<span class="tzrow"><span class="tnum">1</span><span class="tzh">引言</span></span>' in h
    # 英文行独立于序号行（ten 由标题内容提取）
    assert '<span class="ten">Intro</span>' in h


def test_pair_wrapper_nested_keeps_zhblock_direct_child():
    """外层 div（minipage）内嵌块级 EN + 相邻 div.zh（内嵌 tcolorbox）的包装形状：
    通用 _PAIR_RE 会把内层闭合标签当锚闭合，zhblock 被嵌进 enz 内部，
    语言模式选择器（.pair > .zhblock）失效 → 中英模式都隐藏不掉。
    包装形状预匹配必须产出 zhblock 为 pair 直接子级的平衡结构。"""
    from sitegen.assemble import _postprocess_reader_html

    html = (
        '<div class="minipage">\n'
        '<div class="tcolorbox">\n'
        "<ul>\n<li><p><strong>Note 1.</strong> <em>EN item</em></p></li>\n</ul>\n"
        "</div>\n"
        '<div class="zh">\n'
        '<div class="tcolorbox">\n'
        "<ul>\n<li><p><strong>Note 1.</strong> <em>中文项</em></p></li>\n</ul>\n"
        "</div>\n</div>\n</div>"
    )
    out = _postprocess_reader_html(html, {}, {})
    # DOM 级断言：zhblock 的父元素必须是 class 含 pair 的 div（而非嵌进 enz/minipage 内部）
    from html.parser import HTMLParser

    stack, parent_of = [], {}

    class TP(HTMLParser):
        def handle_starttag(self, t, a):
            if t not in ("img", "br", "hr", "embed"):
                stack.append((t, tuple(a)))

        def handle_endtag(self, t):
            if t in ("img", "br", "hr", "embed"):
                return
            el = stack.pop()
            if stack:
                parent_of[el] = stack[-1]

    TP(convert_charrefs=True).feed(out)
    zh = [el for el in parent_of if el[0] == "div" and ("class", "zhblock") in el[1]]
    assert zh, "no zhblock found"
    assert all(parent_of[el][0] == "div" and "pair" in dict(parent_of[el][1]).get("class", "") for el in zh), (
        "zhblock not a direct child of pair: " + str([parent_of[el] for el in zh])
    )
    assert out.count("<div") == out.count("</div>")
    assert "EN item" in out and "中文项" in out


def test_topbar_title_switches_with_language():
    """顶栏标题随语言切换：.bt 内 zen(英)/zh(中) 结构；<title> 保持纯中文。"""
    import tempfile
    from pathlib import Path
    from types import SimpleNamespace

    from sitegen.assemble import build_paper_html
    from sitegen.convert import ConvertResult

    conv = ConvertResult(html="<p>x</p>", math=[], images=[], warnings=[], tikz_snippets=[])
    meta = SimpleNamespace(paper_id="p", zh_title="中文标题", en_title="English Title", lang="bi")
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / "x.html"
        build_paper_html(None, meta, conv, {}, {}, "", out)
        h = out.read_text(encoding="utf-8")
    assert '<span class="bt"><span class="zen">English Title</span><span class="zh">中文标题</span></span>' in h
    assert "<title>中文标题</title>" in h  # 标签页标题保持纯文本


def test_pair_zh_nested_theorem_block_keeps_inner_p_close(REPO_ROOT):
    r"""zh 块内含定理环境（div.definition>p）时，_PAIR_RE 的惰性 zh 捕获止于内层
    </div>，zh 以内层 </p> 结尾；旧的尾部 </p> 粗暴剥除会吃掉它 → zhblock 内
    <p> 无闭合标签，浏览器隐式收口把后续内容拆出语言切换（定义块
    DOM 断裂）。裸 <p>…</p> 才许剥壳，嵌套块捕获必须原样保留。"""
    import sys

    sys.path.insert(0, _SCRIPTS_DIR)
    from sitegen.assemble import _postprocess_reader_html

    html = (
        '<p>Stated as follows.</p>'
        '<div class="zh"><div class="definition"><p><strong>Definition 2</strong>. '
        '<em>令 X 为 Y。</em></p></div></div>'
    )
    out = _postprocess_reader_html(html, {}, {}, "")
    assert "</em></p></div>" in out, out  # 内层 </p> 必须保留
    assert '<div class="zhblock">' in out, out  # 块级内容 → div 包裹（语言切换可控制）


def test_pair_theorem_with_display_math_placeholder_inside(REPO_ROOT):
    r"""定理陈述内嵌 display 公式时（占位符本身是 <div data-mid>），_PAIR_RE 的
    防回溯捕获 (?!</div>) 在占位符自闭合处硬停 → EN 锚点匹配失败，EN/ZH 副本
    双双落单、两种语言模式恒显（定理/命题体内含 display 公式时
    中英错乱事故）。捕获必须把 <div data-mid="mN"></div> 当原子 token 放行；
    ZH 侧捕获同理（否则占位符的 </div> 被误当 zh div 闭合，截断出未闭合 div）。"""
    import sys

    sys.path.insert(0, _SCRIPTS_DIR)
    from sitegen.assemble import _postprocess_reader_html

    html = (
        '<div class="proposition">\n'
        '<p><strong>Proposition 1</strong>.  <em>The distribution: '
        '<div data-mid="m5"></div> where <span data-mid="m6"></span> holds.</em></p>\n'
        '</div>\n'
        '<div class="zh">\n'
        '<div class="proposition">\n'
        '<p><strong>Proposition 2</strong>.  <em>唯一最小化：'
        '<div data-mid="m7"></div> 其中 <span data-mid="m8"></span> 成立。</em></p>\n'
        '</div>\n'
        '</div>'
    )
    out = _postprocess_reader_html(html, {}, {}, "")
    assert '<div class="pair">' in out, out[:400]  # 配对成功
    assert '<strong>Proposition 1</strong>' in out and "唯一最小化" in out  # 两侧内容都在
    assert '<div class="zhblock">' in out  # ZH 侧块级 → zhblock
    assert out.count('data-mid="m5"') == 1 and out.count('data-mid="m7"') == 1  # 占位符完整保留
    assert '<div class="zh">' not in out, "zh div 应被配对消费"
    # DOM 平衡：无未闭合 div/p
    from html.parser import HTMLParser

    stack, bad = [], [0]
    VOID = {"img", "br", "hr", "embed"}

    class TP(HTMLParser):
        def handle_starttag(self, t, a):
            if t in VOID:
                return
            stack.append(t)

        def handle_endtag(self, t):
            if t in VOID:
                return
            if not stack or stack.pop() != t:
                bad[0] += 1

    TP(convert_charrefs=True).feed(out)
    assert bad[0] == 0 and not stack, f"DOM 不平衡: bad={bad[0]} stack={stack}"


def test_pair_sibling_block_divs_with_nested_children(REPO_ROOT):
    r"""EN 块级 div（含嵌套子 div，如 pandoc 的 algorithm>algorithmic）+ 相邻**兄弟**
    div.zh（同样含嵌套 div）必须成对：_PAIR_RE 防回溯捕获止于内层 </div>、
    _WRAP_PAIR_RE 只认 div.zh 在外层 div **内部**的形状，兄弟形状无人认领 →
    ZH 副本恒显（中英错乱：双语源把整个 algorithm 环境复制进
    \begin{zh}）。"""
    import sys

    sys.path.insert(0, _SCRIPTS_DIR)
    from sitegen.assemble import _postprocess_reader_html

    html = (
        '<div class="algorithm"><div class="algorithmic">'
        "<p><strong>Inputs:</strong> source image</p>"
        "</div></div>"
        '<div class="zh"><div class="algorithm"><div class="algorithmic">'
        "<p><strong>Inputs:</strong> 源图像</p>"
        "</div></div></div>"
    )
    out = _postprocess_reader_html(html, {}, {}, "")
    assert '<div class="pair">' in out, out[:400]
    assert '<div class="zh">' not in out, "zh div 应被配对消费"
    assert "source image" in out and "源图像" in out
    assert '<div class="zhblock">' in out  # ZH 侧块级 → zhblock
    assert out.count("<div") == out.count("</div>")


def test_empty_zh_div_dropped(REPO_ROOT):
    r"""zh 环境只含 \footnotetext 时（脚注内容走脚注区）pandoc 产出空 div.zh——
    空配对噪声必须丢弃，不得留下恒显空盒或干扰相邻配对。"""
    import sys

    sys.path.insert(0, _SCRIPTS_DIR)
    from sitegen.assemble import _postprocess_reader_html

    # 实况形状：空 zh div 夹在已配对内容与下一对锚之间（无法向后配对故残留）
    html = (
        '<p>First EN.</p><div class="zh">中文一。</div>'
        '<div class="zh">\n\n</div>'
        '<p>Second EN text.</p><div class="zh">中文二。</div>'
    )
    out = _postprocess_reader_html(html, {}, {}, "")
    assert out.count('<div class="zh">') == 0, out
    assert "First EN." in out and "Second EN text." in out
    assert "中文一。" in out and "中文二。" in out  # 非空 zh 不受影响


def test_pair_parallel_tcolorbox_twins(REPO_ROOT):
    r"""附录示例盒惯用法：EN 盒（Question/Original/Boosted 整块）与 ZH 盒是两个
    相邻的平行 center>tcolorbox，中文盒**没有** \begin{zh} 标记（双语源
    复制形状）→ 配对管线无从下手，两盒在所有语言模式恒显即中英错乱。
    相邻双盒「前盒无 CJK + 后盒有 CJK」须自动配对。"""
    import sys

    sys.path.insert(0, _SCRIPTS_DIR)
    from sitegen.assemble import _postprocess_reader_html

    en_box = (
        '<div class="center"><div class="tcolorbox">'
        "<p><em>Question</em>: Given a chemical equation.</p>"
        '<p><div data-mid="m1"></div></p>'
        "<p><em>Original</em>: To balance it.</p>"
        "</div></div>"
    )
    zh_box = (
        '<div class="center"><div class="tcolorbox">'
        "<p><em>问题</em>：给定一个化学方程式。</p>"
        '<p><div data-mid="m2"></div></p>'
        "<p><em>原始</em>：配平它。</p>"
        "</div></div>"
    )
    out = _postprocess_reader_html(en_box + "\n" + zh_box, {}, {}, "")
    assert '<div class="pair">' in out, out[:400]
    assert "Given a chemical equation." in out and "给定一个化学方程式" in out
    assert '<div class="zhblock">' in out
    assert out.count('data-mid="m1"') == 1 and out.count('data-mid="m2"') == 1
    assert out.count("<div") == out.count("</div>")


def test_parallel_boxes_kept_when_not_twins(REPO_ROOT):
    r"""对照组：两盒都是英文（相邻示例盒）或前盒已含中文时不得误配。"""
    import sys

    sys.path.insert(0, _SCRIPTS_DIR)
    from sitegen.assemble import _postprocess_reader_html

    two_en = (
        '<div class="center"><div class="tcolorbox"><p>First example box.</p></div></div>'
        '<div class="center"><div class="tcolorbox"><p>Second example box.</p></div></div>'
    )
    out = _postprocess_reader_html(two_en, {}, {}, "")
    assert '<div class="pair">' not in out, out

    zh_first = (
        '<div class="center"><div class="tcolorbox"><p>中文盒在前。</p></div></div>'
        '<div class="center"><div class="tcolorbox"><p>Second box too.</p></div></div>'
    )
    out2 = _postprocess_reader_html(zh_first, {}, {}, "")
    assert '<div class="pair">' not in out2, out2


def _assert_no_nested_p(html: str) -> None:
    """p 内嵌 p 是非法 HTML：浏览器隐式闭合会把内层段落拆出语言容器（整节错乱）。"""
    assert re.search(r"<p class=\"zhblock\">\s*<p[ >]", html) is None, html
    assert re.search(r"<p class=\"enp\">\s*<p[ >]", html) is None, html


def test_pair_multi_paragraph_run_one_to_one():
    """多段 EN p 序列 + div.zh 内等量中文 p 序列 → 逐段 1:1 配对（Background/Summary 类多段小节实况）。"""
    from sitegen.assemble import _postprocess_reader_html

    html = (
        "<p>English one.</p><p>English two.</p><p>English three.</p>"
        '<div class="zh"><p>中文一。</p><p>中文二。</p><p>中文三。</p></div>'
    )
    out = _postprocess_reader_html(html, {}, {})
    _assert_no_nested_p(out)
    assert out.count('<div class="pair">') == 3, out
    for en, zh in (("English one.", "中文一。"), ("English two.", "中文二。"), ("English three.", "中文三。")):
        pair = re.search(r'<div class="pair"><p class="enp">' + re.escape(en) + r"</p><p class=\"zhblock\">" + re.escape(zh), out)
        assert pair is not None, out
    # 配对外不得残留裸段落
    assert "<p>English" not in out and "<p>中文" not in out, out


def test_pair_mismatched_paragraph_counts_bundled():
    """EN 与 ZH 段数不等 → 整体打包：div.enz + div.zhblock，p 不嵌套。"""
    from sitegen.assemble import _postprocess_reader_html

    html = (
        "<p>English one.</p><p>English two.</p><p>English three.</p>"
        '<div class="zh"><p>中文合段。</p></div>'
    )
    out = _postprocess_reader_html(html, {}, {})
    _assert_no_nested_p(out)
    assert out.count('<div class="pair">') == 1, out
    assert '<div class="pair"><div class="enz"><p>English one.</p><p>English two.</p><p>English three.</p></div>' in out, out
    assert '<div class="zhblock"><p>中文合段。</p></div></div>' in out, out


def test_pair_single_en_multi_zh_bundled():
    """单 EN 段 + div.zh 内多段中文（_PAIR_RE 老路径产出 p 嵌套的事故形状）→ zh 侧必须用 div.zhblock。"""
    from sitegen.assemble import _postprocess_reader_html

    html = (
        "<p>Considering the recognition habits.</p>"
        '<div class="zh"><p>中文一。</p><p>中文二。</p></div>'
    )
    out = _postprocess_reader_html(html, {}, {})
    _assert_no_nested_p(out)
    assert out.count('<div class="pair">') == 1, out
    # 1 段 EN vs 2 段 ZH：不等量 → 整体打包 div.enz + div.zhblock（不得走老路径产出 p 嵌套）
    assert '<div class="pair"><div class="enz"><p>Considering the recognition habits.</p></div>' in out, out
    assert '<div class="zhblock"><p>中文一。</p><p>中文二。</p></div></div>' in out, out


def test_pair_mixed_block_run_h4_and_p():
    """块序列泛化：p/h4 混合序列 + div.zh 内同型序列 → 逐段 1:1 配对（段落级标题节实况）。"""
    from sitegen.assemble import _postprocess_reader_html

    html = (
        "<h4><strong>Multi-Scale Tokens</strong></h4><p>English one.</p><p>English two.</p>"
        '<div class="zh"><h4><strong>多尺度 token。</strong></h4><p>中文一。</p><p>中文二。</p></div>'
    )
    out = _postprocess_reader_html(html, {}, {})
    _assert_no_nested_p(out)
    assert out.count('<div class="pair">') == 3, out
    # h4 对：EN 侧包 div.enz（pair 子级可被 lang-zh 隐藏），ZH 侧 div.zhblock
    assert '<div class="pair"><div class="enz"><h4><strong>Multi-Scale Tokens</strong></h4></div><div class="zhblock"><h4><strong>多尺度 token。</strong></h4></div></div>' in out, out
    assert '<p class="enp">English one.</p>' in out, out
    # 两个 h4 都必须在 pair 容器内（enz + zhblock），无裸 h4 残留
    assert out.count("<h4>") == 2, out
    assert out.count('class="pair">') == 3, out


def test_pair_pack_splits_leading_suspended_h4():
    """挂起式段落（\\paragraph{CN标题}正文，公式夹断 EN 侧序列）打包分支：
    zh 侧前导 h4-h6 标题须拆为独立 zhblock 兄弟（同 pair 内两个直接子级），
    产物区域与源侧（标题载体 + 正文载体）一一对应，审计门禁方可对齐；
    且保持 .pair > .zhblock 直接子级关系，语言模式 CSS 选择器不失效。"""
    from sitegen.assemble import _postprocess_reader_html

    html = (
        "<h4><strong>Why this rule?</strong></h4><p>English one.</p><p>English two.</p>"
        '<div class="zh"><h4><strong>该聚合规则为何成立？</strong></h4><p>中文正文。</p></div>'
    )
    out = _postprocess_reader_html(html, {}, {})
    _assert_no_nested_p(out)
    assert out.count('<div class="pair">') == 1, out
    assert '<div class="zhblock"><h4><strong>该聚合规则为何成立？</strong></h4></div>' in out, out
    assert '<div class="zhblock"><p>中文正文。</p></div>' in out, out


def test_inline_pair_em_interleaved_close_not_crossing():
    """行内配对正则不得跨 span 边界回溯：zh span 内含公式占位符（span 原子）
    且 zh span 与容器闭合之间夹其他闭合标签（</em> 等，proposition 斜体实况）
    时，惰性 (.*?)</span> 会回溯吞掉后续所有段落直到下一个「</span></p>」，
    把中间证明段整段吞进一个 pair 并留下未闭合 span.zh（命题类内容错乱）。
    契约：zh 捕获组把 <span data-mid> 占位符当原子、除此之外不跨 </span>；
    尾部容忍任意个夹层闭合标签；逐段各自成对。"""
    from sitegen.assemble import _postprocess_reader_html

    html = (
        '<p><strong>Proposition 1.</strong> <em>Statement <span data-mid="m1"></span> more.</em>'
        "<br />\n"
        '<em><span class="zh">中文陈述 <span data-mid="m2"></span> 后续。</span></em></p>'
        "<p>Proof EN text.<br />\n"
        '<span class="zh">证明中文。</span></p>'
    )
    out = _postprocess_reader_html(html, {}, {})
    assert out.count('<div class="pair">') == 2, out
    assert '<p class="zhblock">中文陈述 <span data-mid="m2"></span> 后续。</p>' in out, out
    assert '<p class="zhblock">证明中文。</p>' in out, out
    assert '<span class="zh">' not in out, out  # 不得残留未配对/未闭合 zh span


def test_inline_pair_placeholder_at_zh_end_kept_whole():
    """zh span 以公式占位符收尾（占位符闭合紧邻 zh 闭合）时不得提前截断：
    配对前占位符改写为无尖括号哨兵，首个 </span> 必是 zh span 自身闭合。"""
    from sitegen.assemble import _postprocess_reader_html

    html = (
        "<p>EN.<br />\n"
        '<em><span class="zh">其值为 <span data-mid="m9"></span></span></em></p>'
    )
    out = _postprocess_reader_html(html, {}, {})
    assert '<p class="zhblock">其值为 <span data-mid="m9"></span></p>' in out, out
    assert "\x00M" not in out, out  # 哨兵必须全部还原


def test_pair_mixed_block_kind_mismatch_bundled():
    """EN 侧 h4+p、ZH 侧仅 p（型别序列不同）→ 整体打包 enz + zhblock。"""
    from sitegen.assemble import _postprocess_reader_html

    html = (
        "<h4><strong>Overview.</strong></h4><p>English one.</p>"
        '<div class="zh"><p>中文合段。</p></div>'
    )
    out = _postprocess_reader_html(html, {}, {})
    _assert_no_nested_p(out)
    assert out.count('<div class="pair">') == 1, out
    assert '<div class="pair"><div class="enz"><h4><strong>Overview.</strong></h4><p>English one.</p></div><div class="zhblock"><p>中文合段。</p></div></div>' in out, out


def test_h4_heading_gets_zen_wrap():
    r"""h4-h6 段落级标题（\paragraph 惯用法）也须 zen 包裹：zh 模式藏 EN 半截。
    不进目录、不编号（h4 恒显实况）。"""
    from sitegen.assemble import make_toc

    html = '<h4 id="x">Dataset and evaluation metrics.<br />\n<span class="zh">数据集和评估指标.</span></h4>'
    toc, out = make_toc(html)
    assert '<span class="zen">Dataset and evaluation metrics.<br />' in out, out
    assert toc == [], toc  # h4-h6 不进目录


def test_footnote_li_language_classing():
    """脚注 li 按语言分类（fzh/fzen）：锚点 id 保留，语言模式由 CSS 隐藏
    （混语言脚注区）。非脚注 li 不动。"""
    from sitegen.assemble import _postprocess_reader_html

    html = (
        '<section class="footnotes"><ol>'
        '<li id="fn1"><p>In earlier versions of this paper the results were wrongly reported due to an error in the conditional log-likelihood computation.<a href="#fnref1" class="footnote-back">↩︎</a></p></li>'
        '<li id="fn2"><p>在论文的早期版本中，带星号标记的结果因计算错误而被错误报告，该错误已在当前版本中更正。<a href="#fnref2" class="footnote-back">↩︎</a></p></li>'
        "</ol></section>"
    )
    out = _postprocess_reader_html(html, {}, {})
    assert '<li id="fn1" class="fzen">' in out, out
    assert '<li id="fn2" class="fzh">' in out, out
    # 普通列表 li 不受影响
    plain = _postprocess_reader_html("<ul><li>Just an item with words.</li></ul>", {}, {})
    assert '<li class=' not in plain, plain


def test_site_css_language_rules_contract(REPO_ROOT):
    """site.css 语言模式契约：通用 span.zh/span.zen 隐藏 + 脚注 li 隐藏。
    没有通用规则时，正文/标题/脚注内未配对的行内 zh/zen span 全模式可见。"""
    css = pathlib.Path(_SCRIPTS_DIR, "sitegen", "templates", "assets", "site.css").read_text(encoding="utf-8")
    assert "body.lang-en span.zh" in css, css
    assert "body.lang-zh span.zen" in css, css
    assert "li.fzh" in css and "li.fzen" in css, css


def test_pair_div_zh_with_extra_attrs():
    """pandoc section 归一化产物 <div id="…" class="zh"> 带额外属性：
    配对正则不得硬编码字面 <div class="zh">（该形状高频出现，硬编码即配对全失效）。"""
    from sitegen.assemble import _postprocess_reader_html

    out = _postprocess_reader_html(
        '<p>English.</p><div id="s-1" class="zh"><p>中文。</p></div>', {}, {}
    )
    assert '<div class="pair"><p class="enp">English.</p><p class="zhblock">中文。</p></div>' in out, out

    out2 = _postprocess_reader_html(
        "<p>English one.</p>"
        '<div id="s-2" class="zh"><h4><strong>标题。</strong></h4><p>中文一。</p></div>',
        {}, {},
    )
    _assert_no_nested_p(out2)
    assert out2.count('<div class="pair">') == 1, out2
    # h4 领头的打包段：标题拆为独立 zhblock（挂起式段落契约）
    assert '<div class="zhblock"><h4><strong>标题。</strong></h4></div>' in out2, out2
    assert '<div class="zhblock"><p>中文一。</p></div>' in out2, out2

    # 空 zh div 带属性同样被丢弃
    out3 = _postprocess_reader_html(
        '<p>English.</p><div id="s-3" class="zh"> </div><p>Rest.</p>', {}, {}
    )
    assert 'id="s-3"' not in out3, out3


def test_pair_bulk_with_pandoc_newlines():
    """pandoc 输出元素间带换行：<div class="zh"> 开标签后的换行不得阻断
    块序列配对（多段正文实况：紧凑串能配、真实换行串配不上）。"""
    from sitegen.assemble import _postprocess_reader_html

    html = (
        '<h1 class="unnumbered" id="sec-1"><span class="secnum">1 </span>'
        '<span class="zen">Background<br />\n</span><span class="zh">背景</span></h1>\n'
        "<p>English one.</p>\n"
        "<p>English two.</p>\n"
        "<p>English three.</p>\n"
        "<p>English four.</p>\n"
        '<div class="zh">\n'
        "<p>中文一。</p>\n"
        "<p>中文二。</p>\n"
        "<p>中文三。</p>\n"
        "<p>中文四。</p>\n"
        "</div>\n"
    )
    out = _postprocess_reader_html(html, {}, {})
    _assert_no_nested_p(out)
    assert out.count('<div class="pair">') == 4, out
    assert '<p class="enp">English one.</p><p class="zhblock">中文一。</p>' in out, out
    assert "<p>English" not in out, out  # 无裸 EN 残留


def test_bulk_regex_no_catastrophic_backtracking():
    """多 math 占位符段落（TOKEN 与通配点重叠的懒惰捕获）+ 无 zh div 的失败扫描
    曾指数回溯挂死整页构建（单页构建挂数十分钟）。必须在秒级完成。"""
    import time

    from sitegen.assemble import _postprocess_reader_html

    def para(i):
        return (
            '<p>分块变体用块表示替代各个独立输出，并定义 <span data-mid="m{}"></span>，'
            "使词元嵌入始终包含在信息源中。对于第 <span data-mid=\"m{}\"></span> 个块中的"
            '第 <span data-mid="m{}"></span> 层，其值矩阵为：<div data-mid="m{}"></div>'
            "键与注意力权重分别遵循式 3 和式 2。网络第一层的输入就是词元嵌入，即 "
            '<span data-mid="m{}"></span>。</p>\n'
        ).format(i * 5, i * 5 + 1, i * 5 + 2, i * 5 + 3, i * 5 + 4)

    html = "".join(para(i) for i in range(20))
    t0 = time.time()
    _postprocess_reader_html(html, {}, {})
    elapsed = time.time() - t0
    assert elapsed < 10, f"postprocess 耗时 {elapsed:.1f}s（灾难性回溯）"


def test_bulk_no_backtracking_on_mixed_h4_blocks():
    """p+h4 交替 + math 占位符的失败扫描（整体失配输入）曾让正则指数回溯。
    批量配对必须线性复杂度，秒级完成。"""
    import time

    from sitegen.assemble import _postprocess_reader_html

    def block(i):
        return (
            f'<p>数据集 <span data-mid="m{i}"></span> 中的动作维度 <span data-mid="m{i+1}"></span>，'
            f"我们在全部轨迹上计算分位数 <span data-mid=\"m{i+2}\"></span>，映射： <div data-mid=\"m{i+3}\"></div> "
            f'并将结果裁剪到 <span data-mid="m{i+4}"></span>。这种归一化可以消除差异。</p>\n'
            f'<h4 id="语言指令{i}">语言指令。</h4>\n'
            "<p>语言指令来源于原始数据集标注和随数据提供的模型生成描述的组合。所有指令都会经过质量过滤与一致性检查流程。</p>\n"
        )

    html = "".join(block(i) for i in range(16))
    t0 = time.time()
    _postprocess_reader_html(html, {}, {})
    elapsed = time.time() - t0
    assert elapsed < 10, f"postprocess 耗时 {elapsed:.1f}s（回溯未消除）"
