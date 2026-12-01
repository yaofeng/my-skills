def test_discover_real_repo(REPO_ROOT):
    from sitegen.discover import discover_papers

    papers = discover_papers(REPO_ROOT)
    assert len(papers) == 38
    bi = [p for p in papers if p.bilingual]
    assert bi, "语料应含双语层论文"
    # 双语层论文：src_dir 指向 bilingual 层、en_dir 存在、arXiv 编号取自目录前缀
    first_bi = sorted(bi, key=lambda p: p.paper_id)[0]
    assert first_bi.en_dir is not None
    assert first_bi.src_dir == REPO_ROOT / "source" / "bilingual" / first_bi.paper_id
    assert first_bi.arxiv_id == first_bi.paper_id.split("-")[0]
    # 孤儿双语（chinese 层无基目录）同样可发现；bilingual 层目录名无 -bilingual 后缀
    orphan = [p for p in bi if not (REPO_ROOT / "source" / "chinese" / p.paper_id).is_dir()]
    assert orphan, "语料应含孤儿双语样本"
    for p in orphan:
        assert "-bilingual" not in p.paper_id
    # 无编号论文存在且殿后，其余按编号倒序
    no_id = [p for p in papers if p.arxiv_id is None]
    assert no_id, "语料应含无 arXiv 编号论文"
    assert papers[-1].arxiv_id is None  # 无 arXiv 号殿后
    ids = [p.arxiv_id for p in papers[:-1]]
    assert ids == sorted(ids, reverse=True)  # 其余倒序
    assert sum(1 for p in papers if p.bilingual) == 24
    assert sum(1 for p in papers if not p.bilingual) == 14


def test_paired_bilingual_dir_is_source_of_truth(REPO_ROOT):
    from sitegen.discover import discover_papers

    papers = discover_papers(REPO_ROOT)
    p = next(p for p in papers if p.bilingual)
    # bilingual 层目录（含 \begin{zh} 双语正文）必须是构建源
    assert p.bilingual is True
    assert p.src_dir == REPO_ROOT / "source" / "bilingual" / p.paper_id
    body = (p.src_dir / "main.tex").read_text(encoding="utf-8", errors="ignore")
    assert "begin{zh}" in body


def test_chinese_only_paper_uses_chinese_tier(REPO_ROOT):
    from sitegen.discover import discover_papers

    papers = {p.paper_id: p for p in discover_papers(REPO_ROOT)}
    zh_only = [p for p in papers.values() if not p.bilingual]
    assert zh_only, "应有纯中文层论文"
    for p in zh_only:
        assert p.src_dir == REPO_ROOT / "source" / "chinese" / p.paper_id
        assert not (REPO_ROOT / "source" / "bilingual" / p.paper_id).is_dir()
