from sitegen.convert import MathItem


def test_render_ok_and_broken():
    from sitegen.mathrender import render_math

    out = render_math([MathItem("m1", "x^2", False), MathItem("m2", "\\frac{)", True)])
    assert "katex" in out["m1"]
    assert "frac" in out["m2"]  # 失败降级：原文回显，不抛异常


def test_label_stripped_before_katex():
    r"""\label{...} 必须在送 KaTeX 前剥掉：KaTeX 不识别该命令，
    命令名标红、花括号当分组吞掉，内容被当公式渲染（\labeleq : level−state 事故）。"""
    from sitegen.mathrender import render_math

    out = render_math([MathItem("m1", "\\label{eq:level-state} z_t^2 = E z", True)])
    h = out["m1"]
    assert "label" not in h and "eq:level-state" not in h
    assert "katex" in h  # 其余公式正常渲染
    # \tag 保留（KaTeX 支持，承担公式编号）
    out2 = render_math([MathItem("m2", "\\tag{1} x^2", True)])
    assert "katex" in out2["m2"]
