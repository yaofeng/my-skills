"""双语完整性审计（方案一）：C3 产物 zh 载体 ↔ HTML zh 区域 多重集比对。

不变量：bilingual main.tex 里每个 zh 载体（\\begin{zh} 环境、\\zhstyle/@@ZHSPLIT@@
行内标记）的中文内容，必须在产物 HTML 里作为可切换区域恰好出现一次。
丢失（配对吞掉、pandoc 静默丢弃）、截断（配对捕获吃掉内层闭合）、重复、合并
（两个 zh 并成一个区域）都会让多重集不等 → 构建期响亮失败。
"""

import pathlib

# 技能自带管线脚本目录（tests/ 与 scripts/ 同层）
_SCRIPTS_DIR = str(pathlib.Path(__file__).resolve().parents[1] / "scripts")


def test_extract_source_carriers_envs_and_zhstyle():
    from sitegen.bilingual_audit import extract_source_carriers

    tex = (
        "\\begin{document}\n"
        "\n"
        "\\section{Intro\\newline{} \\texorpdfstring{\\zhstyle}{}引言}\n"
        "English para.\n"
        "\\begin{zh}\n中文段落一。\n\\end{zh}\n"
        "\\begin{zh}\\paragraph{小标题}中文段落二。\\end{zh}\n"
        "\\begin{itemize}\n"
        "\\item one\n"
        "\\item \\begin{zh}条目甲\\end{zh}\n"
        "\\item \\begin{zh}条目乙\\end{zh}\n"
        "\\end{itemize}\n"
        "\\begin{figure}\n"
        "\\includegraphics{f.pdf}\n"
        "\\caption{A figure\\newline{} \\texorpdfstring{\\zhstyle}{}图注甲}\n"
        "\\end{figure}\n"
        "% \\begin{zh}注释行不提取\\end{zh}\n"
        "\\end{document}\n"
    )
    carriers = extract_source_carriers(tex)
    kinds = [c["kind"] for c in carriers]
    assert kinds.count("zh-env") == 5  # 两段（段落二为挂起式拆标题+正文）+ 两 item
    assert kinds.count("zh-style") == 2  # 节标题 + 图注
    keys = [c["key"] for c in carriers]
    assert any(k.startswith("c:") and "段落一" in c["preview"] for k, c in zip(keys, carriers))
    assert any(c["preview"].startswith("小标题") for c in carriers)  # 挂起式标题独立载体
    assert any("段落二" in c["preview"] for c in carriers)
    assert any("条目甲" in c["preview"] for c in carriers)
    assert any("图注甲" in c["preview"] for c in carriers if c["kind"] == "zh-style")
    assert all("注释行" not in c["preview"] for c in carriers)


def test_extract_skips_title_preamble_and_tikz():
    from sitegen.bilingual_audit import extract_source_carriers

    tex = (
        "\\documentclass{article}\n"
        "\\title{\\texorpdfstring{\\headingfont Test\\\\\\zhstyle 中文标题}{Test 中文标题}}\n"
        "\\author{A}\n"
        "\\begin{document}\n"
        "\\maketitle\n"
        "\\begin{tikzpicture}\n"
        "\\node {A @@ZHSPLIT@@ 甲};\n"
        "\\end{tikzpicture}\n"
        "\\begin{zh}\n正文中文。\n\\end{zh}\n"
        "\\end{document}\n"
    )
    carriers = extract_source_carriers(tex)
    assert len(carriers) == 1
    assert "正文中文" in carriers[0]["preview"]
    assert all("甲" not in c["preview"] and "中文标题" not in c["preview"] for c in carriers)


def test_audit_keys_pass_and_detects_loss_truncation_duplication():
    from sitegen.bilingual_audit import audit_keys, extract_source_carriers, html_zh_keys

    tex = (
        "\\begin{document}\n"
        "\\begin{zh}\n段落甲。\n\\end{zh}\n"
        "\\begin{zh}\n段落乙。\n\\end{zh}\n"
        "\\end{document}\n"
    )
    source = extract_source_carriers(tex)

    good = (
        '<div id="article"><div class="pair"><p class="enp">a</p>'
        '<p class="zhblock">段落甲。</p></div>'
        '<div class="pair"><p class="enp">b</p>'
        '<p class="zhblock">段落乙。</p></div></div>'
    )
    assert audit_keys(source, html_zh_keys(good)) == []

    # 丢失：一个 zhblock 被吞
    lost = good.replace('<p class="zhblock">段落乙。</p>', "")
    msgs = audit_keys(source, html_zh_keys(lost))
    assert len(msgs) == 1 and "段落乙" in msgs[0]

    # 截断：zh 内容被吃掉一个汉字（CJK-only key 对纯标点截断不敏感，属设计取舍）
    truncated = good.replace('<p class="zhblock">段落乙。</p>', '<p class="zhblock">段落。</p>')
    msgs = audit_keys(source, html_zh_keys(truncated))
    assert len(msgs) == 2  # 源侧缺完整版 + HTML 侧多出截断版

    # 重复：同一中文出现在两个区域
    dup = good.replace('<p class="enp">b</p>', '<p class="enp">b</p><span class="zh">段落甲。</span>')
    msgs = audit_keys(source, html_zh_keys(dup))
    assert any("段落甲" in m for m in msgs)


def test_html_zh_keys_scoping_and_noise_exclusion():
    from sitegen.bilingual_audit import html_zh_keys

    html = (
        "<nav class=\"toc\"><a><span class=\"tzh\">目录中文</span></a></nav>"
        "<div class=\"topbar\"><div class=\"bt\"><span class=\"zen\">T</span>"
        "<span class=\"zh\">顶栏标题</span></div></div>"
        '<div class="body" id="article">'
        '<h2 id="sec-abs"><span class="zen">Abstract</span><span class="zh">摘要</span></h2>'
        '<h2 id="sec-refs"><span class="zen">References</span><span class="zh">参考文献</span></h2>'
        '<span class="katex"><annotation encoding="application/x-tex">\\text{误差}</annotation></span>'
        '<div class="zh">未配对残留不应采集</div>'
        '<div class="pair"><p class="enp">x</p><p class="zhblock">唯一真区域</p></div>'
        "</div>"
    )
    keys = html_zh_keys(html)
    assert len(keys) == 1
    assert "唯一真区域" in html  # sanity


def test_extract_bare_zhstyle_line_block():
    """裸 \\zhstyle 独占行（minipage 表注惯例）：中文延续到结构边界。"""
    from sitegen.bilingual_audit import extract_source_carriers

    tex = (
        "\\begin{document}\n"
        "\\begin{minipage}{\\linewidth}\n"
        "\\par\\vspace{3pt}\n"
        "\\zhstyle\n"
        "注：可用性说明第一行。\n"
        "第二行说明。\n"
        "\\end{minipage}\n"
        "\\begin{zh}\n普通 zh 环境不受影响。\n\\end{zh}\n"
        "\\end{document}\n"
    )
    carriers = extract_source_carriers(tex)
    assert len(carriers) == 2
    block = next(c for c in carriers if "可用性" in c["preview"])
    assert "第二行" in block["preview"]  # 多行内容被并入同一载体
    assert any("普通" in c["preview"] for c in carriers)


def test_extract_zhstyle_multiline_caption_continuation():
    """行内标记后 CN 图注延续到下一行（merge 未折叠的多行 caption）：
    载体必须覆盖整段而非只截取标记行剩余部分。"""
    from sitegen.bilingual_audit import extract_source_carriers

    tex = (
        "\\begin{document}\n"
        "\\begin{figure}\n"
        "\\caption{EN sentence one.\n"
        "\\newline{} \\texorpdfstring{\\zhstyle}{}图注第一句。\n"
        "图注第二句。}\n"
        "\\end{figure}\n"
        "\\end{document}\n"
    )
    carriers = extract_source_carriers(tex)
    assert len(carriers) == 1
    assert "图注第一句" in carriers[0]["preview"]
    assert "图注第二句" in carriers[0]["preview"]


def test_extract_skips_inbody_title_lines():
    """正文内 \\title / \\icmltitle（模板把标题写在正文的惯例）：标题走 topbar，不审计。"""
    from sitegen.bilingual_audit import extract_source_carriers

    tex = (
        "\\begin{document}\n"
        "\\title{\\texorpdfstring{\\headingfont T\\\\\\zhstyle 中文标题}{T 中文标题}}\n"
        "\\icmltitle{Test\\\\ \\texorpdfstring{\\zhstyle}{}会议标题}\n"
        "\\begin{zh}\n正文中文。\n\\end{zh}\n"
        "\\end{document}\n"
    )
    carriers = extract_source_carriers(tex)
    assert len(carriers) == 1
    assert "正文中文" in carriers[0]["preview"]


def test_caption_region_strips_synthetic_number():
    from sitegen.bilingual_audit import audit_keys, extract_source_carriers, html_zh_keys

    tex = (
        "\\begin{document}\n"
        "\\begin{figure}\n"
        "\\caption{Pipeline\\newline{} \\texorpdfstring{\\zhstyle}{}流程总览}\n"
        "\\end{figure}\n"
        "\\end{document}\n"
    )
    source = extract_source_carriers(tex)
    # 产物图注：zen 英文半 + span.zh 中文半，且装配层会注入合成编号「图 3：」
    html = (
        '<div id="article"><figure><img src="a.png">'
        '<figcaption><span class="zen">Pipeline</span>'
        '<span class="zh">图 3：流程总览</span></figcaption></figure></div>'
    )
    assert audit_keys(source, html_zh_keys(html)) == []


def test_caption_en_only_not_collected():
    """EN-only 图注（merge 未双语化的内层 caption）不采集——无 zh 内容可审计。"""
    from sitegen.bilingual_audit import audit_keys, extract_source_carriers, html_zh_keys

    tex = "\\begin{document}\n\\begin{zh}\n段落甲。\n\\end{zh}\n\\end{document}\n"
    source = extract_source_carriers(tex)
    html = (
        '<div id="article"><div class="pair"><p class="enp">a</p>'
        '<p class="zhblock">段落甲。</p></div>'
        "<figure><figcaption><span class=\"zen\">Table 2: Capability comparison</span>"
        "</figcaption></figure></div>"
    )
    assert audit_keys(source, html_zh_keys(html)) == []


def test_audit_or_raise(tmp_path):
    from sitegen.bilingual_audit import audit_or_raise

    src = tmp_path / "main.tex"
    src.write_text(
        "\\begin{document}\n\\begin{zh}\n段落甲。\n\\end{zh}\n\\end{document}\n",
        encoding="utf-8",
    )
    paper = type("P", (), {"paper_id": "0000.00000-Test", "src_dir": tmp_path, "bilingual": True})()
    good = '<div id="article"><div class="pair"><p class="enp">a</p><p class="zhblock">段落甲。</p></div></div>'
    audit_or_raise(paper, good)  # 不抛

    try:
        audit_or_raise(paper, '<div id="article"><p>没有中文区域</p></div>')
        raise AssertionError("应当抛出 ValueError")
    except ValueError as e:
        assert "0000.00000-Test" in str(e) and "段落甲" in str(e)


def test_audit_skips_when_no_tex(tmp_path):
    """src_dir 无 main.tex（fixture/非双语目录）→ 审计跳过，不得抛。"""
    from sitegen.bilingual_audit import audit_or_raise

    paper = type("P", (), {"paper_id": "0000.00000-Test", "src_dir": tmp_path, "bilingual": True})()
    audit_or_raise(paper, "<div id=\"article\"><p>anything</p></div>")  # 不抛


def test_build_paper_html_runs_audit(REPO_ROOT, tmp_path, monkeypatch):
    """装配接线：build_paper_html 必须跑审计且失败向上抛（构建期响亮失败）。"""
    import sys

    sys.path.insert(0, _SCRIPTS_DIR)
    import sitegen.bilingual_audit as audit_mod
    from sitegen.assemble import build_paper_html
    from sitegen.convert import TexSource, convert_paper
    from sitegen.discover import PaperSrc
    from sitegen.metadata import PaperMeta
    from sitegen.preprocess import mark_cites, mark_zhstyle
    from sitegen.numbering import build_label_numbers, replace_refs

    body = (
        "\\section{Intro\\texorpdfstring{\\zhstyle}{}引言}\n"
        "English paragraph one.\n"
        "\\begin{zh}中文段落一。\n\\end{zh}\n"
    )
    body = mark_zhstyle(body)
    body = mark_cites(body)
    body, _ = replace_refs(body, build_label_numbers(body))
    conv = convert_paper(TexSource(body=body, macros="", usepackages=[]), cite_map={})
    meta = PaperMeta(
        paper_id="0000.00000-Test", zh_title="测试论文", en_title="Test",
        abstract_zh="摘要", abstract_en="Abs", arxiv_id="0000.00000", lang="bi", cover=None,
    )
    paper = PaperSrc(
        paper_id="0000.00000-Test", src_dir=tmp_path, bilingual=True, en_dir=None, arxiv_id="0000.00000"
    )
    src = tmp_path / "main.tex"
    src.write_text("\\begin{document}\n" + body + "\n\\end{document}\n", encoding="utf-8")

    calls = []
    real = audit_mod.audit_or_raise

    def spy(p, html):
        calls.append((p.paper_id, len(html)))
        real(p, html)

    monkeypatch.setattr(audit_mod, "audit_or_raise", spy)
    out = tmp_path / "index.html"
    build_paper_html(paper, meta, conv, {}, {}, "", out)
    assert len(calls) == 1 and calls[0][0] == "0000.00000-Test"

    # 审计失败必须炸出构建（不能静默吞掉）
    def boom(p, html):
        raise ValueError("双语完整性审计失败")

    monkeypatch.setattr(audit_mod, "audit_or_raise", boom)
    try:
        build_paper_html(paper, meta, conv, {}, {}, "", tmp_path / "index2.html")
        raise AssertionError("审计失败应当向上抛")
    except ValueError:
        pass


def test_extract_expands_text_macros():
    """\\renewcommand 定义的单 token 无参文本宏（如 \\appname→附录\\xspace）
    在载体内容里展开：否则源侧 key 缺宏展开出的中文，与 HTML 侧错配。"""
    from sitegen.bilingual_audit import audit_keys, extract_source_carriers, html_zh_keys

    tex = (
        "\\begin{document}\n"
        "\\appendix\n"
        "\\renewcommand{\\appname}{附录\\xspace}\n"
        "\\begin{zh}\n\\appname 8：数据集的详细信息。\n\\end{zh}\n"
        "\\begin{zh}\n\\appname 9：更多结果。\n\\end{zh}\n"
        "\\end{document}\n"
    )
    source = extract_source_carriers(tex)
    assert len(source) == 2
    assert all("附录" in c["preview"] for c in source)  # 宏已展开进载体

    html = (
        '<div id="article"><div class="pair"><p class="enp">a</p>'
        '<p class="zhblock">附录 8：数据集的详细信息。</p></div>'
        '<div class="pair"><p class="enp">b</p>'
        '<p class="zhblock">附录 9：更多结果。</p></div></div>'
    )
    assert audit_keys(source, html_zh_keys(html)) == []


def test_audit_skips_non_bilingual_paper(tmp_path):
    """纯中文层论文（bilingual=False）的 src_dir 是 chinese 层：无 zh 载体可作真值，
    审计必须跳过（否则整页中文区域全被误判多余）。门禁只约束双语层论文。"""
    from sitegen.bilingual_audit import audit_or_raise

    (tmp_path / "main.tex").write_text(
        "\\begin{document}\n纯中文正文，没有任何 zh 标记。\n\\end{document}\n",
        encoding="utf-8",
    )
    paper = type("P", (), {"paper_id": "0000.00000-Test", "src_dir": tmp_path, "bilingual": False})()
    audit_or_raise(paper, '<div id="article"><p class="zhblock">纯中文正文，没有任何 zh 标记。</p></div>')  # 不抛


def test_extract_splits_zh_env_with_leading_paragraph():
    """挂起式段落（zh 环境内首部 \\paragraph{CN标题。}+正文）：pandoc/装配层把标题
    渲染为独立 h4 区域、正文为独立 zhblock —— 源侧必须拆成两个载体，
    否则合并载体缺失、标题/正文区域多余。"""
    from sitegen.bilingual_audit import audit_keys, extract_source_carriers, html_zh_keys

    tex = (
        "\\begin{document}\n"
        "\\paragraph{Method overview.}\n"
        "EN body.\n"
        "\\begin{zh}\n\\paragraph{方法总览。} 在第 5 节中我们使用该模型。\n\\end{zh}\n"
        "\\end{document}\n"
    )
    source = extract_source_carriers(tex)
    assert len(source) == 2
    assert any(c["preview"].startswith("方法总览") and "在第" not in c["preview"] for c in source)
    assert any("在第" in c["preview"] and c["preview"].startswith("在第") for c in source)

    # 产物形状：h4 内 span.zh 标题 + zhblock 正文
    html = (
        '<div id="article">'
        '<h4><span class="zen">Method overview.</span>'
        '<span class="zh">方法总览。</span></h4>'
        '<div class="pair"><p class="enp">EN body.</p>'
        '<p class="zhblock">在第 5 节中我们使用该模型。</p></div>'
        "</div>"
    )
    assert audit_keys(source, html_zh_keys(html)) == []


def test_extract_keeps_non_cjk_suspended_head_as_region_key():
    """挂起式标题无中文（\\paragraph{Overview.}）：html 侧仍渲染出可见 h4 区域
    （ASCII alnum 键回退），源侧拆出的标题载体不得因「无中文」被丢弃——
    否则标题区域恒多余。"""
    from sitegen.bilingual_audit import audit_keys, extract_source_carriers, html_zh_keys

    tex = (
        "\\begin{document}\n"
        "\\begin{zh}\n\\paragraph{Overview.} 考虑状态与候选输入。\n\\end{zh}\n"
        "\\end{document}\n"
    )
    source = extract_source_carriers(tex)
    assert len(source) == 2  # 标题载体（Overview.）+ 正文载体

    html = (
        '<div class="pair"><div class="enz">EN</div>'
        '<div class="zhblock"><h4>Overview.</h4></div>'
        '<div class="zhblock"><p>考虑状态与候选输入。</p></div></div>'
    )
    assert audit_keys(source, html_zh_keys(html)) == []


def test_extract_skips_diagbox_tables():
    """含 \\diagbox 的 table 族环境被 convert 层抽成哨兵独立编译 PNG（pandoc 解析
    不了 diagbox）——其 caption 文字进图片，
    不是 HTML 文本区域，审计必须与 tikzpicture 同样排除，否则假缺失。"""
    from sitegen.bilingual_audit import extract_source_carriers

    tex = (
        "\\begin{document}\n"
        "\\begin{table*}[t]\n"
        "\\caption{Decoder design.\newline{} \texorpdfstring{\zhstyle}{}分组表头设计比较。}\n"
        "\\begin{tabular}{lcc}\\diagbox{A}{B} & 1 & 2\\\\\\end{tabular}\n"
        "\\end{table*}\n"
        "\\begin{wraptable}{r}{0.5\\textwidth}\n"
        "\\caption{Wrap diag.\newline{} \texorpdfstring{\zhstyle}{}环绕表。}\n"
        "\\begin{tabular}{lc}\\diagbox{C}{D} & 3\\\\\\end{tabular}\n"
        "\\end{wraptable}\n"
        "\\begin{table}[h]\n"
        "\\caption{Plain table.\newline{} \texorpdfstring{\zhstyle}{}普通表。}\n"
        "\\begin{tabular}{lc}a & b\\\\\\end{tabular}\n"
        "\\end{table}\n"
        "\\begin{zh}\n正文中文。\n\\end{zh}\n"
        "\\end{document}\n"
    )
    carriers = extract_source_carriers(tex)
    assert all("分组表头设计比较" not in c["preview"] for c in carriers)
    assert all("环绕表" not in c["preview"] for c in carriers)
    assert any("普通表" in c["preview"] for c in carriers)  # 无 diagbox 的表 caption 照常审计
    assert any("正文中文" in c["preview"] for c in carriers)


def test_extract_splits_zh_env_at_par_paragraph_breaks():
    r"""zh 环境内 \par 分隔的多段文本：pandoc 把 \par 渲染为段落断点，
    装配层逐段配成独立 p.zhblock 区域 —— 源侧必须按 \par 拆成每段一个载体，
    否则合并载体缺失、逐段区域恒多余。\parbox/\partial 等含 par 前缀的命令
    不是段界，不得误拆。"""
    from sitegen.bilingual_audit import audit_keys, extract_source_carriers, html_zh_keys

    tex = (
        "\\begin{document}\n"
        "\\begin{zh}\n"
        "\\hspace{1.5em}第一段以水下数据集为例展开论述。\\par\n"
        "第二段介绍相关工作与基准数据集的构建方式。\\par\n"
        "第三段总结评估指标的选择依据。\\parbox{2em}{参数组} 与 $\\partial$ 符号。\n"
        "\\end{zh}\n"
        "\\end{document}\n"
    )
    source = extract_source_carriers(tex)
    assert len(source) == 3, [c["preview"] for c in source]
    assert any(c["preview"].startswith("第一段") for c in source)
    assert any("第三段" in c["preview"] and "参数组" in c["preview"] for c in source)

    html = (
        '<div id="article">'
        '<div class="pair"><p class="enp">EN 1</p>'
        '<p class="zhblock">第一段以水下数据集为例展开论述。</p></div>'
        '<div class="pair"><p class="enp">EN 2</p>'
        '<p class="zhblock">第二段介绍相关工作与基准数据集的构建方式。</p></div>'
        '<div class="pair"><p class="enp">EN 3</p>'
        '<p class="zhblock">第三段总结评估指标的选择依据。参数组 与 符号。</p></div>'
        "</div>"
    )
    assert audit_keys(source, html_zh_keys(html)) == []


def test_extract_splits_footnote_out_of_zh_env():
    r"""zh 环境内 \footnote{...}：pandoc 把脚注内容抽到文末脚注区（li.fzh 区域），
    主文本留在原段并出现脚注标记 —— 源侧必须把脚注内容剥成独立载体并从主载体
    剔除，否则合并载体缺失、脚注区域多余。英文脚注（fzen）不入采集面。"""
    from sitegen.bilingual_audit import audit_keys, extract_source_carriers, html_zh_keys

    tex = (
        "\\begin{document}\n"
        "EN body.\\footnote{EN footnote.}\n"
        "\\begin{zh}\n"
        "主段结论引用了标记结果。\\footnote{在早期版本中该指标曾被错误报告，已在当前版本更正。}\n"
        "\\end{zh}\n"
        "\\end{document}\n"
    )
    source = extract_source_carriers(tex)
    assert len(source) == 2, [c["preview"] for c in source]
    assert any("主段结论" in c["preview"] and "错误报告" not in c["preview"] for c in source)
    assert any("错误报告" in c["preview"] and "主段结论" not in c["preview"] for c in source)

    html = (
        '<div id="article">'
        '<div class="pair"><p class="enp">EN body.</p>'
        '<p class="zhblock">主段结论引用了标记结果。2</p></div>'
        "</div>"
        '<section id="footnotes" class="footnotes"><hr><ol>'
        '<li id="fn1" class="fzen"><p>EN footnote. ↩︎</p></li>'
        '<li id="fn2" class="fzh"><p>在早期版本中该指标曾被错误报告，已在当前版本更正。 ↩︎</p></li>'
        "</ol></section>"
    )
    assert audit_keys(source, html_zh_keys(html)) == []
