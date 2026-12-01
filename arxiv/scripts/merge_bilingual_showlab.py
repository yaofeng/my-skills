#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Bilingual merge for the Show Lab single-column template (showlab.sty).

Template-specific, paper-agnostic:
  * every \\begin{env}...\\end{env} is one block (no whitelist), so
    tcolorbox prompt listings (*box environments + lstlisting) stay whole;
  * wrapfigure -> figure[t] on both sides, because a bilingual caption doubles
    the float height and wrapfig cannot grow;
  * abstract (a tcolorbox in this template) is merged explicitly, otherwise it
    would be treated as an unknown environment and lose the Chinese text;
  * caption merges happen position by position, so a wrapfigure with two
    sub-captions plus a main caption keeps all three bilingual;
  * itemize/enumerate are split into item chunks and interleaved;
  * \\paragraph / \\subparagraph run-in headings are emitted as EN heading +
    EN text, then CN heading is prepended to the following zh block.

Paper-specific strings (model macro value, affiliation line, author note) are
CLI parameters, never hardcoded; content-level layout fixes belong to the
paper's own project, not this script.

Usage:
  merge_bilingual_showlab.py EN_MAIN CN_MAIN --out OUT.tex
  [--model-name NAME] [--cn-affiliation 中文机构行] [--cn-authornote 中文作者注]
"""
import argparse
import os
import re
import sys

SEC_CMDS = ("\\subsubsection", "\\subsection", "\\section", "\\part",
            "\\paragraph", "\\subparagraph")
MATH_ENVS = {"equation", "equation*", "align", "align*", "gather", "gather*",
             "multline", "multline*", "eqnarray", "eqnarray*"}
LIST_ENVS = {"itemize", "enumerate"}
CAP_ENVS = {"figure", "figure*", "table", "table*", "longtable"}
# boxes whose first argument is a single-line title: recognized by the
# generic *box naming convention (tcolorbox-family), not an enumerated list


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
    if re.match(r"\\title\s*\{", s):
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
            if tt in ("blank", "sec") or tt.startswith("begin:"):
                break
            buf.append(lines[i])
            i += 1
        if buf:
            blocks.append(("para", buf))
    return blocks


# --------------------------------------------------------------- text utils
def expand_inputs(text, base_dir, depth=0, seen=None, root=None):
    """Inline \\input/\\include.  Paths are written relative to main.tex even
    inside subdirectories, so fall back to the root directory."""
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


def strip_comment_lines(s):
    return "\n".join(l for l in s.split("\n") if not l.strip().startswith("%"))


def merged_caption(e_cap, c_cap):
    e = strip_comment_lines(e_cap).strip()
    c = strip_comment_lines(c_cap).strip()
    if not c or e == c:
        return e
    return "%s\\newline{} \\texorpdfstring{\\zhstyle}{}%s" % (e, c)


def caption_parts(line):
    s = line.strip()
    m = re.match(r"^(\\caption)(\[(?:[^\]]|\][^\{])*\])?\{(.*)\}$", s, re.S)
    if not m:
        return None
    return m.group(2) or "", m.group(3)


def merge_env_caption(elines, clines):
    """Merge the float's own \\caption(s), position by position.  Captions that
    belong to a nested subfigure/subtable are labels of a half-width box: a
    two-line bilingual caption spills out of it, so they are left English."""
    elines = fold_multiline_captions(list(elines))
    clines = fold_multiline_captions(list(clines))

    def own_captions(lines):
        out, depth = [], 0
        for k, l in enumerate(lines):
            s = l.strip()
            if re.match(r"\\begin\{(subfigure|subtable)\}", s):
                depth += 1
            elif re.match(r"\\end\{(subfigure|subtable)\}", s):
                depth = max(0, depth - 1)
            elif depth == 0 and s.startswith("\\caption"):
                out.append(k)
        return out

    idx_e = own_captions(elines)
    idx_c = own_captions(clines)
    if len(idx_e) != len(idx_c):
        print("NOTE: caption count differs (%d vs %d); merging the last one only"
              % (len(idx_e), len(idx_c)))
        pairs = [(idx_e[-1], idx_c[-1])] if idx_e and idx_c else []
    else:
        pairs = list(zip(idx_e, idx_c))
    for ke, kc in pairs:
        ep, cp = caption_parts(elines[ke]), caption_parts(clines[kc])
        if ep is None or cp is None:
            continue
        elines[ke] = "\\caption%s{%s}" % (ep[0], merged_caption(ep[1], cp[1]))
    return elines


def item_chunks(lines):
    """Split a list body into one chunk per \\item (continuation lines kept)."""
    chunks, cur = [], None
    for l in lines[1:-1]:
        if l.strip().startswith("\\item"):
            if cur is not None:
                chunks.append(cur)
            cur = [l]
        elif cur is not None:
            cur.append(l)
    if cur is not None:
        chunks.append(cur)
    return chunks


# --------------------------------------------------------------- normalise
def normalise(text):
    t = text
    # one \input per line so it becomes its own block
    t = re.sub(r"(?m)^(\s*)\\(input|include)\{", r"\n\1\\\2{", t)
    # wrapfigure -> figure[t]
    t = re.sub(r"\\begin\{wrapfigure\}(\[[^\]]*\])?\{[^}]*\}\{[^}]*\}",
               r"\\begin{figure}[t]", t)
    t = t.replace("\\end{wrapfigure}", "\\end{figure}")
    # wrap-figure scaffolding that has no meaning inside a float
    t = re.sub(r"(?m)^\s*\\vspace\{-\d+(\.\d+)?\\baselineskip\}\s*$\n?", "", t)
    return t


def preamble_extra(model_name):
    """Bilingual CJK setup injected after the CN preamble.  ``model_name`` (when
    given) defines \\MODEL so hyperref bookmark expansion cannot choke on it."""
    s = r"""% ---- bilingual CJK setup (injected) ----
\definecolor{zhgray}{RGB}{122,122,122}
\makeatletter
\newcommand{\zhstyle}{\color{zhgray}\fontsize{\dimexpr\f@size pt * 9 / 10\relax}{\dimexpr\baselineskip * 9 / 10\relax}\selectfont}
\makeatother
\newenvironment{zh}{\zhstyle}{}
\pdfstringdefDisableCommands{\let\zhstyle\relax \let\newline\relax
  \let\\\relax \let\textcolor\relax"""
    if model_name:
        s += " \def\\MODEL{%s}}" % model_name
    else:
        s += "}"
    s += "\n% ---- end bilingual setup ----"
    return s


def merge_table_cells(elines, clines):
    """For narrow text tables (<= 2 cells per row) keep the English grid but
    put the Chinese wording under it in the same cell.  Wider numeric tables
    would overflow once every cell doubles in height, so they stay English."""
    if any(l.count("&") > 1 for l in elines):
        return elines
    out = list(elines)
    en_rows = [k for k, l in enumerate(elines) if l.count("&") == 1]
    cn_rows = [k for k, l in enumerate(clines) if l.count("&") == 1]
    if len(en_rows) != len(cn_rows):
        print("NOTE: narrow-table row counts differ; cells left English")
        return out
    for ke, kc in zip(en_rows, cn_rows):
        e_cells = elines[ke].rstrip().rstrip("\\").split("&")
        c_cells = clines[kc].rstrip().rstrip("\\").split("&")
        if len(e_cells) != len(c_cells):
            continue
        merged = []
        for e_c, c_c in zip(e_cells, c_cells):
            e_t, c_t = e_c.strip(), c_c.strip()
            if c_t and c_t != e_t and re.search(r"[\u4e00-\u9fff]", c_t):
                merged.append("%s\\par{\\zhstyle %s}" % (e_t, c_t))
            else:
                merged.append(e_t)
        out[ke] = "    " + " & ".join(merged) + " \\\\"
    return out


def build(en_path, cn_path, out_path, model_name="", cn_affiliation="",
          cn_authornote=""):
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

    cn_lines = cn_text.splitlines()
    ti = next(i for i, l in enumerate(cn_lines)
              if re.match(r"\s*\\title\s*\{", l))
    preamble = "\n".join(cn_lines[:ti])
    # the bilingual project lives one level away from the CN sources
    preamble = preamble.replace("Path=fonts/", "Path=../%s/fonts/" %
                                os.path.basename(cn_dir.rstrip("/")))
    # the Chinese-only project localises the float labels; keep English here
    for cmd in ("figurename", "tablename"):
        preamble = re.sub(r"(?m)^\\renewcommand\{\\%s\}\{[^}]*\}\s*\n" % cmd,
                          "", preamble)
    out = [preamble, "", preamble_extra(model_name), "", ""]

    en_title_block = "\n".join(en[0][1])
    first = en_title_block.strip().split("\n")[0].strip()
    e_title, _ = find_command_arg(first, "\\title")
    c_first = "\n".join(cn[0][1]).strip().split("\n")[0].strip()
    c_title, _ = find_command_arg(c_first, "\\title")
    plain = e_title + " / " + c_title
    if model_name:
        plain = plain.replace("\\MODEL", model_name)
    plain = re.sub(r"\\textcolor(\[[^\]]*\])?\{[^}]*\}", "", plain)
    plain = re.sub(r"[{}]|\\\\|\\\\\[[^\]]*\]", "", plain)
    plain = re.sub(r"\s+", " ", plain).strip()

    out.append("\\title{\\texorpdfstring{%s\\\\[4pt]{\\zhstyle %s}}{%s}}"
               % (e_title, c_title, plain))
    rest = en_title_block.split("\n", 1)[1]
    rest = rest.split("\\begin{document}")[0].rstrip()
    if cn_affiliation:
        m = re.search(r"\\affiliation\{[^}]*\}", rest)
        if m:
            seg = m.group(0)
            rest = rest.replace(
                seg, seg[:-1] + "\\\\[2pt]{\\zhstyle " + cn_affiliation + "}}", 1)
    if cn_authornote:
        i = rest.find("\\authornote{")
        if i != -1:
            j = i + len("\\authornote{")
            depth = 1
            while j < len(rest) and depth:
                c = rest[j]
                if c == "{":
                    depth += 1
                elif c == "}":
                    depth -= 1
                j += 1
            if depth == 0:
                rest = (rest[:j - 1] + "\\\\[2pt]{\\zhstyle " + cn_authornote + "}"
                        + rest[j - 1:])
    out.append(rest)
    out += ["", "\\begin{document}", ""]

    pending_cn_head = None
    pairs = list(zip(en[1:], cn[1:]))
    skip = set()
    for idx, (eb, cb) in enumerate(pairs):
        if idx in skip:
            continue
        kind = eb[0]
        if pending_cn_head and kind != "para":
            pcmd, pc_arg = pending_cn_head
            pending_cn_head = None
            out += ["\\begin{zh}", "%s{%s}" % (pcmd, pc_arg), "\\end{zh}", ""]
        if kind in ("maketitle", "begin{document}", "title"):
            if kind == "maketitle":
                out += ["\\maketitle", ""]
            continue
        if kind == "env:abstract":
            eb_body = re.sub(r"\\begin\{abstract\}|\\end\{abstract\}", "",
                             "\n".join(eb[1])).strip()
            cb_body = re.sub(r"\\begin\{abstract\}|\\end\{abstract\}", "",
                             "\n".join(cb[1])).strip()
            out += ["\\begin{abstract}", eb_body, "\\par", "\\begin{zh}",
                    cb_body, "\\end{zh}", "\\end{abstract}", ""]
        elif kind == "sec":
            el, cl = eb[1][0].strip(), cb[1][0].strip()
            done = False
            for cmd in SEC_CMDS:
                if el.startswith(cmd):
                    e_arg, rest_e = find_command_arg(el, cmd)
                    star = "*" if el[len(cmd):len(cmd) + 1] == "*" else ""
                    c_arg, _ = find_command_arg(cl, cmd)
                    if cmd in ("\\paragraph", "\\subparagraph"):
                        out.append("%s%s{%s}%s" % (cmd, star, e_arg, rest_e))
                        pending_cn_head = (cmd, c_arg)
                    elif e_arg == c_arg:
                        out += ["%s%s{%s}%s" % (cmd, star, e_arg, rest_e), ""]
                    else:
                        out += ["%s%s{%s\\\\ \\texorpdfstring{\\zhstyle}{}%s}%s"
                                % (cmd, star, e_arg, c_arg, rest_e), ""]
                    done = True
                    break
            if not done:
                sys.exit("unparsed heading: " + el[:80])
            if cmd in ("\\section", "\\subsection", "\\subsubsection", "\\part"):
                out.append("")
        elif kind == "para":
            et, ct = "\n".join(eb[1]), "\n".join(cb[1])
            if et.strip() == "\\maketitle":
                out += ["\\maketitle", ""]
                continue
            if pending_cn_head:
                pcmd, pc_arg = pending_cn_head
                pending_cn_head = None
                ct = "%s{%s}\n%s" % (pcmd, pc_arg, ct.lstrip())
            # display maths right after the English paragraph belongs to it:
            # emit it before the Chinese copy so the English flow stays intact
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
            else:
                out += [et.rstrip(), ""]
            out += maths
            if maths:
                out.append("")
            if et.strip() != ct.strip():
                out += ["\\begin{zh}",
                        re.sub(r"\\label\{[^}]*\}", "", ct).rstrip(),
                        "\\end{zh}", ""]
        elif kind.startswith("env:"):
            env = kind[4:]
            if env in LIST_ENVS:
                ech, cch = item_chunks(eb[1]), item_chunks(cb[1])
                if len(ech) != len(cch):
                    sys.exit("%s item counts differ (%d vs %d)"
                             % (env, len(ech), len(cch)))
                out.append("\\begin{%s}" % env)
                for e_i, c_i in zip(ech, cch):
                    e_body = "\n".join(e_i).rstrip()
                    c_body = "\n".join(c_i).rstrip()
                    if not e_body.lstrip().startswith("\\item") or \
                            not c_body.lstrip().startswith("\\item"):
                        sys.exit("list chunk without \\item in %s" % env)
                    e_text = e_body.lstrip()[len("\\item"):].strip()
                    c_text = c_body.lstrip()[len("\\item"):].strip()
                    out.append("  \\item %s" % e_text)
                    out.append("  \\item \\begin{zh}%s\\end{zh}" % c_text)
                out += ["\\end{%s}" % env, ""]
            elif env in MATH_ENVS:
                out += ["\n".join(eb[1]), ""]
            elif env in CAP_ENVS:
                # Table bodies stay English: a bilingual cell doubles the row
                # height, the float then exceeds \topfraction and LaTeX can no
                # longer place it as [t], so it drifts to the very end of the
                # document.  Captions are bilingual; the Chinese-only edition
                # carries the fully translated tables.
                out += ["\n".join(merge_env_caption(eb[1], cb[1])), ""]
            elif env.endswith("box"):
                lines = list(eb[1])
                # the Chinese side already carries "EN | 中文" in the title
                c_first_line = cb[1][0].strip()
                if c_first_line.startswith("\\begin{%s}" % env):
                    lines[0] = c_first_line
                out += ["\n".join(lines), ""]
            else:
                print("NOTE: env %r kept English-side only" % env)
                out += ["\n".join(eb[1]), ""]
        else:
            sys.exit("unhandled block kind: " + kind)

    if pending_cn_head:
        pcmd, pc_arg = pending_cn_head
        out += ["\\begin{zh}", "%s{%s}" % (pcmd, pc_arg), "\\end{zh}", ""]

    text = "\n".join(out) + "\n"
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(text)
    print("written", out_path)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("en_main")
    ap.add_argument("cn_main")
    ap.add_argument("--out", default="main.tex")
    ap.add_argument("--model-name", default="",
                    help="论文模型宏 \\MODEL 的取值（进 PDF 书签纯文本，不设则原样保留）")
    ap.add_argument("--cn-affiliation", default="",
                    help="追加到 \\affiliation 的中文机构行")
    ap.add_argument("--cn-authornote", default="",
                    help="追加到 \\authornote 的中文作者注")
    a = ap.parse_args()
    build(a.en_main, a.cn_main, a.out, model_name=a.model_name,
          cn_affiliation=a.cn_affiliation, cn_authornote=a.cn_authornote)
