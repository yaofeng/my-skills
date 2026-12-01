"""C3 合并脚本旁证清单：merge_bilingual_artifacts.py 产出 bilingual-map.json。"""


EN_TEX = """\\documentclass{article}
\\title{Test Title}
\\author{A}
\\begin{document}
\\maketitle
\\section{Intro}
First paragraph.
\\begin{itemize}
\\item one
\\item two
\\end{itemize}
\\begin{figure}
\\includegraphics{f.pdf}
\\caption{A figure}
\\end{figure}
\\begin{equation}
E=mc^2
\\end{equation}
\\begin{abstract}
We study stuff.
\\end{abstract}
\\end{document}
"""

CN_TEX = """\\documentclass{article}
\\title{测试标题}
\\author{甲}
\\begin{document}
\\maketitle
\\section{引言}
第一段。
\\begin{itemize}
\\item 一
\\item 二
\\end{itemize}
\\begin{figure}
\\includegraphics{f.pdf}
\\caption{图注}
\\end{figure}
\\begin{equation}
E=mc^2
\\end{equation}
\\begin{abstract}
我们研究东西。
\\end{abstract}
\\end{document}
"""


def _run_merge(tmp_path, monkeypatch):
    """在 tmp_path 搭最小双语工程并跑合并脚本（工作目录隔离）。"""
    import os
    import subprocess
    import sys

    en = tmp_path / "en"
    cn = tmp_path / "cn"
    out = tmp_path / "out"
    for d, text in ((en, EN_TEX), (cn, CN_TEX), (out, None)):
        d.mkdir(parents=True, exist_ok=True)
        if text:
            (d / "main.tex").write_text(text, encoding="utf-8")
    script = os.path.join(os.path.dirname(__file__), "..", "scripts", "merge_bilingual_artifacts.py")
    r = subprocess.run(
        [sys.executable, script, str(en / "main.tex"), str(cn / "main.tex"),
         "--out", str(out / "main.tex")],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60,
    )
    assert r.returncode == 0, r.stdout.decode("utf-8", "ignore")[-800:]
    return out


def test_merge_emits_bilingual_map(tmp_path):
    import json

    out = _run_merge(tmp_path, None)
    map_path = out / "bilingual-map.json"
    assert map_path.is_file(), "合并脚本必须旁证 bilingual-map.json"
    data = json.loads(map_path.read_text(encoding="utf-8"))
    assert data["units"], "清单不应为空"
    kinds = {u["kind"] for u in data["units"]}
    assert "zh-env" in kinds  # 段落/摘要/item
    assert "zh-style" in kinds  # 节标题/图注
    assert all(u["key"].startswith(("c:", "a:")) for u in data["units"])


def test_map_consistent_with_output_tex(tmp_path):
    import json

    from sitegen.bilingual_audit import extract_source_carriers

    out = _run_merge(tmp_path, None)
    data = json.loads((out / "bilingual-map.json").read_text(encoding="utf-8"))
    tex = (out / "main.tex").read_text(encoding="utf-8")
    carriers = extract_source_carriers(tex)
    assert [u["key"] for u in data["units"]] == [c["key"] for c in carriers]
    assert [u["kind"] for u in data["units"]] == [c["kind"] for c in carriers]


def test_merge_idempotent(tmp_path):
    """重跑合并（幂等）：main.tex 与 bilingual-map.json 字节级一致。"""
    out = _run_merge(tmp_path, None)
    tex1 = (out / "main.tex").read_bytes()
    map1 = (out / "bilingual-map.json").read_bytes()
    out2 = _run_merge(tmp_path, None)
    assert (out2 / "main.tex").read_bytes() == tex1
    assert (out2 / "bilingual-map.json").read_bytes() == map1


BOX_EN = """\\documentclass{article}
\\title{Test Title}
\\author{A}
\\begin{document}
\\maketitle
\\section{Intro}
First paragraph.
\\begin{warnbox}{Alert title}
Body line.
\\end{warnbox}
\\end{document}
"""

BOX_CN = """\\documentclass{article}
\\title{测试标题}
\\author{甲}
\\begin{document}
\\maketitle
\\section{引言}
第一段。
\\begin{warnbox}{警告标题}
正文行。
\\end{warnbox}
\\end{document}
"""


def test_merge_titled_generic_box_env(tmp_path):
    """带标题盒子按通用 *box 命名识别，不枚举论文私有环境名：
    任意 \\begin{xxbox}{EN 标题} 的 CN 标题应合并进 begin 行（EN | CN），
    CN 侧不得整块丢失。"""
    import os
    import subprocess
    import sys

    en = tmp_path / "en"
    cn = tmp_path / "cn"
    out = tmp_path / "out"
    for d, text in ((en, BOX_EN), (cn, BOX_CN), (out, None)):
        d.mkdir(parents=True, exist_ok=True)
        if text:
            (d / "main.tex").write_text(text, encoding="utf-8")
    script = os.path.join(os.path.dirname(__file__), "..", "scripts", "merge_bilingual_artifacts.py")
    r = subprocess.run(
        [sys.executable, script, str(en / "main.tex"), str(cn / "main.tex"),
         "--out", str(out / "main.tex")],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60,
    )
    assert r.returncode == 0, r.stdout.decode("utf-8", "ignore")[-800:]
    tex = (out / "main.tex").read_text(encoding="utf-8")
    assert "\\begin{warnbox}{Alert title" in tex
    assert "警告标题" in tex, "带标题盒子的 CN 标题不得丢失"
    assert "Body line." in tex  # EN 体保留
