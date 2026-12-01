from __future__ import annotations

import re

# amsthm 定理族（pandoc LaTeX reader 识别并按类型独立计数的集合）：EN/ZH 副本
# 逐实例计入，\ref 必须镜像 pandoc 印在页面上的号（如 "Proposition 3."），否则对不上
_THM_ENVS = (
    "theorem", "lemma", "corollary", "proposition", "conjecture", "definition",
    "example", "exercise", "problem", "solution", "remark", "claim", "fact",
    "axiom", "assumption", "question", "answer", "difficulty", "assertion",
    "property", "observation", "note", "notation", "summary", "case",
)
# 编号环境 → 计数器类型；带星号（\begin{equation*}）不编号
_ENV_COUNTER = {
    "figure": "fig",
    "figure*": "fig",
    "wrapfigure": "fig",
    "table": "tab",
    "table*": "tab",
    "equation": "eq",
    "align": "eq",
    "alignat": "eq",
    "flalign": "eq",
    "gather": "eq",
    "eqnarray": "eq",
    **{name: f"thm:{name}" for name in _THM_ENVS},
    "algorithm": "alg",
    "algorithm2e": "alg",
}
# 公式族环境按行编号（LaTeX 语义）：每行一个号，\label 取所在行的号
_EQ_ROW_ENVS = {"align", "alignat", "flalign", "gather", "eqnarray"}
_SEC_RE = re.compile(r"\\(section|subsection|subsubsection)(\*?)\s*\{")
_CAPTIONOF_RE = re.compile(r"\\captionof\s*\{((?:figure|table)\*?)\}")
_BEGIN_RE = re.compile(r"\\begin\{([^}]+)\}")
_END_RE = re.compile(r"\\end\{([^}]+)\}")
_LABEL_RE = re.compile(r"\\label\{([^}]+)\}")
_EQREF_RE = re.compile(r"\\eqref\{([^}]+)\}")
_REF_RE = re.compile(r"\\ref\{([^}]+)\}")
_BREAK_RE = re.compile(r"\\\\")


def build_label_numbers(body: str) -> dict[str, str]:
    counters = {
        "fig": 0, "tab": 0, "eq": 0, "alg": 0, "sec": 0, "subsec": 0, "subsubsec": 0,
        **{f"thm:{n}": 0 for n in _THM_ENVS},
    }
    labels: dict[str, str] = {}
    stack: list[str] = []  # 打开中的编号环境名
    pending: str | None = None  # \captionof 步进的计数器（label 绑最近的计数器步进，TeX 语义）
    tokens = sorted(
        [(m.start(), "b", m.group(1)) for m in _BEGIN_RE.finditer(body)]
        + [(m.start(), "e", m.group(1)) for m in _END_RE.finditer(body)]
        + [(m.start(), "l", m.group(1)) for m in _LABEL_RE.finditer(body)]
        + [(m.start(), "s", f"{m.group(1)}{m.group(2)}") for m in _SEC_RE.finditer(body)]
        + [(m.start(), "c", m.group(1)) for m in _CAPTIONOF_RE.finditer(body)]
        + [(m.start(), r"\\", "\\\\") for m in _BREAK_RE.finditer(body)]
    )
    for _, kind, name in tokens:
        if kind == "b":
            if name in _ENV_COUNTER:
                stack.append(name)
                counters[_ENV_COUNTER[name]] += 1  # 环境首行/整环境的第一号
                pending = None
        elif kind == "c":  # \captionof{figure|table}（center 内手动题注，ICML teaser 惯用法）
            counter = "fig" if name.startswith("figure") else "tab"
            envs = ("figure", "figure*", "wrapfigure") if counter == "fig" else ("table", "table*")
            if not (stack and stack[-1] in envs):  # 浮动环境内的 caption 已随环境步进
                counters[counter] += 1
            pending = counter
        elif kind == "e":
            if stack and stack[-1] == name:
                stack.pop()
            elif name in _ENV_COUNTER and name in stack:
                stack.remove(name)
        elif kind == "s":
            base, star = name[:-1] if name.endswith("*") else name, name.endswith("*")
            if star:
                continue  # 带星节不编号（label 沿用当前节号）
            if base == "section":
                counters["sec"] += 1
                counters["subsec"] = 0
                counters["subsubsec"] = 0
            elif base == "subsection":
                counters["subsec"] += 1
                counters["subsubsec"] = 0
            else:
                counters["subsubsec"] += 1
            pending = None
        elif kind == r"\\":  # 公式族换行：下一行 +1
            if stack and stack[-1] in _EQ_ROW_ENVS:
                counters["eq"] += 1
        else:  # label
            if stack:
                top = stack[-1]
                if top in _ENV_COUNTER:
                    labels.setdefault(name, str(counters[_ENV_COUNTER[top]]))
                    continue
            if pending is not None:
                labels.setdefault(name, str(counters[pending]))
                continue
            if counters["sec"]:
                if counters["subsubsec"]:
                    num = f"{counters['sec']}.{counters['subsec']}.{counters['subsubsec']}"
                elif counters["subsec"]:
                    num = f"{counters['sec']}.{counters['subsec']}"
                else:
                    num = str(counters["sec"])
                labels.setdefault(name, num)
    return labels


def replace_refs(body: str, labels: dict[str, str]) -> tuple[str, list[str]]:
    warnings: list[str] = []

    def sub(ref_re, wrap: bool):
        def repl(m: re.Match) -> str:
            key = m.group(1)
            num = labels.get(key)
            if num is None:
                warnings.append(key)
                return "??"
            return f"({num})" if wrap else num

        return repl

    body = _EQREF_RE.sub(sub(_EQREF_RE, True), body)
    body = _REF_RE.sub(sub(_REF_RE, False), body)
    return body, warnings
