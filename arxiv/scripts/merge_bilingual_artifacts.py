#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Bilingual merge for papers that use ANY \\begin{env} as a block and embed
tcolorbox-style titled boxes (any environment named *box).

Differences from merge_bilingual_ext.py:
  * every \\begin{env}...\\end{env} is a block (no whitelist), so custom
    listing boxes cannot silently fall into a paragraph block;
  * wrapfigure / wraptable are rewritten to figure[t] / table[t] first, because
    a bilingual caption doubles the float height and wrapfig cannot grow;
  * titled box (*box) titles are merged on the \\begin line as
    "EN | CN" (a two-line title overflows the title bar);
  * \\resizebox{\\linewidth}{!} is replaced by \\fitline, which only shrinks
    oversized tables instead of enlarging narrow ones.

Usage:
  merge_bilingual_artifacts.py EN_MAIN CN_MAIN --out OUT.tex
"""
import argparse
import os
import re
import sys

SEC_CMDS = ("\\section", "\\subsection", "\\subsubsection",
            "\\paragraph", "\\subparagraph")
MATH_ENVS = {"equation", "equation*", "align", "align*", "gather", "gather*",
             "multline", "multline*", "eqnarray", "eqnarray*"}
LIST_ENVS = {"itemize", "enumerate"}
CAP_ENVS = {"figure", "figure*", "table", "table*", "algorithm", "algorithm*",
            "longtable", "table", "wraptable", "wrapfigure"}

SEP = "\\quad{\\normalfont\\textbar}\\quad "


# --------------------------------------------------------------- lexer
def ttype(line):
    s = line.strip()
    if not s:
        return "blank"
    if s.startswith("%"):
        return "text"
    for cmd in SEC_CMDS:
        if s.startswith(cmd):
            return "sec"
    if s.startswith("\\title"):
        return "title"
    if s.startswith("\\maketitle"):
        return "maketitle"
    m = re.match(r"\\begin\{([^}]+)\}", s)
    if m:
        return "begin:" + m.group(1)
    m = re.match(r"\\end\{([^}]+)\}", s)
    if m:
        return "end:" + m.group(1)
    return "text"


def split_blocks(lines):
    blocks, i, n, in_doc = [], 0, len(lines), False
    while i < n:
        line, t = lines[i], ttype(lines[i])
        if t == "blank":
            i += 1
            continue
        if not in_doc:
            if t == "title":
                j, buf = i, []
                while j < n:
                    buf.append(lines[j])
                    if lines[j].strip().startswith("\\begin{document}"):
                        in_doc = True
                        j += 1
                        break
                    j += 1
                blocks.append(("title", buf))
                i = j
                continue
            if t == "maketitle":
                blocks.append(("maketitle", [line]))
                i += 1
                continue
            if line.strip().startswith("\\begin{document}"):
                in_doc = True
                blocks.append(("begin{document}", [line]))
                i += 1
                continue
            i += 1
            continue
        if t == "sec":
            blocks.append(("sec", [line]))
            i += 1
            continue
        if t.startswith("begin:"):
            env = t.split(":", 1)[1]
            j, buf, depth = i, [], 0
            while j < n:
                buf.append(lines[j])
                tj = ttype(lines[j])
                if tj == "begin:" + env:
                    depth += 1
                elif tj == "end:" + env:
                    depth -= 1
                    if depth <= 0:
                        j += 1
                        break
                j += 1
            blocks.append(("env:" + env, buf))
            i = j
            continue
        buf = []
        while i < n:
            tt = ttype(lines[i])
            if tt == "blank":
                break
            if tt == "sec":
                break
            if tt.startswith("begin:"):
                break
            buf.append(lines[i])
            i += 1
        if buf:
            blocks.append(("para", buf))
    return blocks


# --------------------------------------------------------------- text utils
def expand_inputs(text, base_dir, depth=0, seen=None, root=None):
    """Inline \\input recursively.  Paths in this project are written
    relative to main.tex even inside subdirectories, so fall back to root."""
    if seen is None:
        seen = set()
    root = root or base_dir
    pattern = re.compile(r"\\(?:input|include)\{([^}]+)\}")

    def repl(m):
        rel = m.group(1).strip()
        cand = rel if rel.endswith(".tex") else rel + ".tex"
        path = os.path.normpath(os.path.join(base_dir, cand))
        if not os.path.exists(path) and root != base_dir:
            alt = os.path.normpath(os.path.join(root, cand))
            if os.path.exists(alt):
                path = alt
        key = os.path.abspath(path)
        if key in seen:
            return "% Inline \\input{%s} skipped (cycle)" % rel
        if not os.path.exists(path):
            print("WARN: cannot expand \\input{%s}" % rel)
            return m.group(0)
        seen.add(key)
        sub = open(path, encoding="utf-8").read()
        return "\n" + expand_inputs(sub, os.path.dirname(path), depth + 1, seen,
                                    root).rstrip("\n") + "\n"

    return pattern.sub(repl, text)


def balanced_braces(s):
    d = 0
    for ch in s:
        if ch == "{":
            d += 1
        elif ch == "}":
            d -= 1
            if d < 0:
                return False
    return d == 0


def fold_multiline_captions(lines):
    out, i, n = [], 0, len(lines)
    while i < n:
        s = lines[i].strip()
        if s.startswith("\\caption{") and not balanced_braces(s):
            buf, j = lines[i], i + 1
            while j < n and not balanced_braces(buf):
                buf += "\n" + lines[j]
                j += 1
            out.append(buf)
            i = j
        else:
            out.append(lines[i])
            i += 1
    return out


def extract_arg(s, idx):
    depth, j = 0, idx
    while j < len(s):
        if s[j] == "{":
            depth += 1
        elif s[j] == "}":
            depth -= 1
            if depth == 0:
                return s[idx + 1:j], j + 1
        j += 1
    raise ValueError("unbalanced braces near: " + s[:80])


def find_command_arg(s, cmd):
    assert s.startswith(cmd), s[:40]
    i = s.index("{")
    content, end = extract_arg(s, i)
    return content, s[end:]


def strip_footnotes(text):
    """Drop \\footnote{...} from the Chinese copy: the footnote already exists
    on the English side, and duplicating it prints every URL twice."""
    out, i = [], 0
    while True:
        k = text.find("\\footnote{", i)
        if k < 0:
            out.append(text[i:])
            break
        out.append(text[i:k])
        try:
            _, end = extract_arg(text, k + len("\\footnote"))
        except ValueError:
            out.append(text[k:])
            break
        i = end
    return "".join(out)


def strip_comment_lines(s):
    return "\n".join(l for l in s.split("\n") if not l.strip().startswith("%"))


def merged_caption(e_cap, c_cap):
    e = strip_comment_lines(e_cap).strip()
    c = strip_comment_lines(c_cap).strip()
    if e == c:
        return e
    return "%s\\newline{} \\texorpdfstring{\\zhstyle}{}%s" % (e, c)


def caption_parts(line):
    """Return (prefix_without_caption_braces, optional_arg, text) or None."""
    s = line.strip()
    m = re.match(r"^(\\caption)(\[(?:[^\]]|\][^\{])*\])?\{(.*)\}$", s, re.S)
    if not m:
        return None
    return m.group(2) or "", m.group(3)


def merge_env_caption(elines, clines):
    """Merge the first \\caption of an env block (EN body kept)."""
    elines = fold_multiline_captions(list(elines))
    c_caps = [l for l in fold_multiline_captions(list(clines))
              if l.strip().startswith("\\caption{")]
    ci = 0
    for k, l in enumerate(elines):
        if l.strip().startswith("\\caption{"):
            ep = caption_parts(l)
            if ep is None:
                continue
            e_opt, e_txt = ep
            c_txt = ""
            if ci < len(c_caps):
                cp = caption_parts(c_caps[ci])
                ci += 1
                if cp:
                    c_txt = cp[1]
            elines[k] = "\\caption%s{%s}" % (e_opt, merged_caption(e_txt, c_txt))
            break
    return elines


# Titled boxes are recognized by the generic *box naming convention
# (tcolorbox-family), not an enumerated list of environment names.
BOX_RE = re.compile(r"^(\s*\\begin\{(\w*box)\}(\[[^\]]*\])?)\{(.*)\}\s*$")


def merge_box_title(elines, clines):
    def find(lines):
        for k, l in enumerate(lines):
            m = BOX_RE.match(l)
            if m:
                return k, m
        return None, None

    ke, me = find(elines)
    kc, mc = find(clines)
    if me is None:
        return elines, None
    e_title = me.group(4)
    c_title = mc.group(4) if mc else ""
    if not c_title or c_title == e_title:
        return elines, None
    new = "%s{%s%s%s}" % (me.group(1), e_title, SEP, c_title)
    elines[ke] = new
    return elines, c_title


# --------------------------------------------------------------- normalisation
def normalise(text):
    t = text
    # one \\input per line so it becomes its own block (never glued to a paragraph)
    t = re.sub(r"(?m)^(\s*)\\(input|include)\{", r"\n\1\\\2{", t)
    # wrapfigure -> figure[t]
    t = re.sub(r"\\begin\{wrapfigure\}(\[[^\]]*\])?\{[^}]*\}\{[^}]*\}",
               r"\\begin{figure}[t]", t)
    t = t.replace("\\end{wrapfigure}", "\\end{figure}")
    # wraptable -> table[t]
    t = re.sub(r"\\begin\{wraptable\}\{[^}]*\}\{[^}]*\}", r"\\begin{table}[t]", t)
    t = t.replace("\\end{wraptable}", "\\end{table}")
    # wrap-figure scaffolding that has no meaning inside a float
    t = re.sub(r"(?m)^\s*\\vspace\{-\+?\\intextsep\}\s*$\n?", "", t)
    t = re.sub(r"(?m)^\s*\\vspace\{\\dimexpr-\\intextsep[^}]*\}\s*$\n?", "", t)
    t = re.sub(r"(?m)^\s*\\setlength\{\\abovecaptionskip\}\{[^}]*\}\s*$\n?", "", t)
    t = re.sub(r"(?m)^\s*\\setlength\{\\belowcaptionskip\}\{[^}]*\}\s*$\n?", "", t)
    t = re.sub(r"(?m)^\s*\\vspace\{-4pt\}\s*$\n?", "", t)
    # floats that were inline must now take a sane width
    t = t.replace("width=\\linewidth]{figures/evaluation_confusion_matrices.pdf}",
                  "width=0.56\\linewidth]{figures/evaluation_confusion_matrices.pdf}")
    t = t.replace("width=\\linewidth]{figures/recursive_harness_selection.pdf}",
                  "width=0.62\\linewidth]{figures/recursive_harness_selection.pdf}")
    # a fixed \\resizebox both shrinks and enlarges; \\fitline only shrinks
    t = t.replace("\\resizebox{\\linewidth}{!}{", "\\fitline{")
    # pdfLaTeX font switches inside listings force T1/OT1 fonts under XeTeX
    t = t.replace("\\fontencoding{OT1}\\fontfamily{cmtt}\\fontseries{m}\\fontshape{n}\\selectfont",
                  "\\ttfamily")
    t = t.replace("\\fontencoding{OT1}\\fontfamily{cmr}\\bfseries\\footnotesize",
                  "\\headingfont\\bfseries\\footnotesize")
    # Inter has no small-caps shapes: \textsc would warn on every \method{}
    # footnote inside a float caption cannot reach its \\footnotetext:
    # fold the note into the caption text on both sides
    t = t.replace(
        "{Schematic of recursive harness update, filtering, and selection.\\protect\\footnotemark}",
        "{Schematic of recursive harness update, filtering, and selection. "
        "In practice, fewer than three distinct harnesses may be retained.}")
    t = re.sub(r"(?m)^\s*\\footnotetext\{In practice, filtering and selection[^\n]*\n?", "", t)
    return t


# --------------------------------------------------------------- merge driver
def build(en_path, cn_path, out_path):
    en_dir, cn_dir = os.path.dirname(en_path), os.path.dirname(cn_path)
    en_text = normalise(expand_inputs(open(en_path, encoding="utf-8").read(), en_dir))
    cn_text = normalise(expand_inputs(open(cn_path, encoding="utf-8").read(), cn_dir))

    en = split_blocks(en_text.splitlines())
    cn = split_blocks(cn_text.splitlines())
    print("blocks EN=%d CN=%d" % (len(en), len(cn)))
    if len(en) != len(cn):
        for i, (a, b) in enumerate(zip(en, cn)):
            if a[0] != b[0]:
                print("first mismatch at %d: EN=%s CN=%s" % (i, a[0], b[0]))
                print("  EN:", "\n  EN: ".join(a[1][:3]))
                print("  CN:", "\n  CN: ".join(b[1][:3]))
                break
        sys.exit("block counts differ")
    for i, (a, b) in enumerate(zip(en, cn)):
        if a[0] != b[0]:
            print("mismatch at %d: EN=%s CN=%s" % (i, a[0], b[0]))
            print("  EN:", "\n  EN: ".join(a[1][:4]))
            print("  CN:", "\n  CN: ".join(b[1][:4]))
            sys.exit("block kind mismatch")

    ti = next(i for i, l in enumerate(cn_text.splitlines())
              if l.strip().startswith("\\title"))
    preamble = "\n".join(cn_text.splitlines()[:ti])
    preamble = preamble.replace("\\usepackage{iclr2027_conference,times}",
                                "\\usepackage{iclr2027_conference}\n\\usepackage{times}")

    out = [preamble, ""]
    out += PREAMBLE_EXTRA.split("\n")
    out += [""]

    en_title = "\n".join(en[0][1])
    cn_title = "\n".join(cn[0][1])
    e_arg, _ = find_command_arg(en_title.strip().split("\n")[0].strip(), "\\title")
    c_arg, _ = find_command_arg(cn_title.strip().split("\n")[0].strip(), "\\title")
    plain_en = re.sub(r"\\\\\s*", " ", e_arg)
    plain_cn = re.sub(r"\\\\\s*", " ", c_arg)
    out.append("\\title{\\texorpdfstring{\\headingfont\\bfseries %s\\\\\\zhstyle %s}{%s %s}}"
               % (e_arg, c_arg, re.sub(r"\s+", " ", plain_en), re.sub(r"\s+", " ", plain_cn)))
    author = en_title.split("\\author", 1)[1].rsplit("\\begin{document}", 1)[0].strip()
    out.append("\\author" + author)
    out.append("\\iclrfinalcopy")
    out.append("")
    out.append("\\begin{document}")
    out.append("\\raggedbottom")
    out.append("\\setlength\\textfloatsep{12pt plus 3pt minus 3pt}")
    out.append("\\setlength\\intextsep{12pt plus 3pt minus 3pt}")
    out.append("\\setlength\\abovecaptionskip{7pt}")
    out.append("\\setlength\\belowcaptionskip{0pt}")
    out.append("\\newgeometry{margin=0.7in,headheight=12pt,headsep=25pt,footskip=30pt}")
    out.append("")

    pending_cn_head = None
    pairs = list(zip(en[1:], cn[1:]))
    skip = set()
    for idx, (eb, cb) in enumerate(pairs):
        if idx in skip:
            continue
        kind = eb[0]
        if pending_cn_head and kind not in ("para",):
            pcmd, pc_arg = pending_cn_head
            pending_cn_head = None
            out += ["\\begin{zh}", "%s{%s}" % (pcmd, pc_arg), "\\end{zh}", ""]
        if kind in ("maketitle", "begin{document}", "title"):
            if kind == "maketitle":
                out += ["\\maketitle", ""]
            continue
        if kind == "env:abstract":
            eb_body = re.sub(r"\\begin\{abstract\}|\\end\{abstract\}", "", "\n".join(eb[1]))
            cb_body = re.sub(r"\\begin\{abstract\}|\\end\{abstract\}", "", "\n".join(cb[1]))
            out += ["\\begin{abstract}", eb_body.strip(), "\\par", "\\begin{zh}",
                    cb_body.strip(), "\\end{zh}", "\\end{abstract}", ""]
        elif kind == "sec":
            el, cl = eb[1][0], cb[1][0]
            done = False
            for cmd in SEC_CMDS:
                if el.strip().startswith(cmd):
                    e_arg, rest = find_command_arg(el.strip(), cmd)
                    star = "*" if el.strip()[len(cmd):len(cmd) + 1] == "*" else ""
                    c_arg, _ = find_command_arg(cl.strip(), cmd)
                    if cmd in ("\\paragraph", "\\subparagraph") and not rest.strip():
                        out.append("%s%s{%s}" % (cmd, star, e_arg))
                        pending_cn_head = (cmd, c_arg)
                    elif cmd in ("\\paragraph", "\\subparagraph"):
                        out += ["%s%s{%s}%s" % (cmd, star, e_arg, rest), "",
                                "\\begin{zh}", "%s%s{%s}" % (cmd, star, c_arg), "\\end{zh}", ""]
                    elif e_arg == c_arg:
                        out += ["%s%s{%s}%s" % (cmd, star, e_arg, rest), ""]
                    else:
                        out += ["%s%s{%s\\newline{} \\texorpdfstring{\\zhstyle}{}%s}%s"
                                % (cmd, star, e_arg, c_arg, rest), ""]
                    done = True
                    break
            if not done:
                sys.exit("unparsed heading: " + el[:80])
            if cmd in ("\\section", "\\subsection", "\\subsubsection"):
                out.append("")
        elif kind == "para":
            et, ct = "\n".join(eb[1]), "\n".join(cb[1])
            if et.strip() == "\\maketitle":
                out += ["\\maketitle", ""]
                continue
            if pending_cn_head:
                pcmd, pc_arg = pending_cn_head
                pending_cn_head = None
                ct = "%s{%s} %s" % (pcmd, pc_arg, ct.lstrip())
            # display equations that follow the English paragraph belong to it:
            # emit them before the Chinese copy so the English flow stays intact
            j = idx + 1
            while j < len(pairs):
                nk = pairs[j][0][0]
                if nk.startswith("env:") and nk[4:] in MATH_ENVS:
                    skip.add(j)
                    j += 1
                else:
                    break
            maths = ["\n".join(pairs[k][0][1]) for k in range(idx + 1, j)]
            if et.strip() == ct.strip():
                out += [et.strip(), ""]
                out += [m for m in maths]
                if maths:
                    out.append("")
            else:
                out += [et.rstrip(), ""]
                out += [m for m in maths]
                if maths:
                    out.append("")
                out += ["\\begin{zh}",
                        strip_footnotes(re.sub(r"\\label\{[^}]*\}", "", ct)).rstrip(),
                        "\\end{zh}", ""]
        elif kind.startswith("env:"):
            env = kind[4:]
            if env in LIST_ENVS:
                ei = [l for l in eb[1] if l.strip().startswith("\\item")]
                ci = [l for l in cb[1] if l.strip().startswith("\\item")]
                if len(ei) != len(ci):
                    sys.exit("%s item counts differ" % env)
                body = [l for l in eb[1][1:-1] if l.strip()]
                simple = all(l.strip().startswith("\\item") for l in body) and \
                    not any(l.strip().startswith("\\begin{") for l in body)
                if simple:
                    out.append("\\begin{%s}" % env)
                    for e, c in zip(ei, ci):
                        out.append("    \\item %s" % e.strip()[5:].strip())
                        out.append("    \\item \\begin{zh}%s\\end{zh}" % c.strip()[5:].strip())
                    out += ["\\end{%s}" % env, ""]
                else:
                    out += ["\n".join(eb[1]), "", "\\begin{zh}", "\n".join(cb[1]),
                            "\\end{zh}", ""]
            elif env in MATH_ENVS:
                out += ["\n".join(eb[1]), ""]
            elif env.endswith("box"):
                lines, _ = merge_box_title(list(eb[1]), list(cb[1]))
                out += ["\n".join(lines), ""]
            elif env in CAP_ENVS:
                out += ["\n".join(merge_env_caption(eb[1], cb[1])), ""]
            else:
                # unknown environment: keep the English body, warn once
                print("NOTE: env %r kept English-side only" % env)
                out += ["\n".join(eb[1]), ""]
        else:
            sys.exit("unhandled block kind: " + kind)

    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    print("written", out_path)
    # 方案一旁证清单：bilingual-map.json（可 diff 的 zh 单元记录，
    # 与 sitegen/bilingual_audit.py 的审计抽取同源；一致性由 tests/test_merge_bilingual 钉住）
    from pathlib import Path

    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from sitegen.bilingual_audit import write_manifest

    paper_id = os.path.basename(os.path.dirname(os.path.abspath(out_path)))
    write_manifest(Path(out_path), "\n".join(out), paper_id)
    print("written", os.path.join(os.path.dirname(os.path.abspath(out_path)), "bilingual-map.json"))


PREAMBLE_EXTRA = r"""% ---- bilingual CJK setup (injected) ----
\usepackage{xeCJK}
\usepackage{geometry}
\usepackage{xurl}
% PingFang SC: the .ttc holds 24 faces and fontconfig always resolves the
% family name to index 0 (HK glyphs).  The SC Regular/Semibold faces are
% exported once to fonts/ and loaded by path, which also gives real bold.
\setCJKmainfont[Path=fonts/,UprightFont=PingFangSC-Regular.otf,
  BoldFont=PingFangSC-Semibold.otf,ItalicFont=PingFangSC-Regular.otf,
  BoldItalicFont=PingFangSC-Semibold.otf,SmallCapsFont=PingFangSC-Regular.otf]{PingFang SC}
\setCJKsansfont[Path=fonts/,UprightFont=PingFangSC-Regular.otf,
  BoldFont=PingFangSC-Semibold.otf]{PingFang SC}
\setCJKmonofont[Path=fonts/,UprightFont=PingFangSC-Regular.otf]{PingFang SC}
\definecolor{zhgray}{RGB}{122,122,122}
\makeatletter
\newcommand{\zhstyle}{\color{zhgray}\fontsize{\dimexpr\f@size pt * 9 / 10\relax}{\dimexpr\baselineskip * 9 / 10\relax}\selectfont}
\makeatother
\newenvironment{zh}{\zhstyle}{}
\pdfstringdefDisableCommands{\let\zhstyle\relax \let\newline\relax
  \let\footnotesize\relax \let\scriptsize\relax \let\headingfont\relax}
% --- House reading fonts: Inter body, Helvetica headings ---
\setmainfont[BoldFont=Inter-Bold.otf,ItalicFont=Inter-Italic.otf,
  BoldItalicFont=Inter-BoldItalic.otf]{Inter-Regular.otf}
\newfontfamily\headingfont{Helvetica}[BoldFont={Helvetica Bold},ItalicFont={Helvetica Oblique}]
% The ICLR sty typesets headings in small caps; swap to Helvetica bold while
% keeping the template's spacing (sectsty cannot do that on its own).
\makeatletter
\def\section{\@startsection {section}{1}{\z@}{-2.0ex plus
    -0.5ex minus -.2ex}{1.5ex plus 0.3ex minus0.2ex}{\headingfont\large\bfseries\raggedright}}
\def\subsection{\@startsection {subsection}{2}{\z@}{-1.8ex plus
    -0.5ex minus -.2ex}{0.8ex plus .2ex}{\headingfont\normalsize\bfseries\raggedright}}
\def\subsubsection{\@startsection {subsubsection}{3}{\z@}{-1.5ex plus
    -0.5ex minus -.2ex}{0.5ex plus .2ex}{\headingfont\normalsize\bfseries\raggedright}}
\makeatother
% Inter/Helvetica carry no small-caps shapes: silence \sc and \textsc.
\renewcommand{\sc}{}
\renewcommand{\textsc}[1]{#1}
% bare hyperref draws a cyan/green box around every \cite and \ref
\hypersetup{hidelinks}
% Restore the centred masthead the sty commented out; 0.7in margins expose it.
\makeatletter
\def\@maketitle{\vbox{\hsize\textwidth\linewidth\hsize \centering
{\LARGE\sc \@title\par}
\ificlrfinal
    \lhead{Published as a conference paper at ICLR 2027}%
    \def\And{\end{tabular}\hfil\linebreak[0]\hfil
            \begin{tabular}[t]{c}\bf\rule{\z@}{24pt}\ignorespaces}%
  \def\AND{\end{tabular}\hfil\linebreak[4]\hfil
            \begin{tabular}[t]{c}\bf\rule{\z@}{24pt}\ignorespaces}%
    \begin{tabular}[t]{c}\bf\rule{\z@}{24pt}\@author\end{tabular}\par
\else
    \lhead{Under review as a conference paper at ICLR 2027}%
    \def\And{\end{tabular}\hfil\linebreak[0]\hfil
            \begin{tabular}[t]{c}\bf\rule{\z@}{24pt}\ignorespaces}%
  \def\AND{\end{tabular}\hfil\linebreak[4]\hfil
            \begin{tabular}[t]{c}\bf\rule{\z@}{24pt}\ignorespaces}%
    \begin{tabular}[t]{c}\bf\rule{\z@}{24pt}Anonymous authors\\Paper under double-blind review\end{tabular}\par
\fi
\vskip 0.3in minus 0.1in}}
\makeatother
% Shrink a table only when it is really too wide (\resizebox would enlarge).
\newsavebox{\fitlinebox}
\newcommand{\fitline}[1]{%
  \savebox{\fitlinebox}{#1}%
  \ifdim\wd\fitlinebox>\linewidth
    \resizebox{\linewidth}{!}{\usebox{\fitlinebox}}%
  \else
    \usebox{\fitlinebox}%
  \fi}
% Float-only pages centre their content vertically by default; with reading
% margins that leaves a huge band of white space, so start floats at the top.
\makeatletter
\setlength{\@fptop}{0pt}
\setlength{\@fpbot}{0pt plus 1fil}
\makeatother
% Display maths sat in a large gap because of \parskip; tighten it.
\setlength{\abovedisplayskip}{8pt plus 3pt minus 2pt}
\setlength{\belowdisplayskip}{8pt plus 3pt minus 2pt}
\setlength{\abovedisplayshortskip}{4pt plus 1pt}
\setlength{\belowdisplayshortskip}{4pt plus 1pt}
% --- Readability tuning: relaxed line spacing + block separation ---
\linespread{1.25}
\setlength{\parskip}{0.5em plus 0.15em minus 0.1em}
\setlength{\parindent}{0pt}
% ---- end bilingual setup ----"""


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("en_main")
    ap.add_argument("cn_main")
    ap.add_argument("--out", default="main.tex")
    a = ap.parse_args()
    build(a.en_main, a.cn_main, a.out)