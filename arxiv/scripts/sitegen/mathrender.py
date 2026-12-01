from __future__ import annotations

import html as _html
import json
import re as _re
import subprocess
from pathlib import Path

_MJS = Path(__file__).resolve().parents[1] / "katex_render.mjs"

_LABEL_TEX_RE = _re.compile(r"\\label\{[^}]*\}")


def _fallback(item) -> str:
    return f'<code class="math-fallback">{_html.escape(item.tex)}</code>'


def render_math(items: list) -> dict[str, str]:
    """items: list[MathItem] → {item_id: 最终 HTML}。node/katex 失败时逐项降级为原文。"""
    if not items:
        return {}
    # \label 在 KaTeX 不识别（命令名标红、花括号当分组吞掉、内容被当公式渲染）；
    # 编号簿记在 numbering 阶段已完成，送渲染前剥掉。\tag 保留（KaTeX 支持）。
    payload = {
        "items": [
            {"id": i.item_id, "tex": _LABEL_TEX_RE.sub("", i.tex), "display": i.display}
            for i in items
        ]
    }
    try:
        p = subprocess.run(
            ["node", str(_MJS)],
            input=json.dumps(payload).encode("utf-8"),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=120,
        )
        if p.returncode != 0:
            raise RuntimeError(p.stderr.decode("utf-8", "ignore")[:300])
        out = json.loads(p.stdout.decode("utf-8"))["rendered"]
    except Exception:
        out = {}
    return {i.item_id: out.get(i.item_id) or _fallback(i) for i in items}
