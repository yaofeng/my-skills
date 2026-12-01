import json
import re


def test_index_html(REPO_ROOT, tmp_path):
    from sitegen.discover import discover_papers
    from sitegen.metadata import extract_meta
    from sitegen.assemble import build_index_html

    metas = [extract_meta(p) for p in discover_papers(REPO_ROOT)]
    out = tmp_path / "index.html"
    build_index_html(metas, out)
    html = out.read_text(encoding="utf-8")
    assert html.count('class="book"') == 38
    m = re.search(
        r'<script id="paper-data" type="application/json">(.*?)</script>', html, re.S
    )
    assert m, "paper-data JSON 缺失"
    data = json.loads(m.group(1).replace("<\\/", "/"))
    arxivs = [p["arxiv"] for p in data["papers"]]
    assert arxivs[0] > arxivs[1]  # 倒序
    assert arxivs[-1] == ""  # 无编号论文空 arXiv 殿后
    assert 'src="/' not in html and 'href="/' not in html  # file:// 相对路径
    assert "</script>" not in json.dumps(data)  # 注入安全
    # 有编号论文的编号必须出现在页面上（取数据里任一编号，不锚定具体论文）
    first_id = next(a for a in arxivs if a)
    assert first_id in html


def test_no_arxiv_papers_use_neutral_badge(REPO_ROOT, tmp_path):
    """无 arXiv 编号论文的徽标占位必须中性：构建代码不得把具体会议名写死为
    占位符（占位符对所有无编号论文通用）。"""
    from sitegen.discover import discover_papers
    from sitegen.metadata import extract_meta
    from sitegen.assemble import build_index_html

    metas = [extract_meta(p) for p in discover_papers(REPO_ROOT)]
    assert any(m.arxiv_id is None for m in metas), "语料应含无编号论文"
    out = tmp_path / "index.html"
    build_index_html(metas, out)
    html = out.read_text(encoding="utf-8")
    assert '<span class="id">预印本</span>' in html, "无编号论文应显示中性占位徽标"
