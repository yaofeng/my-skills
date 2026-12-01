"""showlab 模板合并脚本：论文私有字符串（模型名/机构行/作者注）必须走 CLI 参数，
脚本内不得硬编码任何具体论文内容；带标题盒子按通用 *box 命名识别。"""

EN_TEX = """\\documentclass{article}
\\title{\\textcolor{blue}{\\MODEL}: Demo Paper}
\\affiliation{Test Lab, Test University}
\\authornote{\\textsuperscript{*}Equal contribution.\\quad
            \\textsuperscript{\\textdagger}Corresponding author}
\\begin{document}
\\maketitle
\\section{Intro}
First paragraph.
\\begin{mypromptbox}{Task A}
prompt line
\\end{mypromptbox}
\\end{document}
"""

CN_TEX = """\\documentclass{article}
\\title{\\textcolor{blue}{\\MODEL}：演示论文}
\\affiliation{测试实验室，测试大学}
\\authornote{\\textsuperscript{*}同等贡献。\\quad
            \\textsuperscript{\\textdagger}通讯作者}
\\begin{document}
\\maketitle
\\section{引言}
第一段。
\\begin{mypromptbox}{任务A}
提示行
\\end{mypromptbox}
\\end{document}
"""


def _run(tmp_path, extra_args):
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
    script = os.path.join(os.path.dirname(__file__), "..", "scripts", "merge_bilingual_showlab.py")
    r = subprocess.run(
        [sys.executable, script, str(en / "main.tex"), str(cn / "main.tex"),
         "--out", str(out / "main.tex")] + list(extra_args),
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60,
    )
    assert r.returncode == 0, r.stdout.decode("utf-8", "ignore")[-800:]
    return (out / "main.tex").read_text(encoding="utf-8")


def test_no_hardcoded_paper_strings(tmp_path):
    tex = _run(tmp_path, [
        "--model-name", "DemoNet",
        "--cn-affiliation", "演示机构，演示大学",
        "--cn-authornote", "共同第一作者。",
    ])
    assert "Show-Harness" not in tex, "脚本不得注入硬编码论文名"
    assert "DemoNet" in tex, "--model-name 应替换标题中的 \\MODEL"
    assert "演示机构，演示大学" in tex, "--cn-affiliation 应追加到 \\affiliation"
    assert "共同第一作者" in tex, "--cn-authornote 应追加到 \\authornote"


def test_generic_titled_box_env(tmp_path):
    """带标题盒子按通用 *box 命名识别：CN 侧 begin 行（含标题）被保留，EN 体不丢。"""
    tex = _run(tmp_path, ["--model-name", "DemoNet"])
    assert "\\begin{mypromptbox}{任务A}" in tex, "CN 侧盒子标题行应被采用"
    assert "prompt line" in tex, "EN 体保留"
