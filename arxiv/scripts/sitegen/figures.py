from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

_BITMAP_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp"}

_GRAPHICSPATH_RE = re.compile(r"\\graphicspath\s*\{((?:\s*\{[^{}]*\})+)\}")

_ZH_MARK = "@@ZHSPLIT@@"


def extract_graphics_paths(macros: str) -> list[str]:
    r"""\graphicspath{{a/}{b/}} → ["a/", "b/"]；无声明返回 []。"""
    dirs: list[str] = []
    for m in _GRAPHICSPATH_RE.finditer(macros):
        for g in re.finditer(r"\{([^{}]*)\}", m.group(1)):
            d = g.group(1)
            if d and not d.endswith("/"):
                d += "/"
            dirs.append(d)
    return dirs


def make_cover_thumb(png_path: Path, out_assets: Path, stem: str) -> Path | None:
    """封面 PNG → ≤640px 宽的 JPEG 缩略图（书架性能）。失败返回 None。"""
    try:
        out_assets.mkdir(parents=True, exist_ok=True)
        dest = out_assets / f"{stem}.jpg"
        p = subprocess.run(
            ["sips", "-s", "format", "jpeg", "--resampleWidth", "640", str(png_path), "--out", str(dest)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=60,
        )
        if p.returncode != 0 or not dest.is_file() or dest.stat().st_size == 0:
            return None
        return dest
    except Exception:
        return None


def _mangle(path: str) -> str:
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", path)
    return Path(stem).stem + ".png"


def _pdf_to_png(pdf: Path, out_prefix: Path, scale_width: int | None = None) -> bool:
    # 先裁掉页边距（整页/带 margin 的图 PDF 只留内容区）；裁剪失败回退原文件
    src = pdf
    cropped = pdf.with_name(pdf.stem + "__crop.pdf")
    try:
        p = subprocess.run(
            ["pdfcrop", "--margins", "4", str(pdf), str(cropped)],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60,
        )
        if p.returncode == 0 and cropped.is_file() and cropped.stat().st_size > 0:
            src = cropped
    except Exception:
        pass
    cmd = ["pdftoppm", "-png", "-singlefile"]
    if scale_width:
        cmd += ["-scale-to-x", str(scale_width), "-scale-to-y", "-1"]
    else:
        cmd += ["-r", "150"]
    cmd += [str(src), str(out_prefix)]
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
    try:
        cropped.unlink(missing_ok=True)
    except Exception:
        pass
    return p.returncode == 0


def _png_width(png: Path) -> int:
    p = subprocess.run(
        ["sips", "-g", "pixelWidth", str(png)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    m = re.search(r"pixelWidth:\s*(\d+)", p.stdout.decode("utf-8", "ignore"))
    return int(m.group(1)) if m else 0


def _png_height(png: Path) -> int:
    p = subprocess.run(
        ["sips", "-g", "pixelHeight", str(png)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    m = re.search(r"pixelHeight:\s*(\d+)", p.stdout.decode("utf-8", "ignore"))
    return int(m.group(1)) if m else 0


def compile_tikz(snippet: str, macros: str, usepackages: list[str], workdir: Path, paper_dir: Path | None = None):
    """tikz/复杂表格片段 → 独立 PNG；失败返回 None（占位降级由调用方处理）。
    paper_dir: 论文源目录 —— 自带 .sty/.cls 会被宏引用，复制进编译目录否则缺文件报错。"""
    try:
        workdir.mkdir(parents=True, exist_ok=True)
        if paper_dir is not None:
            for f in Path(paper_dir).glob("*"):
                if f.is_file() and f.suffix in (".sty", ".cls"):
                    shutil.copyfile(f, workdir / f.name)
        # 表格片段适配 standalone：双语哨兵→换行、table 浮动→center（standalone 无浮动）、
        # \caption→\captionof（caption 包使其在浮动外可用）
        # 哨兵替换要分位置：组首 {\zhstyle …}（双语续行惯例）与行首哨兵处换行已存在，
        # 直接删标记；\newline{} 后紧跟哨兵同理（重复换行）；行中哨兵才换成 \\ ——
        # \\ 落在 algorithm2e 行首竖直模式会报 "There's no line here to end"
        snippet = re.sub(r"\{\s*" + re.escape(_ZH_MARK), "{", snippet)
        snippet = re.sub(r"(?m)^[ \t]*" + re.escape(_ZH_MARK), "", snippet)
        snippet = re.sub(r"\\newline\s*\{\}\s*" + re.escape(_ZH_MARK), _ZH_MARK, snippet)
        snippet = snippet.replace(_ZH_MARK, r"\\")
        if re.match(r"\s*\\begin\{table\}", snippet):
            # lambda 返回字面量：re.sub 模板会把 \b 当退格符吃掉
            snippet = re.sub(
                r"\\begin\{table\}(?:\[[^\]]*\])?", lambda m: "\\begin{center}", snippet
            )
            snippet = snippet.replace("\\end{table}", "\\end{center}")
            snippet = snippet.replace("\\caption{", "\\captionof{table}{")
        pkgs = list(dict.fromkeys(["tikz"] + list(usepackages)))
        if "\\captionof" in snippet and "caption" not in pkgs:
            pkgs.append("caption")
        if "\\includegraphics" in snippet and "graphicx" not in pkgs:
            pkgs.append("graphicx")
        # 纯图标字体包依赖系统装好的字体，缺字体时整个 standalone 编译直接失败；
        # 片段无 \fa 命令则剔除
        if not re.search(r"\\fa[A-Z]|\\faIcon\b", snippet):
            pkgs = [p for p in pkgs if p not in ("fontawesome", "fontawesome5")]
        # texsource 抽 usepackages 时剥掉了算法包的选项；algorithm2e 无 algo2e
        # 选项时环境名是 algorithm 而非 algorithm2e → Undefined environment。
        # 片段用 algorithm2e 环境时重注入。
        pkg_lines = []
        for p in pkgs:
            if p == "algorithm2e" and "\\begin{algorithm2e}" in snippet:
                pkg_lines.append("\\usepackage[ruled,linesnumbered,algo2e]{algorithm2e}\n")
            else:
                pkg_lines.append(f"\\usepackage{{{p}}}\n")
        # tikzpicture 内嵌 \includegraphics：被引用图片复制进编译目录（缺文件编译必炸）。
        # 替换式解析命中时按实际文件名复制并改写片段引用（xelatex 收不了 eps）
        gpaths = extract_graphics_paths(macros)
        for im in re.finditer(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}", snippet):
            rel = im.group(1).strip()
            if Path(rel).is_absolute():
                continue  # 绝对路径可直接读取；复制会让 dest 坍缩回源路径（SameFileError）
            src = _resolve_image(paper_dir, [""] + gpaths, rel)
            if src is None:
                continue
            ref = src.name
            for pfx in [""] + gpaths:
                if str(src) == str((Path(paper_dir) if paper_dir else Path("")) / (pfx + src.name)):
                    ref = pfx + src.name
                    break
            dest = workdir / ref
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dest)
            if ref != rel:
                snippet = snippet.replace("{" + rel + "}", "{" + ref + "}")
        # article + varwidth：竖排模式（center/换行/表格可用），pdfcrop 负责裁边
        doc = (
            "\\documentclass{article}\n"
            "\\pagestyle{empty}\n"
            + "".join(pkg_lines)
            + "\\usepackage{varwidth}\n"
            + "\\makeatletter\n"  # 论文宏里有 \@fnsymbol 等 @ 命令重定义，提取时丢了 makeatletter 包裹
            + macros
            + "\n\\makeatother\n"
            # 横向版式归零：论文模板会改窄 \textwidth 并把文本块放在页中，
            # tikz 内嵌 \includegraphics[width=\linewidth] 从文本左边距起排时
            # 会超出右页边被整段裁掉。
            # 文本块拉满整页宽、左边距归零，图完整落页后由 pdfcrop 裁到内容区。
            + "\\setlength{\\oddsidemargin}{-1in}\n"
            + "\\setlength{\\evensidemargin}{-1in}\n"
            + "\\setlength{\\textwidth}{\\paperwidth}\n"
            + "\\setlength{\\columnwidth}{\\paperwidth}\n"
            + "\\setlength{\\linewidth}{\\paperwidth}\n"
            + "\n\\begin{document}\n"
            # 论文宏的副作用是墨迹，pdfcrop 会把它们裁进图里（整页空白图）：
            # - lineno 行号经 \AtBeginDocument 钩子开启，页首 \pagestyle{empty} 管不住
            #   → 钩子跑完后显式关闭；
            # - 会议模板竖尺（ICLR/CVPR 系 \AddToShipoutPicture + \ifxxxfinal\else，
            #   零填充行号 000-046）在 shipout 钩子画，\thispagestyle 管不住
            #   → 清空 shipout 覆盖层并把 final 开关置真；
            # - sty 内 \pagestyle{fancy} 覆盖页首的 empty → \thispagestyle 压掉唯一一页。
            + "\\ifdefined\\nolinenumbers\\nolinenumbers\\fi\n"
            + "\\ifdefined\\iclrfinal\\iclrfinaltrue\\fi\n"
            + "\\ifdefined\\ClearShipoutPictureBG\\ClearShipoutPictureBG\\fi\n"
            + "\\thispagestyle{empty}\n"
            + "\\begin{varwidth}{\\paperwidth}\n"
            + snippet
            + "\n\\end{varwidth}\n"
            + "\\end{document}\n"
        )
        (workdir / "main.tex").write_text(doc, encoding="utf-8")
        p = subprocess.run(
            ["xelatex", "-interaction=nonstopmode", "-halt-on-error", "main.tex"],
            cwd=workdir,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=120,
        )
        pdf = workdir / "main.pdf"
        if p.returncode != 0 or not pdf.is_file():
            return None
        prefix = workdir / "fig"
        if not _pdf_to_png(pdf, prefix):
            return None
        png = workdir / "fig.png"
        return png if png.is_file() else None
    except Exception:
        return None


_IMG_EXTS = ["", ".pdf", ".png", ".jpg", ".jpeg"]


def _resolve_image(paper_dir, prefixes, path):
    """includegraphics 引用 → 磁盘文件；找不到返回 None。

    两级匹配：① 引用尾部追加扩展（引用不带扩展名的惯例写法）；② 同基名
    替换扩展——EN 源引用 .eps（arXiv 常见）而工程内是 C2 转换产物 .pdf 的
    形态；eps 本身不可被管线渲染（pdftoppm 不收、xelatex 需 shell-escape），
    必须替换到可渲染类型。"""
    root = Path(paper_dir) if paper_dir else Path("")
    cands: list[Path] = []
    stem = Path(path).stem
    for pfx in prefixes:
        for ext in _IMG_EXTS:
            cands.append(root / (pfx + path + ext))
        for ext in _IMG_EXTS[1:]:
            cands.append(root / (pfx + stem + ext))
    for c in cands:
        if c.is_file():
            return c
    return None


def prepare_figures(
    paper_dir: Path,
    images: list[str],
    out_assets: Path,
    macros: str,
    usepackages: list[str],
):
    """includegraphics 路径 → assets 内 PNG。返回 (figmap, warnings)。
    figmap: 原路径 → assets 内文件名；缺失/转换失败 → "__MISSING__:<原路径>"。"""
    out_assets.mkdir(parents=True, exist_ok=True)
    figmap: dict[str, str] = {}
    warns: list[str] = []
    gpaths = extract_graphics_paths(macros)
    for path in images:
        prefixes = [""] + gpaths
        src = _resolve_image(paper_dir, prefixes, path)
        name = _mangle(path)
        dest = out_assets / name
        if src is None:
            figmap[path] = f"__MISSING__:{path}"
            warns.append(f"图缺失: {path}")
            continue
        ext = src.suffix.lower()
        try:
            if ext == ".pdf":
                if not _pdf_to_png(src, dest.with_suffix("")):
                    raise RuntimeError("pdftoppm failed")
                if _png_width(dest) > 1600 and not _pdf_to_png(src, dest.with_suffix(""), 1600):
                    raise RuntimeError("pdftoppm rescale failed")
            elif ext in _BITMAP_EXTS:
                shutil.copyfile(src, dest)
            else:
                raise RuntimeError(f"unsupported figure type: {ext}")
            figmap[path] = name
        except Exception as e:
            figmap[path] = f"__MISSING__:{path}"
            warns.append(f"图转换失败: {path} ({e})")
    return figmap, warns
