"""单页双语 HTML（输出双语 HTML 流程验证）：自包含、样式面板+布局切换、固定目录、引用悬浮提示。"""
import re
from pathlib import Path


def _sample_pid(REPO_ROOT):
    """从现有 site/ 产物选一篇带引用与双语配对的双语页作样本
    （数据驱动，不锚定具体论文）。"""
    from sitegen.discover import discover_papers

    bi = {p.paper_id for p in discover_papers(REPO_ROOT) if p.bilingual}
    for f in sorted((REPO_ROOT / "site" / "papers").glob("*.html")):
        if f.stem not in bi:
            continue
        h = f.read_text(encoding="utf-8", errors="ignore")
        if 'id="bib-' in h and 'class="cite"' in h and 'class="zhblock"' in h:
            return f.stem
    raise AssertionError("site/ 无满足契约样本的双语页，请先构建站点")


def test_single_page_generated(REPO_ROOT, tmp_path):
    from build_single_page import build_single_page

    pid = _sample_pid(REPO_ROOT)
    out = build_single_page(REPO_ROOT, pid, out_dir=tmp_path)
    p = Path(out)
    assert p.is_file() and p.name == f"{pid}.html"
    h = p.read_text(encoding="utf-8")

    # 1) 样式面板：按钮改名"样式"，含字体配置 + 布局配置（标准/宽屏）
    assert "Aa 样式" in h and "布局" in h and "宽屏" in h and ">标准<" in h
    assert "layout-wide" in h  # 宽屏切换类存在（CSS+JS）

    # 2) 目录固定：不随正文滚动（sticky + 独立滚动）
    assert re.search(r"position:\s*sticky", h) and 'id="toc"' in h
    assert re.search(r"\.toc\s*\{[^}]*overflow-y:\s*auto", h)

    # 3) 引用悬浮：正文 cite 链接 hover 显示条目（JS tooltip 逻辑 + bib 条目）
    assert 'class="cite"' in h and 'id="bib-' in h
    assert "citetip" in h

    # 3b) 段落原文/译：段尾内联 peek 标签，点击复用图片悬浮窗（floatwin）显示另一语言
    assert "peekbtn" in h and "fw-text" in h and "openTextWin" in h
    assert 'class="pin"' not in h and "📌" not in h  # 悬浮窗「驻留」徽标已移除

    # 3c) 图注/表题双语换行：zen 与 zh 各占一行（block），不挤在同一行流
    assert re.search(r"figcaption \.zen[^}]*display:\s*block", h)
    assert re.search(r"figcaption \.zh[^}]*display:\s*block", h)

    # 3e) 英文模式目录：序号与英文标题同一行（tzrow/ten 转内联，<a> 承接省略号）
    assert re.search(r"body\.lang-en \.toc a \.tzrow[^}]*display:\s*inline", h)
    assert re.search(r"body\.lang-en \.toc a \.ten[^}]*display:\s*inline", h)
    assert "a.scrollWidth" in h  # 展宽测量按整行（含英文模式合并行）计算

    # 3f) 图片浮窗：弹出尺寸按原图自然大小计算，不再恢复存储的旧尺寸
    assert "img.naturalWidth" in h
    assert "el.style.height = clamp(g.h" not in h
    assert "el.style.width = clamp(g.w" not in h

    # 3g) 浮窗标题（图注）中英文两行显示：zen/zh 各占一行
    assert 'capText.innerHTML' in h  # 图注以 HTML 传入（保留 zen/zh 结构）
    assert re.search(r"\.fw-title \.zen[^}]*display:\s*block", h)
    assert re.search(r"\.fw-title \.zh[^}]*display:\s*block", h)

    # 3h) 块级 zhblock（自定义盒子等块级内容）的 peek 标签放进最后一项行内末尾，不独占一行
    assert re.search(r'contains\("zhblock"\)[^}]*firstElementChild', h)

    # 3d) 图/表卡片：圆角白底矩形包住内容与 caption，宽度=正文列宽
    assert re.search(r"#article figure[^}]*border-radius", h)
    assert re.search(r"\.tblwrap[^}]*border-radius", h)

    # 自包含：零外域资源请求；KaTeX 字体内嵌 base64
    assert 'src="http' not in h
    assert "url(http" not in h
    assert "url(fonts/" not in h
    assert "data:font/woff2;base64," in h
    # 三态语言切换
    assert "lang-bi" in h and "lang-zh" in h and "lang-en" in h

    # 图片：本地相对路径且文件真实存在（HTML 与 <pid>/assets 同级）
    assets_root = tmp_path / pid / "assets"
    for src in re.findall(r'<img[^>]*\ssrc="([^"]+)"', h):
        assert src.startswith(f"{pid}/assets/"), src
        assert (tmp_path / src).is_file(), src


def test_existing_reader_pages_unchanged(REPO_ROOT):
    """fig_prefix 默认行为不变：站内阅读页仍用 assets/ 相对路径。"""
    from sitegen.assemble import _postprocess_reader_html

    html = _postprocess_reader_html(
        '<img src="__FIG__static/pipeline.pdf">', {"static/pipeline.pdf": "static_pipeline_pdf.png"}, {}
    )
    assert 'src="assets/static_pipeline_pdf.png"' in html
