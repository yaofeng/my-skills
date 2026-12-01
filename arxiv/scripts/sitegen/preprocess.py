from __future__ import annotations

import re

ZH_MARK = "@@ZHSPLIT@@"
CITE_MARK_FMT = "@@CITE:{}@@"

_TEXORPDF_ZHSTYLE = re.compile(r"\\texorpdfstring\s*\{\\zhstyle\}\s*\{\}")
# (?![a-zA-Z]) 而非 \b：\zhstyle 紧贴中文时 e→训 都是 \w，\b 不成立（哨兵丢失 → pandoc 吞命令、中英粘连）
_BARE_ZHSTYLE = re.compile(r"\\zhstyle(?![a-zA-Z])")
_CITE_RE = re.compile(r"\\(?:cite|citep|citet|citealp|citeauthor|citeyear)\*?\s*(?:\[[^\]]*\])?\s*\{([^}]+)\}")


def mark_zhstyle(body: str) -> str:
    # 先处理 \texorpdfstring{\zhstyle}{} 包裹形态，再处理裸 \zhstyle
    body = _TEXORPDF_ZHSTYLE.sub(ZH_MARK, body)
    body = _BARE_ZHSTYLE.sub(ZH_MARK, body)
    return body


def normalize_float_envs(body: str) -> str:
    r"""浮动环境与脆弱表格构造归一：以下形态都会让 pandoc 丢弃 caption 或把
    整张表退化成 div（相关工作对比表/消融表/附录任务表的常见形态）。

    - table* 跨栏 → table（位置参数保留）；
    - threeparttable 拆壳保留内容（pandoc 不识别该环境 → 整个 caption 静默丢失）；
    - wraptable{位置}{宽度} → table[t]（与 merge_bilingual_artifacts.py 的 C3 侧
      归一一致，兼容旧版合并脚本产出的双语工程）；
    - multirow{n}{w}{内容} → 内容、shortstack{a\\b} → a b（pandoc 表格解析脆弱点）；
    - \setlength{len}{val} 之后的游离 `{` 包裹组（列间距压缩惯例）剥组留内容
      （pandoc 会把该组连同整个 tabular 浮动体静默丢弃：数据行与双语 caption 全消失）；
    - figure 内含 \captionsetup{type=table} 的 minipage 是伪装表格 → 改写为
      table[h] 环境（pandoc 才会把 \caption 转成 <caption>）。
    """
    body = re.sub(r"\\begin\{table\*\}(\s*\[[^\]]*\])?", r"\\begin{table}\1", body)
    body = body.replace("\\end{table*}", "\\end{table}")
    body = body.replace("\\begin{threeparttable}", "").replace("\\end{threeparttable}", "")
    body = re.sub(r"\\begin\{wraptable\}\{[^}]*\}\{[^}]*\}", r"\\begin{table}[t]", body)
    body = body.replace("\\end{wraptable}", "\\end{table}")
    body = _unwrap_setlength_stray_groups(body)
    body = _unwrap_multirow_shortstack(body)
    body = _promote_table_minipages(body)
    body = _unwrap_table_only_figures(body)
    return body


def _unwrap_setlength_stray_groups(body: str) -> str:
    r"""\setlength{len}{val} 之后的游离 `{` 包裹组（列间距压缩惯例）：pandoc
    把该组连同整个 tabular 浮动体静默丢弃 → 剥组留内容。仅当组内含 tabular
    族环境时才剥（保守：其他游离组不动）。"""
    out: list[str] = []
    idx = 0
    for m in re.finditer(r"\\setlength\{[^{}]*\}\{[^{}]*\}\s*\{", body):
        depth = 0
        j = m.end() - 1
        end = len(body)
        while j < len(body):
            ch = body[j]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    end = j
                    break
            j += 1
        inner = body[m.end() : end]
        if end >= len(body) or not re.search(r"\\begin\{(tabular\*?|tabularx\*?|longtable\*?)\}", inner):
            continue
        out.append(body[idx : m.start()])
        out.append(m.group(0)[: -1].rstrip())  # setlength 两个参数，去掉游离 {
        out.append(inner)
        idx = end + 1  # 跳过配对的收组花括号
    out.append(body[idx:])
    return "".join(out)


# 内容允许一层嵌套花括号（\multirow{2.5}{*}{\shortstack{QA\\pairs}} 典型形态）
_BRACE1 = r"((?:[^{}]|\{[^{}]*\})*)"


def _unwrap_multirow_shortstack(body: str) -> str:
    # 三种实见形态：\multirow{n}{w}{内容}、\multirow{n}*{内容}（星号后置）、
    # \multirow{n}[位移]{w}{内容}。任一残留在 tabular 里都会让 pandoc 把整表
    # 退化成 div（无 <table>、caption 丢失）
    body = re.sub(
        r"\\multirow\s*\{[^}]*\}\s*(?:\[[^\]]*\])?\s*(?:\*|\{[^}]*\})\s*(?:\[[^\]]*\])?\s*\{"
        + _BRACE1
        + r"\}",
        r"\1",
        body,
    )
    body = re.sub(r"\\multirow\*?\{[^}]*\}\{[^}]*\}\{" + _BRACE1 + r"\}", r"\1", body)
    # 单元格 \color{色}{值} 包装（红色高亮惯例）：pandoc 会把整个色组单元格吞掉
    # → 剥壳留值。裸开关形态 {\color{red} …} 不动（pandoc 静默丢开关、内容保留）
    body = re.sub(r"\\color\{[^{}]*\}\{" + _BRACE1 + r"\}", r"\1", body)
    body = re.sub(
        r"\\shortstack(?:\[[^\]]*\])?\{" + _BRACE1 + r"\}",
        lambda m: re.sub(r"\\\\", " ", m.group(1)),
        body,
    )
    return body


def _promote_table_minipages(body: str) -> str:
    """figure 内含 \\captionsetup{type=table} 的 minipage → table[h]：
    只换 begin/end 行，内容原样保留。"""
    edits: list[tuple[int, int, int]] = []  # (begin_start, begin_end, end_start)
    for m in re.finditer(r"\\begin\{minipage\}\{[^}]*\}", body):
        e = body.find("\\end{minipage}", m.end())
        if e == -1:
            continue
        if "\\captionsetup{type=table}" in body[m.end() : e]:
            edits.append((m.start(), m.end(), e))
    for a, b, e in reversed(edits):
        body = body[:a] + "\\begin{table}[h]" + body[b:e] + "\\end{table}" + body[e + len("\\end{minipage}") :]
    return body


def _unwrap_table_only_figures(body: str) -> str:
    """提升后 figure 内只剩表格（无 includegraphics）→ 拆壳：pandoc 对
    figure>多表 会把其中一张表的 caption 再提升为 figcaption，造成双份。"""
    for m in re.finditer(r"\\begin\{figure\*?\}(\[[^\]]*\])?", body):
        e = body.find("\\end{figure}", m.end())
        if e == -1 or "\\includegraphics" in body[m.end() : e]:
            continue
        inner = body[m.end() : e]
        if "\\begin{table}" not in inner:
            continue
        body = body[: m.start()] + inner + body[e + len("\\end{figure}") :]
        return _unwrap_table_only_figures(body)  # 位置已失效，重扫
    return body


def mark_cites(body: str) -> str:
    return _CITE_RE.sub(lambda m: CITE_MARK_FMT.format(m.group(1)), body)
