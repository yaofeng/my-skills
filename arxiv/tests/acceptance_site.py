#!/usr/bin/env python3
"""自动验收断言（对 site/ 产物）。语料数据驱动，不锚定具体论文。
在论文工程根目录运行（site/ 与语料按 CWD 解析）。"""
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
from sitegen.discover import discover_papers  # noqa: E402

root = pathlib.Path("site")
idx = (root / "index.html").read_text(encoding="utf-8")
expected = len(discover_papers(pathlib.Path(".").resolve()))
n_books = idx.count('class="book"')
assert n_books == expected, f"book count = {n_books} (语料 {expected})"
# 单页自包含 HTML 每篇一份；站内阅读页目录按需生成，逐个校验含入口页
singles = sorted((root / "papers").glob("*.html"))
assert len(singles) == expected, f"single pages = {len(singles)} (语料 {expected})"
papers = sorted(p.name for p in (root / "papers").iterdir() if p.is_dir())
for pid in papers:
    d = root / "papers" / pid
    ok = (d / "index.html").is_file() or (d / "assets").is_dir()
    assert ok, f"阅读页目录既无入口页也无 assets: {pid}"

# 任选一篇已构建的双语页做页面契约抽查（取排序最前者）
sample = None
for pid in papers:
    f = root / "papers" / pid / "index.html"
    if f.is_file():
        h = f.read_text(encoding="utf-8")
        if 'class="zhblock"' in h:
            sample = h
            break
assert sample is not None, "无含双语配对的已构建页"

assert 'class="katex"' in sample, "公式未渲染"
assert 'id="bib-' in sample, "缺参考文献锚点"
# 接线类断言：katex 样式被引用、返回链接可达、双语段落配对真实存在
assert "katex.min.css" in sample, "KaTeX 样式表未链接（公式将无布局）"
assert 'href="../../"' in sample, "返回书架链接断裂"
assert 'class="enp"' in sample and 'class="zhblock"' in sample, "双语页无段落配对"
assert 'class="imgzoom"' in sample, "正文插图未挂悬浮图窗点击类"

for p in (root / "papers").glob("*/index.html"):
    h = p.read_text(encoding="utf-8")
    assert 'src="/' not in h, f"绝对路径: {p}"
    # 离线硬约束=打开页面零网络请求：禁止外域资源加载；
    # 参考文献里的 <a href="https://..."> 是导航链接，点击才联网，属正常内容
    assert 'src="http' not in h, f"外域脚本/图: {p}"
    for tag in re.findall(r"<[^>]+>", h):
        if tag.startswith("<a") and "href=" in tag:
            continue
        assert 'href="http' not in tag, f"非 <a> 的外链: {p} {tag[:60]}"
        assert "http" not in tag or "src=" not in tag, f"外域资源: {p} {tag[:60]}"
    assert "url(http" not in h, f"CSS url(): {p}"
    assert "@@ABS:" not in h and "__FIG__" not in h and "@@CITE:" not in h, f"哨兵残留: {p}"

# 至少一篇页面带 tikz 兜底图（assets 内含图片），一篇带 bibtex 兜底参考文献
any_assets = any(
    (root / "papers" / pid / "assets").is_dir()
    and any((root / "papers" / pid / "assets").iterdir())
    for pid in papers
)
assert any_assets, "无任何论文带 assets 兜底图"
any_bib = any('id="bib-' in (root / "papers" / pid / "index.html").read_text(encoding="utf-8")
              for pid in papers if (root / "papers" / pid / "index.html").is_file())
assert any_bib, "无任何论文带参考文献锚点"

# 抽查 katex 资源在本地
assert (root / "assets/katex/katex.min.css").is_file(), "katex.min.css 缺失"
print("ACCEPTANCE-OK")
