from pathlib import Path

import pytest


def _make_paper(root: Path, files: dict[str, str]) -> Path:
    for name, content in files.items():
        p = root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
    return root / "main.tex"


def test_sections_layout(tmp_path):
    from sitegen.texsource import load_tex

    main = _make_paper(
        tmp_path / "p1",
        {
            "main.tex": "\\documentclass{article}\n\\input{preamble}\n\\title{T}\n\\begin{document}\n\\input{sections/a}\n\\end{document}\n",
            "preamble.tex": "\\usepackage{bm}\n\\newcommand{\\foo}{bar}\n",
            "sections/a.tex": "Hello \\textbf{world}.\n",
        },
    )
    tex = load_tex(main)
    assert "Hello \\textbf{world}." in tex.body
    assert "\\foo" in tex.macros
    assert tex.usepackages == ["bm"]


def test_single_file_layout(tmp_path):
    from sitegen.texsource import load_tex

    main = _make_paper(
        tmp_path / "p2",
        {
            "main.tex": "\\documentclass{article}\n\\def\\x{1}\n\\usepackage{amsmath}\n\\begin{document}\nBody here.\n\\end{document}\n",
        },
    )
    tex = load_tex(main)
    assert "Body here." in tex.body
    assert "\\x" in tex.macros
    assert tex.usepackages == ["amsmath"]


def test_nested_and_extensionless_inputs(tmp_path):
    from sitegen.texsource import load_tex

    main = _make_paper(
        tmp_path / "p3",
        {
            "main.tex": "\\begin{document}\n\\input{sections/a}\n\\end{document}\n",
            "sections/a.tex": "A\\input{sections/b}\n",
            "sections/b.tex": "B\n",
        },
    )
    tex = load_tex(main)
    assert "A" in tex.body and "B" in tex.body


def test_input_cycle_terminates(tmp_path):
    from sitegen.texsource import load_tex

    main = _make_paper(
        tmp_path / "p4",
        {
            "main.tex": "\\begin{document}\n\\input{a}\n\\end{document}\n",
            "a.tex": "A\\input{b}\n",
            "b.tex": "B\\input{a}\n",
        },
    )
    tex = load_tex(main)  # 不得死循环或无限增长
    assert len(tex.body) < 10000


def test_find_main_tex_non_main_name(REPO_ROOT):
    """真实语料中存在主文件不叫 main.tex 的工程（.bbl 同名跟随），必须能定位。"""
    from sitegen.discover import discover_papers
    from sitegen.texsource import find_main_tex

    hits = [d for d in (REPO_ROOT / "source" / "chinese").iterdir() if d.is_dir()]
    found = [find_main_tex(d) for d in hits if (d / "arxiv.tex").is_file()]
    assert found and all(f.name == "arxiv.tex" for f in found)


def test_find_main_tex_readme_toplevel(tmp_path):
    import json

    from sitegen.texsource import find_main_tex

    (tmp_path / "00README.json").write_text(
        json.dumps({"sources": [{"usage": "toplevel", "filename": "custom.tex"}]})
    )
    (tmp_path / "custom.tex").write_text("x", encoding="utf-8")
    (tmp_path / "big.tex").write_text("xx", encoding="utf-8")
    assert find_main_tex(tmp_path).name == "custom.tex"


def test_extract_macros_keeps_body_after_braced_name():
    from sitegen.texsource import extract_macros

    src = (
        "\\newcommand{\\ours}{\\textbf{\\textsc{DemoNet}}}\n"
        "\\definecolor{uclablue}{HTML}{2E5AAC}\n"
        "\\newcommand{\\iclr}[1]{\\textcolor{black}{#1}}\n"
        "% \\newcommand{\\instruct}{\\textit{DoInstruct}}\n"
        "\\begin{document}x\\end{document}\n"
    )
    out = extract_macros(src)
    assert "\\textbf{\\textsc{DemoNet}}" in out
    assert "{HTML}{2E5AAC}" in out
    assert "[1]{\\textcolor{black}{#1}}" in out
    # 注释掉的定义不提取
    assert out.count("\\instruct") == 0


def test_flatten_skips_commented_input(tmp_path):
    from sitegen.texsource import load_tex

    d = tmp_path / "p8"
    d.mkdir()
    (d / "main.tex").write_text(
        "\\begin{document}\nA\n% \\input{sub.tex}\n\\end{document}\n", encoding="utf-8"
    )
    (d / "sub.tex").write_text("\\begin{figure}[t]\nX\n\\end{figure}\n", encoding="utf-8")
    tex = load_tex(d / "main.tex")
    assert "\\begin{figure}" not in tex.body
    assert "A" in tex.body


def test_extract_macros_skips_nested_fragments():
    from sitegen.texsource import extract_macros

    src = (
        "\\AfterEndEnvironment{algorithm}{\\let\\@algcomment\\relax}\n"
        "\\AtEndEnvironment{algorithm}{\\kern2pt\\hrule\\relax\\vskip3pt\\@algcomment}\n"
        "\\let\\keepvar\\relax\n"
        "\\newcommand{\\keep}{yes}\n"
        "\\begin{document}x\\end{document}\n"
    )
    out = extract_macros(src)
    # 行内花括号组内的嵌套片段不提取（避免产生不平衡的 \let\@a\relax}）
    assert "\\relax}" not in out
    assert "\\let\\keepvar\\relax" in out  # 顶层 \let 正常提取
    # 含 @ 内部命令的语句（依赖 makeatletter 语境）整条跳过，即使位于顶层
    assert "@algcomment" not in out
    assert "\\newcommand{\\keep}{yes}" in out


def test_load_tex_ignores_commented_document_markers(tmp_path):
    from sitegen.texsource import load_tex

    d = tmp_path / "p9"
    d.mkdir()
    (d / "main.tex").write_text(
        "% 用法：在 \\begin{document} 处重置字体\n"
        "\\documentclass{article}\n"
        "\\begin{document}\n"
        "正文\n"
        "% \\end{document} 备用注释\n"
        "\\end{document}\n",
        encoding="utf-8",
    )
    tex = load_tex(d / "main.tex")
    assert "正文" in tex.body
    # 注释里的假 \begin{document} 不截断正文（原 bug：切片从注释处开始）
    assert "重置字体" not in tex.body
    assert "\\begin{document}" not in tex.body


def test_load_tex_keeps_graphicspath_in_macros(tmp_path):
    from sitegen.texsource import load_tex

    d = tmp_path / "p"
    d.mkdir()
    (d / "main.tex").write_text(
        "\\documentclass{article}\n"
        "\\graphicspath{{figures/}}\n"
        "\\newcommand{\\x}{y}\n"
        "\\begin{document}hi\\end{document}\n",
        encoding="utf-8",
    )
    tex = load_tex(d / "main.tex")
    assert "\\graphicspath{{figures/}}" in tex.macros


def test_extract_starred_newcommand_complete():
    r"""\newcommand* 星号形式必须完整提取：\b 在 * 与 { 之间不成立导致回溯，
    m.end() 落在 * 之前，语句被截成残缺定义（pandoc 解析崩溃、正文宏不展开）。"""
    from sitegen.texsource import extract_macros

    src = (
        "\\newcommand*{\\foo}[1]{\\textbf{#1}}\n"
        "\\newcommand{\\bar}{BAZ}\n"
        "\\begin{document}\n"
        "\\foo{x} and \\bar.\n"
        "\\end{document}\n"
    )
    m = extract_macros(src)
    foo_stmt = [s for s in m.split("\n") if s.startswith("\\newcommand*{\\foo}")]
    assert foo_stmt, m
    assert "textbf" in foo_stmt[0]  # 完整语句而非截断的 \\newcommand*{\foo}
    assert m.count("newcommand") == 2
