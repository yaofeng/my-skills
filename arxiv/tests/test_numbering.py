BODY = r"""
\begin{figure}\includegraphics{a.pdf}\caption{A}\label{fig:a}\end{figure}
\begin{table}\caption{T}\label{tab:t}\end{table}
\begin{equation}x\label{eq:one}\end{equation}
\begin{align}a\\ b\label{eq:two}\end{align}
\begin{figure*}\caption{B}\label{fig:b}\end{figure*}
\begin{equation*}y\end{equation*}
"""


def test_numbers():
    from sitegen.numbering import build_label_numbers

    m = build_label_numbers(BODY)
    # align 按行编号：eq:one=1，align 第一行=2、第二行（label 所在）=3
    assert m == {"fig:a": "1", "tab:t": "1", "eq:one": "1", "eq:two": "3", "fig:b": "2"}


def test_replace():
    from sitegen.numbering import build_label_numbers, replace_refs

    m = build_label_numbers(BODY)
    out, warn = replace_refs(r"图~\ref{fig:a} 与 式~\eqref{eq:one}、坏引用\ref{nope}", m)
    assert "图~1" in out and "式~(1)" in out
    assert warn == ["nope"]


def test_section_labels_and_align_rows():
    from sitegen.numbering import build_label_numbers

    body = (
        "\\section{Intro}\\label{sec:intro}\n"
        "文本\\ref{sec:intro}。\n"
        "\\section{Method}\n"
        "\\subsection{Detail}\\label{sec:detail}\n"
        "\\begin{align}\n"
        "a &= b \\\\\n"
        "c &= d \\label{eq:two}\n"
        "\\end{align}\n"
        "\\begin{equation}\\label{eq:one}e\\end{equation}\n"
    )
    labels = build_label_numbers(body)
    assert labels["sec:intro"] == "1"
    assert labels["sec:detail"] == "2.1"  # 小节号 = 主.次
    assert labels["eq:two"] == "2"  # align 第二行
    assert labels["eq:one"] == "3"  # 计数跨环境连续


def test_theorem_envs_and_algorithm_counter():
    r"""pandoc 对 amsthm 定理族环境按类型独立计数（文档序逐实例 +1，EN/ZH 副本
    都计入），numbering 必须镜像这套编号，\ref 才能对上页面上 pandoc 印的号
    （编号错位则正文 \ref 对不上页面印刷号）。algorithm/algorithm2e 同理走 alg 计数器。"""
    from sitegen.numbering import build_label_numbers

    body = (
        "\\begin{definition}D one\\end{definition}\n"
        "\\begin{definition}D two\\end{definition}\n"
        "\\begin{definition}D three\\label{def:last}\\end{definition}\n"
        "\\begin{proposition}P one\\end{proposition}\n"
        "\\begin{proposition}P two\\end{proposition}\n"
        "\\begin{proposition}P three\\label{prop:ratio}\\end{proposition}\n"
        "\\begin{algorithm2e}[H]\\caption{Sampling}\\label{alg:samp}\\Input{$x$}\\end{algorithm2e}\n"
    )
    m = build_label_numbers(body)
    assert m["def:last"] == "3", m  # definition 计数器独立
    assert m["prop:ratio"] == "3", m  # proposition 计数器独立
    assert m["alg:samp"] == "1", m  # algorithm2e 走 alg 计数器


def test_captionof_label_binds_counter():
    r"""ICML 惯用法 \\twocolumn[\\begin{center}\\captionof{figure}{…}\\label{f}\\end{center}…]：
    label 不在浮动环境里，captionof 步进的计数器没人绑 → \\ref 显示 ??。
    captionof 必须像 \\caption 一样步进对应计数器并让后续 label 绑上（TeX 语义：
    label 绑定最近的计数器步进）。"""
    from sitegen.numbering import build_label_numbers

    body = (
        "\\twocolumn[\n"
        "\\begin{center}\n"
        "\\includegraphics[width=1.0\\linewidth]{f/teaser}\n"
        "\\captionof{figure}{Teaser.}\\label{fig:teaser}\n"
        "\\end{center}\n"
        "]\n"
        "\\section{Intro}\n"
        "\\begin{figure}\\caption{A}\\label{fig:a}\\end{figure}\n"
    )
    m = build_label_numbers(body)
    assert m["fig:teaser"] == "1", m  # captionof 步进 fig 计数器
    assert m["fig:a"] == "2", m  # 后续 figure 环境继续计数
