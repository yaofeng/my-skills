def test_zhstyle_variants():
    from sitegen.preprocess import ZH_MARK, mark_zhstyle

    b = r"\section{Introduction\\ \texorpdfstring{\zhstyle}{}引言}"
    assert ZH_MARK + "引言}" in mark_zhstyle(b)
    b2 = r"Loss curves. \newline \texorpdfstring{\zhstyle}{} 损失曲线"
    assert "Loss curves. \\newline " + ZH_MARK + " 损失曲线" == mark_zhstyle(b2)
    assert mark_zhstyle(r"a \zhstyle b") == "a " + ZH_MARK + " b"


def test_cites():
    from sitegen.preprocess import mark_cites

    out = mark_cites(r"见 \cite{a2023,b2024} 与 \citep{c}。")
    assert out == "见 @@CITE:a2023,b2024@@ 与 @@CITE:c@@。"


def test_normalize_table_star():
    """table* 环境 pandoc 会丢 caption → 归一为 table（位置参数保留）。"""
    from sitegen.preprocess import normalize_float_envs

    body = "\\begin{table*}[t]\n\\caption{T}\\begin{tabular}{c}a\\end{tabular}\n\\end{table*}\n"
    out = normalize_float_envs(body)
    assert "\\begin{table}[t]" in out and "\\end{table}" in out
    assert "table*" not in out


def test_zhstyle_adjacent_to_cjk():
    """\\zhstyle 紧贴中文（无空格）时词边界失效 → 哨兵必须插入，否则 pandoc 吞命令致中英粘连。"""
    from sitegen.preprocess import mark_zhstyle, ZH_MARK

    out = mark_zhstyle("EN text\\zhstyle中文文本")
    assert ZH_MARK in out
    out2 = mark_zhstyle("EN\\zhstyle 中文")
    assert ZH_MARK in out2


def test_normalize_threeparttable_and_wraptable():
    """threeparttable 壳内 caption 与 wraptable 的 caption 同被 pandoc 静默丢弃
    （相关工作表、附录计数表的常见形态）：threeparttable 拆壳保留内容，
    wraptable 归一为 table[t]（与 merge 脚本的 C3 侧归一一致）。"""
    from sitegen.preprocess import normalize_float_envs

    body = (
        "\\begin{table*}\n\\scriptsize\n"
        "\\begin{threeparttable}\n"
        "\\caption{Comparisons between datasets. CN caption 甲。}\n"
        "\\begin{tabular*}{\\linewidth}{lcc}a & b\\end{tabular*}\n"
        "\\end{threeparttable}\n"
        "\\end{table*}\n"
        "\\begin{wraptable}{r}{0.5\\textwidth}\n"
        "\\captionsetup{type=table}\n"
        "\\caption{Counting accuracy. 计数精度。}\n"
        "\\begin{tabular}{c}x\\end{tabular}\n"
        "\\end{wraptable}\n"
    )
    out = normalize_float_envs(body)
    assert "threeparttable" not in out
    assert "\\caption{Comparisons between datasets. CN caption 甲。}" in out
    assert "\\begin{table}[t]" in out
    assert "wraptable" not in out
    assert "\\caption{Counting accuracy. 计数精度。}" in out


def test_normalize_multirow_shortstack_and_table_minipage():
    """multirow/shortstack 会让 pandoc 把整个表退化成 div（caption 连带丢失，
    相关工作表/消融表的常见形态）；figure 内含 captionsetup{type=table}
    的 minipage 是伪装表格（附录任务比较表的常见形态），需改写为 table 环境。"""
    from sitegen.preprocess import normalize_float_envs

    body = (
        "\\begin{table*}\n"
        "\\caption{A table. 表甲。}\n"
        "\\begin{tabular*}{\\linewidth}{@{\\extracolsep{\\fill}} lcc}\n"
        "\\multirow{4}{*}{Datasets} & \\multirow{2.5}{*}{\\shortstack{QA\\\\pairs}} & x \\\\\n"
        "\\end{tabular*}\n"
        "\\end{table*}\n"
        "\\begin{figure}[ht]\n"
        "\\begin{minipage}{0.52\\textwidth}\n"
        "\\captionsetup{type=table}\n"
        "\\caption{Distribution. 分布。}\n"
        "\\begin{tabular}{lc}a & b\\end{tabular}\n"
        "\\end{minipage}\n"
        "\\begin{minipage}{0.4\\textwidth}\n"
        "\\includegraphics{img.pdf}\n"
        "\\end{minipage}\n"
        "\\end{figure}\n"
    )
    out = normalize_float_envs(body)
    assert "multirow" not in out and "shortstack" not in out
    assert "Datasets" in out and "QA pairs" in out  # 内容保留、\\ 折为空格
    # 伪装表格 minipage → table 环境（caption 随之可被 pandoc 识别）
    assert "\\begin{table}[h]" in out
    assert "\\caption{Distribution. 分布。}" in out
    # 图片 minipage 不受影响
    assert out.count("minipage") == 2  # 一对 begin/end


def test_unwrap_figure_with_only_table_minipages():
    """双伪装表格 minipage 同居一个 figure 时，pandoc 会把其中一张表的 caption
    提升为 figure figcaption（实测：caption 双份、审计多余 ×1）：
    提升后 figure 内再无 includegraphics → 拆掉 figure 壳，各表独立成 caption。"""
    from sitegen.preprocess import normalize_float_envs

    body = (
        "\\begin{figure}[ht]\n"
        "\\begin{minipage}{0.385\\textwidth}\n"
        "\\captionsetup{type=table}\n"
        "\\caption{Detection. 检测任务的比较。}\n"
        "\\begin{tabular}{lc}a & b\\end{tabular}\n"
        "\\end{minipage}\n"
        "\\begin{minipage}{0.6\\textwidth}\n"
        "\\captionsetup{type=table}\n"
        "\\caption{Caption task. 图像描述任务的比较。}\n"
        "\\begin{tabular}{lc}c & d\\end{tabular}\n"
        "\\end{minipage}\n"
        "\\end{figure}\n"
        "\\begin{figure}[ht]\n"
        "\\begin{minipage}{0.5\\textwidth}\n"
        "\\captionsetup{type=table}\n"
        "\\caption{Mixed. 混合。}\n"
        "\\begin{tabular}{lc}e & f\\end{tabular}\n"
        "\\end{minipage}\n"
        "\\begin{minipage}{0.4\\textwidth}\n"
        "\\includegraphics{img.pdf}\n"
        "\\end{minipage}\n"
        "\\end{figure}\n"
    )
    out = normalize_float_envs(body)
    # 纯表格 figure：壳被拆掉，两张表 caption 各一次
    assert "图像描述任务的比较" in out and "检测任务的比较" in out
    assert out.count("图像描述任务的比较") == 1 and out.count("检测任务的比较") == 1
    # 混合 figure（含 includegraphics）保留
    assert "\\includegraphics" in out
    assert "混合" in out
    assert out.count("figure") == 2  # 一对 begin/end（仅混合 figure）


def test_unwrap_setlength_stray_group_around_tabular():
    r"""\setlength{…}{…} 之后的游离 `{` 包裹组（列间距压缩惯例，超宽基准表
    的常见形态）会让 pandoc 把整个 table 浮动体静默丢弃——数据行与双语
    caption 全部消失。归一必须剥掉该包裹组只留内容，setlength 本体保留。"""
    import re as _re

    from sitegen.convert import _run_pandoc
    from sitegen.preprocess import normalize_float_envs

    body = (
        "\\begin{table}[ht]\n"
        "\\centering\n"
        "\\setlength{\\tabcolsep}{0.25mm}{\n"
        "\\begin{tabular}{|c|c|c|}\n"
        "\\hline\n"
        "Model & mAP & FPS \\\\\n"
        "A & 0.9 & 44 \\\\\n"
        "\\hline\n"
        "\\end{tabular}}\n"
        "\\caption{Benchmark. 基准。}\n"
        "\\end{table}\n"
    )
    out = normalize_float_envs(body)
    assert "\\setlength{\\tabcolsep}{0.25mm}" in out  # 本体保留
    assert not _re.search(r"\\setlength\{[^{}]*\}\{[^{}]*\}\s*\{", out)  # 游离组剥掉
    assert "\\begin{tabular}" in out and "\\end{tabular}" in out
    assert "\\end{tabular}}" not in out  # 配对的收组花括号一并剥掉
    # e2e：归一后 pandoc 不再丢表（数据行与 caption 双双在）
    doc = "\\documentclass{article}\n\\begin{document}\n" + out + "\n\\end{document}\n"
    html = _run_pandoc(doc)
    assert "Model" in html, html[:200]
    assert "基准" in html
    assert "0.9" in html


def test_normalize_multirow_star_and_color_red_cells():
    r"""multirow 星号后置形态 \\multirow{n}*{内容} 与单元格 \\color{red}{值}
    包装（基准对比表常见）：任一残留在 tabular 里都会让 pandoc 把整表退化成
    <div class="tabular">（无 <table>、caption 丢失、色组单元格被吞）。
    拆包/剥色后 pandoc 输出真表格与双语 caption。"""
    from sitegen.convert import _run_pandoc
    from sitegen.preprocess import normalize_float_envs

    body = (
        "\\begin{table}[ht]\n"
        "\\centering\n"
        "\\begin{tabular}{|c|c|c|}\n"
        "\\hline\n"
        "\\rowcolor{pink} Model & mAP & FPS \\\\\n"
        "\\multirow{2}*{Det} & \\color{red}{0.9} & 44 \\\\\n"
        " & 0.8 & 33 \\\\\n"
        "\\hline\n"
        "\\end{tabular}\n"
        "\\caption{Benchmark. 基准。}\n"
        "\\end{table}\n"
    )
    out = normalize_float_envs(body)
    assert "multirow" not in out and "Det" in out
    assert "\\color{red}" not in out and "0.9" in out
    doc = "\\documentclass{article}\n\\begin{document}\n" + out + "\n\\end{document}\n"
    html = _run_pandoc(doc)
    assert "<table" in html, html[:300]
    assert "基准" in html and "0.9" in html and "33" in html
