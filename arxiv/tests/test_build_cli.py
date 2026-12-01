import re

import pytest


def _site_pids(REPO_ROOT, with_cover=False):
    """从现有 site/ 产物选取集成样本（数据驱动，不锚定具体论文）：
    单页含 article 主容器视为构建成功；with_cover 进一步要求书架卡片带 jpg 封面。"""
    ids = []
    for f in sorted((REPO_ROOT / "site" / "papers").glob("*.html")):
        h = f.read_text(encoding="utf-8", errors="ignore")
        if 'id="article"' in h:
            ids.append(f.stem)
    if with_cover:
        idx = (REPO_ROOT / "site" / "index.html").read_text(encoding="utf-8")
        covered = set()
        for card in idx.split('<a class="book"')[1:]:
            mid = re.search(r'data-id="([^"]+)"', card)
            if mid and re.search(r'<img[^>]*src="[^"]+\.jpg"', card):
                covered.add(mid.group(1))
        ids = [i for i in ids if i in covered]
    return ids


def test_skip_on_failure(REPO_ROOT, tmp_path, monkeypatch):
    import sitegen.figures as fig_mod

    from build_site import build_site

    picks = _site_pids(REPO_ROOT)[:3]
    assert len(picks) == 3, "site/ 已构建页不足 3 篇"
    victim = picks[1]  # 位置选取，不依赖论文身份

    real = fig_mod.prepare_figures

    def fake(paper_dir, images, out_assets, macros, usepackages):
        if victim in str(out_assets):
            raise RuntimeError("boom")
        return real(paper_dir, images, out_assets, macros, usepackages)

    monkeypatch.setattr(fig_mod, "prepare_figures", fake)
    rep = build_site(REPO_ROOT, out=tmp_path, only=picks)
    assert [s[0] for s in rep.skipped] == [victim]
    assert len(rep.built) == 2
    assert "boom" in rep.skipped[0][1]
    # 书架已生成，且只含成功的 2 本
    idx = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert idx.count('class="book"') == 2
    with pytest.raises(SystemExit):
        build_site(REPO_ROOT, out=tmp_path, only=picks, strict=True)


def test_katex_assets_copied(REPO_ROOT, tmp_path):
    from build_site import build_site

    picks = _site_pids(REPO_ROOT)[:1]
    assert picks, "site/ 无已构建样本"
    build_site(REPO_ROOT, out=tmp_path, only=picks)
    assert (tmp_path / "assets" / "katex" / "katex.min.css").is_file()
    assert (tmp_path / "assets" / "site.css").is_file()
    assert (tmp_path / "assets" / "site.js").is_file()
    assert list((tmp_path / "assets" / "katex" / "fonts").glob("*.woff2"))


def test_only_rebuild_keeps_existing_index(REPO_ROOT, tmp_path):
    from build_site import build_site

    picks = _site_pids(REPO_ROOT)[:2]
    assert len(picks) == 2, "site/ 已构建页不足 2 篇"
    build_site(REPO_ROOT, out=tmp_path, only=picks)
    # 增量重build其中一篇：书架必须保留两本（spec §6.10 --only=增量）
    build_site(REPO_ROOT, out=tmp_path, only=[picks[1]])
    idx = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert idx.count('class="book"') == 2, idx.count('class="book"')


def test_cover_thumb_jpg_generated(REPO_ROOT, tmp_path):
    from build_site import build_site

    picks = _site_pids(REPO_ROOT, with_cover=True)[:1]
    assert picks, "site/ 无带封面样本"
    pick = picks[0]
    build_site(REPO_ROOT, out=tmp_path, only=[pick])
    assets = tmp_path / f"papers/{pick}/assets"
    thumbs = list(assets.glob("*.jpg"))
    assert thumbs, "封面缩略图（jpg）缺失"
    idx = (tmp_path / "index.html").read_text(encoding="utf-8")
    card_srcs = re.findall(r'<div class="inner"><img[^>]*src="([^"]+)"', idx)
    assert card_srcs, "书架卡片无封面"
    assert all(s.endswith(".jpg") for s in card_srcs), f"卡片仍引用 png: {card_srcs[:2]}"
    # 缩略图必须绝对小型（make_cover_thumb 以 sips 重采样到 ≤640px 宽 JPEG；
    # 书架卡顿根因是超大封面直接上台）。相对源 PNG 的比较只在封面源本身是
    # 大图时有意义——封面源为小图的论文其 jpg 可能大于源 png，不构成卡顿
    for th in thumbs:
        size = th.stat().st_size
        assert size < 300 * 1024, f"缩略图过大（重采样失效）: {th.name} {size}B"
