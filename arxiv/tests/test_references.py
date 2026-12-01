import textwrap


BBL = textwrap.dedent(
    """\
    \\begin{thebibliography}{99}
    \\providecommand{\\natexlab}[1]{#1}

    \\bibitem[{Author(2023)}]{a2023}
    A.~Author. A great paper. \\emph{Journal of Tests}, 2023.

    \\bibitem{b2024}
    B.~Baker and C.~Chef. Another paper. 2024.

    \\bibitem{c2025}
    D.~Dev. Third. 2025.

    \\end{thebibliography}
    """
)


def test_parse_bbl(tmp_path):
    from sitegen.references import cite_numbers, parse_bbl

    p = tmp_path / "main.bbl"
    p.write_text(BBL, encoding="utf-8")
    entries = parse_bbl(p)
    assert [e.key for e in entries] == ["a2023", "b2024", "c2025"]
    assert "Author" in entries[0].html
    assert cite_numbers(entries) == {"a2023": 1, "b2024": 2, "c2025": 3}


def test_embedded_thebibliography():
    from sitegen.references import parse_embedded_thebibliography

    body = "Text before.\n" + BBL + "\nText after."
    entries = parse_embedded_thebibliography(body)
    assert entries is not None
    assert [e.key for e in entries] == ["a2023", "b2024", "c2025"]


def test_ensure_bbl_none_for_missing(tmp_path):
    from sitegen.discover import PaperSrc
    from sitegen.references import ensure_bbl

    paper = PaperSrc(
        paper_id="0000.00000-NOPE",
        src_dir=tmp_path,
        bilingual=False,
        en_dir=None,
        arxiv_id="0000.00000",
    )
    assert ensure_bbl(paper, "no bibliography here", tmp_path) is None


def test_ensure_bbl_bibtex_fallback(REPO_ROOT, tmp_path):
    from sitegen.discover import discover_papers
    from sitegen.references import ensure_bbl, parse_bbl

    # 任选一个带 .bib 的纯中文层论文验证 bibtex 兜底（数据驱动，不锚定具体论文）
    cand = sorted(
        (p for p in discover_papers(REPO_ROOT) if not p.bilingual and any(p.src_dir.glob("*.bib"))),
        key=lambda p: p.paper_id,
    )
    assert cand, "语料应含带 .bib 的纯中文层论文"
    bbl = ensure_bbl(cand[0], "", tmp_path)
    assert bbl is not None and bbl.is_file()
    entries = parse_bbl(bbl)
    assert len(entries) > 10


def test_ensure_bbl_probes_jobname_bbl(tmp_path):
    from sitegen.discover import PaperSrc
    from sitegen.references import ensure_bbl

    # 主 tex 是 arxiv.tex：.bbl 叫 arxiv.bbl 而非 main.bbl（jobname 探测）
    (tmp_path / "arxiv.tex").write_text("\\begin{document}x\\end{document}\n", encoding="utf-8")
    (tmp_path / "arxiv.bbl").write_text("\\begin{thebibliography}{1}\n\\bibitem{k}Ref\n\\end{thebibliography}\n", encoding="utf-8")
    paper = PaperSrc(paper_id="1705.07057-Demo", src_dir=tmp_path, bilingual=False, en_dir=None, arxiv_id="1705.07057")
    got = ensure_bbl(paper, "body", tmp_path / "work")
    assert got is not None and got.name == "arxiv.bbl"


def test_parse_bbl_handles_split_bibitem(tmp_path):
    from sitegen.references import parse_bbl

    # 可选参数后 % 换行续行的 bibitem 布局
    p = tmp_path / "main.bbl"
    p.write_text(
        "\\begin{thebibliography}{9}\n"
        "\\bibitem[Alawode et~al\\mbox{.}(2025)]%\n"
        "{demokey25}\nSome reference text.\n"
        "\\bibitem{plainkey}\nAnother text.\n"
        "\\end{thebibliography}\n",
        encoding="utf-8",
    )
    entries = parse_bbl(p)
    assert [e.key for e in entries] == ["demokey25", "plainkey"]


def test_parse_bbl_handles_biblatex(tmp_path):
    from sitegen.references import parse_bbl

    p = tmp_path / "main.bbl"
    p.write_text(
        "\\begin{filecontents*}\n"
        "\\entry{tau3banking}{online}{}{}\n"
        "  \\author{{A. Author}}\n"
        "  \\title{{A Banking Benchmark}}\n"
        "  \\journaltitle{{Journal of Tests}}\n"
        "  \\date{2024}\n"
        "  \\endentry\n"
        "\\end{filecontents*}\n",
        encoding="utf-8",
    )
    entries = parse_bbl(p)
    assert len(entries) == 1 and entries[0].key == "tau3banking"
    assert "Banking Benchmark" in entries[0].html and "Author" in entries[0].html
