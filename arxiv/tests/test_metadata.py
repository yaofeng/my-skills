import re


def test_bilingual_meta(REPO_ROOT):
    """双语层论文的元数据：lang=bi、标题/摘要非空、编号取自目录前缀。
    样本取第一个能提取出中文标题的双语层论文（数据驱动，不锚定具体论文）。"""
    from sitegen.discover import discover_papers
    from sitegen.metadata import extract_meta

    m = None
    for x in sorted((x for x in discover_papers(REPO_ROOT) if x.bilingual),
                    key=lambda x: x.paper_id):
        m = extract_meta(x)
        if m.zh_title:
            break
    assert m is not None and m.zh_title, "应有可提取标题的双语层论文"
    assert m.lang == "bi"
    assert m.abstract_zh
    if m.arxiv_id is not None:
        assert m.arxiv_id == m.paper_id.split("-")[0]
    assert m.cover is None or isinstance(m.cover, str)


def test_no_arxiv_meta(REPO_ROOT):
    from sitegen.discover import discover_papers
    from sitegen.metadata import extract_meta

    no_id = [x for x in discover_papers(REPO_ROOT) if x.arxiv_id is None]
    assert no_id, "语料应含无编号论文"
    m = extract_meta(no_id[0])
    assert m.arxiv_id is None
    assert m.lang in ("bi", "zh")


def test_zh_only_paper(REPO_ROOT):
    from sitegen.discover import discover_papers
    from sitegen.metadata import extract_meta

    zh_only = [x for x in discover_papers(REPO_ROOT) if not x.bilingual]
    assert zh_only, "语料应含纯中文层论文"
    m = extract_meta(zh_only[0])
    assert m.lang == "zh"
    assert m.zh_title  # 有中文标题


def test_en_title_fallback_zhstyle(tmp_path):
    from sitegen.discover import PaperSrc
    from sitegen.metadata import extract_meta

    d = tmp_path / "2601.00001-Test"
    d.mkdir()
    (d / "main.tex").write_text(
        "\\title{LA \\zhstyle 标题}\n\\begin{document}\n\\begin{abstract}\nAn abstract.\n\\end{abstract}\n\\end{document}\n",
        encoding="utf-8",
    )
    m = extract_meta(
        PaperSrc(paper_id="2601.00001-Test", src_dir=d, bilingual=False, en_dir=None, arxiv_id="2601.00001")
    )
    assert m.lang == "zh"
    assert m.abstract_zh.startswith("An abstract")


def test_cover_priority(tmp_path):
    from sitegen.discover import PaperSrc
    from sitegen.metadata import extract_meta

    d = tmp_path / "2601.00002-Test"
    d.mkdir()
    (d / "main.tex").write_text(
        "\\title{标题}\n\\begin{document}\n\\begin{figure}\\includegraphics{static/other.pdf}\\end{figure}\n\\begin{figure}\\includegraphics{static/pipeline.pdf}\\end{figure}\n\\end{document}\n",
        encoding="utf-8",
    )
    (d / "static").mkdir()
    for f in ("other.pdf", "pipeline.pdf"):
        (d / "static" / f).write_bytes(b"%PDF-1.4\n")
    m = extract_meta(
        PaperSrc(paper_id="2601.00002-Test", src_dir=d, bilingual=False, en_dir=None, arxiv_id="2601.00002")
    )
    assert m.cover == "pipeline"  # pipeline 名字优先于排位靠前的 other


def test_title_from_input_file_and_commented_abstract_ignored(tmp_path):
    from sitegen.discover import PaperSrc
    from sitegen.metadata import extract_meta

    d = tmp_path / "p"
    d.mkdir()
    (d / "main.tex").write_text(
        "\\documentclass{article}\n"
        "% \\title{注释掉的旧标题}\n"
        "% \\begin{abstract}\n"
        "% We present a fake commented abstract blob.\n"
        "% \\end{abstract}\n"
        "\\input{front}\n"
        "\\begin{document}\n"
        "\\begin{abstract}\n"
        "真实摘要第一句。% 行内注释\n"
        "\\end{abstract}\n"
        "正文\n"
        "\\end{document}\n",
        encoding="utf-8",
    )
    (d / "front.tex").write_text("\\title{来自 input 文件的真实标题}\n", encoding="utf-8")
    paper = PaperSrc(paper_id="2601.00011-Meta", src_dir=d, bilingual=False, en_dir=None, arxiv_id="2601.00011")
    meta = extract_meta(paper)
    assert meta.zh_title == "来自 input 文件的真实标题"
    # 注释掉的 abstract 块不作为摘要来源
    assert "fake commented" not in (meta.abstract_zh or "")
    assert "真实摘要" in (meta.abstract_zh or "")


def test_clean_latex_text_shapes():
    from sitegen.metadata import _clean_latex_text

    # 未知宏带空组、可选参合并宏、包裹宏、版式命令、图形命令、logo 宏
    assert _clean_latex_text("\\modelname{}：统一感知框架") == "：统一感知框架"
    assert _clean_latex_text("\\boldtitle[D]emo\\boldtitle[T]itle 框架") == "DemoTitle 框架"
    assert _clean_latex_text("\\center{示例：世界在你心中}") == "示例：世界在你心中"
    assert _clean_latex_text("\\vspace{-0.5cm}\\Large 大规模视觉预训练研究") == "大规模视觉预训练研究"
    assert _clean_latex_text("\\raisebox{-0.1\\height}\\includegraphics[width=2cm]{logo}") == ""
    assert _clean_latex_text("演示模型：\\demologo 开放智能框架") == "演示模型：开放智能框架"


def test_resolve_title_macros_substitutes_known_text():
    from sitegen.metadata import _resolve_title_macros

    full = "\\newcommand{\\modelname}{DemoName}\n\\begin{document}x\\end{document}\n"
    out = _resolve_title_macros("\\modelname{}：统一视觉感知框架", full)
    assert out == "DemoName：统一视觉感知框架"


def test_empty_title_falls_back_to_abstract_head(tmp_path):
    from sitegen.discover import PaperSrc
    from sitegen.metadata import extract_meta

    d = tmp_path / "p"
    d.mkdir()
    (d / "main.tex").write_text(
        "\\title{\\raisebox{-0.1\\height}\\includegraphics[width=3cm]{logo}}\n"
        "\\begin{document}\n"
        "\\begin{abstract}面向基础模型的大规模视觉表征预训练方法研究。\\end{abstract}\n"
        "\\end{document}\n",
        encoding="utf-8",
    )
    paper = PaperSrc(paper_id="0000.00001-ImgTitle", src_dir=d, bilingual=False, en_dir=None, arxiv_id="0000.00001")
    meta = extract_meta(paper)
    assert meta.zh_title.startswith("面向基础模型")


def test_texorpdfstring_title_splits_cleanly(tmp_path):
    """\\title 里嵌 texorpdfstring + \\headingfont 的双语标题惯例：
    中英标题都不得残留 {}、命令或英文尾巴。"""
    from sitegen.discover import PaperSrc
    from sitegen.metadata import extract_meta

    d = tmp_path / "2601.00010-Thm"
    d.mkdir()
    (d / "main.tex").write_text(
        "\\title{\\texorpdfstring{\\headingfont Demo Model: End-to-End Learning of Hierarchical \\\\"
        "World Models for Visual Planning\\\\\\zhstyle 演示模型：面向视觉规划的层级世界模型端到端学习}"
        "{Demo Model: End-to-End Learning}}\n"
        "\\begin{document}\n"
        "\\begin{abstract}\nThis paper studies planning.\n\\end{abstract}\n\\end{document}\n",
        encoding="utf-8",
    )
    m = extract_meta(
        PaperSrc(paper_id="2601.00010-Thm", src_dir=d, bilingual=True, en_dir=None, arxiv_id="2601.00010")
    )
    assert m.zh_title == "演示模型：面向视觉规划的层级世界模型端到端学习"
    assert "World Models" not in m.zh_title
    assert "{" not in m.zh_title and "}" not in m.zh_title
    assert m.en_title.startswith("Demo Model: End-to-End Learning")


def test_resolve_title_macros_keeps_zhstyle_sentinel(tmp_path):
    """preamble 定义了 \\newcommand{\\zhstyle}{格式宏}，代入会把双语哨兵毁掉 →
    zhstyle 本身绝不允许被宏代入。"""
    from sitegen.metadata import _resolve_title_macros, _clean_latex_text
    from sitegen.preprocess import mark_zhstyle
    from sitegen.metadata import _split_zh_en

    full = (
        "\\newcommand{\\zhstyle}{\\zhgray@size pt*9/10}\n"
        "\\newcommand{\\modelname}{DemoName}\n"
        "\\begin{document}x\\end{document}\n"
    )
    title = "\\texorpdfstring{EN part\\\\\\zhstyle 中文标题}{EN only}"
    out = _resolve_title_macros(title, full)
    cleaned = _clean_latex_text(out)
    en, zh = _split_zh_en(mark_zhstyle(cleaned))
    assert "zhgray" not in cleaned and "zhgray" not in zh
    assert "中文标题" in zh and zh.strip() == "中文标题"
    assert "EN part" in en


def test_title_linebreak_with_optional_arg():
    """\\[2pt]（换行+间距参数）在标题中应整体消失；texorpdfstring{\\zhstyle}{} 紧贴中文要切分。"""
    from sitegen.metadata import _clean_latex_text
    from sitegen.preprocess import mark_zhstyle
    from sitegen.metadata import _split_zh_en

    raw = "\\headingfont An Empirical Study of Models\\\\[2pt] \\texorpdfstring{\\zhstyle}{}训练像素空间的实证研究"
    cleaned = _clean_latex_text(raw)
    assert "[2pt]" not in cleaned
    en, zh = _split_zh_en(mark_zhstyle(cleaned))
    assert zh == "训练像素空间的实证研究"
    assert "An Empirical Study" in en


def test_clean_latex_text_escape_advances():
    r"""\\&、\\ 等转义分支必须前进指针：漏 i+=2 时标题含转义符即死循环
    （曾让全量测试挂死 100+ 分钟）。"""
    import subprocess
    import sys
    from pathlib import Path

    repo = Path(__file__).resolve().parent.parent
    code = (
        "import sys; sys.path.insert(0, %r); "
        "from sitegen.metadata import _clean_latex_text; "
        "print(_clean_latex_text('\\\\& Stop')); "
        "print(_clean_latex_text('\\\\demologo \\\\ 演示模型：开放智能框架'))"
        % str(repo / "scripts")
    )
    p = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, timeout=15
    )
    assert p.returncode == 0, p.stderr[-300:]
    lines = p.stdout.strip().splitlines()
    assert lines[0] == "& Stop"
    # 孤立 \\demologo 删除；\\ （LaTeX 强制空格）转空格 — 与 extract_meta 实际产物一致
    assert lines[1] == "演示模型：开放智能框架"
