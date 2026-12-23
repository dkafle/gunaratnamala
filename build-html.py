#!/usr/bin/env python3
"""Build an HTML edition of the book from the same .tex sources as the PDF.

    python3 build-html.py            ->  html/gunaratnamala.html

Reads gunaratnamala.tex (and the chapter files it \\input's) and writes a
single HTML page, plus the fonts and images it needs, into html/.

Only the LaTeX used in this book is understood: \\part, \\chapter(*),
\\section, \\addcontentsline, \\tableofcontents, the padya environment with
\\\\ and \\padyanum, center/flushright, \\href, \\includegraphics, \\zwj/\\zwnj,
\\nepalidummy, \\dotdate\\today, and the title-page commands. Any other
command is dropped with a warning: add it to this script when you start
using it.
"""

import datetime
import html
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MAIN = ROOT / "gunaratnamala.tex"
OUT_DIR = ROOT / "html"
OUT = OUT_DIR / "gunaratnamala.html"
FONTS = ["VesperLibre-Regular.ttf", "VesperLibre-Medium.ttf", "VesperLibre-Bold.ttf"]

DRAFT = "--draft" in sys.argv[1:]
warnings = set()

DEVANAGARI_DIGITS = str.maketrans("0123456789", "०१२३४५६७८९")


def nep(n):
    return str(n).translate(DEVANAGARI_DIGITS)


# ---------------------------------------------------------------------------
# Source preparation
# ---------------------------------------------------------------------------

def strip_comments(text):
    """Remove % comments (not \\%), like TeX: the newline goes too."""
    return re.sub(r"(?<!\\)%[^\n]*\n?[ \t]*", "", text)


def matching_brace(s, i):
    """s[i] == '{': return index of the matching '}'."""
    depth = 0
    for j in range(i, len(s)):
        if s[j] == "\\":
            continue
        if s[j] == "{" and (j == 0 or s[j - 1] != "\\"):
            depth += 1
        elif s[j] == "}" and s[j - 1] != "\\":
            depth -= 1
            if depth == 0:
                return j
    raise ValueError("unbalanced braces")


def expand_inputs(text, base):
    def repl(m):
        name = m.group(1).strip()
        path = base / name
        if path.suffix != ".tex":
            path = path.with_name(path.name + ".tex")
        return "\n" + expand_inputs(strip_comments(path.read_text(encoding="utf-8")), base) + "\n"
    return re.sub(r"\\input\{([^}]*)\}", repl, text)


def user_macros(preamble):
    """\\newcommand{\\name}{body} definitions without arguments."""
    macros = {}
    for m in re.finditer(r"\\newcommand\{\\([A-Za-z]+)\}\{", preamble):
        start = m.end() - 1
        macros[m.group(1)] = preamble[start + 1:matching_brace(preamble, start)]
    return macros


def load_body():
    src = strip_comments(MAIN.read_text(encoding="utf-8"))
    preamble, body = src.split("\\begin{document}", 1)
    body = body.split("\\end{document}", 1)[0]
    body = expand_inputs(body, ROOT)
    for name, definition in user_macros(preamble).items():
        body = re.sub(r"\\" + name + r"(?![A-Za-z])", lambda _: definition, body)
    # \ifdefined\draft A \else B \fi
    body = re.sub(r"\\ifdefined\\draft(.*?)\\else(.*?)\\fi",
                  lambda m: m.group(1) if DRAFT else m.group(2), body, flags=re.S)
    return body


# ---------------------------------------------------------------------------
# Parser: text -> tree of nodes
#   ("text", str) ("par",) ("br",) ("cmd", name, star, opts, args)
#   ("group", nodes) ("env", name, nodes)
# ---------------------------------------------------------------------------

# command: (optional args, mandatory args)
ARITY = {
    "part": (0, 1), "chapter": (0, 1), "section": (0, 1), "subsection": (0, 1),
    "addcontentsline": (0, 3), "href": (0, 2), "includegraphics": (1, 1),
    "vspace": (0, 1), "hspace": (0, 1), "thispagestyle": (0, 1),
    "pagestyle": (0, 1), "newlength": (0, 1), "settowidth": (0, 2),
    "makebox": (2, 1), "fontsize": (0, 2), "color": (0, 1), "padyanum": (0, 1),
    "hypersetup": (0, 1), "stretch": (0, 1), "keyterm": (1, 1), "emph": (0, 1),
    "textbf": (0, 1), "draftnote": (0, 1), "label": (0, 1),
}


class Parser:
    def __init__(self, s):
        self.s = s
        self.i = 0

    def skip_spaces_after_word(self):
        s = self.s
        while self.i < len(s) and s[self.i] in " \t":
            self.i += 1
        if self.i < len(s) and s[self.i] == "\n":
            j = self.i + 1
            while j < len(s) and s[j] in " \t":
                j += 1
            if j < len(s) and s[j] != "\n":   # a single newline is a space
                self.i = j

    def read_balanced(self, open_ch, close_ch):
        s = self.s
        assert s[self.i] == open_ch
        depth, start = 0, self.i
        while self.i < len(s):
            c = s[self.i]
            if c == "\\":
                self.i += 2
                continue
            if c == open_ch:
                depth += 1
            elif c == close_ch:
                depth -= 1
                if depth == 0:
                    self.i += 1
                    return s[start + 1:self.i - 1]
            self.i += 1
        raise ValueError(f"unbalanced {open_ch}{close_ch}")

    def peek_nonspace(self):
        j = self.i
        while j < len(self.s) and self.s[j] in " \t\n":
            j += 1
        return j

    def parse(self, end_env=None, in_group=False):
        s, nodes, buf = self.s, [], []

        def flush():
            if buf:
                text = "".join(buf)
                parts = re.split(r"\n[ \t]*\n\s*", text)
                for k, part in enumerate(parts):
                    if k:
                        nodes.append(("par",))
                    if part:
                        nodes.append(("text", part))
                buf.clear()

        while self.i < len(s):
            c = s[self.i]
            if c == "\\":
                flush()
                self.i += 1
                if self.i < len(s) and not s[self.i].isalpha():
                    ch = s[self.i]
                    self.i += 1
                    if ch == "\\":                        # \\ , \\*, \\[len]
                        if self.i < len(s) and s[self.i] == "*":
                            self.i += 1
                        if self.i < len(s) and s[self.i] == "[":
                            self.read_balanced("[", "]")
                        nodes.append(("br",))
                    elif ch in " ,;":
                        buf.append(" ")
                    else:
                        buf.append(ch)                    # \% \& \{ ...
                    continue
                m = re.match(r"[A-Za-z@]+", s[self.i:])
                name = m.group(0)
                self.i += len(name)
                star = False
                if self.i < len(s) and s[self.i] == "*":
                    star, self.i = True, self.i + 1
                if name == "begin":
                    env = self.read_balanced("{", "}")
                    nodes.append(("env", env, self.parse(end_env=env)))
                    continue
                if name == "end":
                    self.read_balanced("{", "}")
                    return nodes
                n_opt, n_arg = ARITY.get(name, (0, 0))
                opts, args = [], []
                for _ in range(n_opt):
                    if self.i < len(s) and s[self.i] == "[":
                        opts.append(self.read_balanced("[", "]"))
                for _ in range(n_arg):
                    self.i = self.peek_nonspace()
                    if self.i < len(s) and s[self.i] == "{":
                        args.append(self.read_balanced("{", "}"))
                    else:                                   # single token arg
                        args.append(s[self.i])
                        self.i += 1
                    # optional args may sit between mandatory ones (makebox)
                    while name == "makebox" and self.i < len(s) and s[self.i] == "[":
                        opts.append(self.read_balanced("[", "]"))
                if not args and not opts:
                    self.skip_spaces_after_word()
                nodes.append(("cmd", name, star, opts, args))
            elif c == "{":
                flush()
                self.i += 1
                nodes.append(("group", self.parse(in_group=True)))
            elif c == "}":
                flush()
                self.i += 1
                return nodes
            elif c == "~":
                buf.append("\u00a0")
                self.i += 1
            else:
                buf.append(c)
                self.i += 1
        flush()
        return nodes


def parse(s):
    return Parser(s).parse()


# ---------------------------------------------------------------------------
# Renderer: nodes -> list of items
#   ("inline", html) ("par",) ("br",) ("block", html) ("stretch", n)
#   ("hfill",) ("page",) ("num", html)
# ---------------------------------------------------------------------------

class Book:
    def __init__(self):
        self.part = 0
        self.chapter = 0
        self.section = 0
        self.front = 0
        self.toc = []              # (level, number, title, anchor)
        self.last_anchor = None
        self.main_matter = False


DECLARATIONS = {
    "hdfamily": "hd", "Huge": "huge", "huge": "huge", "LARGE": "large",
    "Large": "large", "large": "large", "footnotesize": "small",
    "small": "small", "scriptsize": "small", "bfseries": "bold",
}
IGNORED = {
    "thispagestyle", "pagestyle", "newlength", "settowidth", "noindent",
    "selectfont", "hypersetup", "checknbdrafts", "dotdate", "centering",
    "clearpage", "cleardoublepage", "label", "relax", "hspace", "frontmatter",
}


def render(nodes, book):
    items = []
    k = 0
    while k < len(nodes):
        node = nodes[k]
        kind = node[0]
        if kind == "text":
            t = re.sub(r"\s+", " ", node[1])
            items.append(("inline", html.escape(t, quote=False)))
        elif kind in ("par", "br"):
            items.append(node)
        elif kind == "group":
            items.extend(render_group(node[1], book))
        elif kind == "env":
            items.extend(render_env(node[1], node[2], book))
        elif kind == "cmd":
            _, name, star, opts, args = node
            if name in DECLARATIONS or name in ("fontsize", "color"):
                # a declaration: applies to the rest of this list
                items.extend(render_group(nodes[k:], book))
                break
            items.extend(render_cmd(name, star, opts, args, book))
        k += 1
    return items


def inline_html(items):
    out = []
    for it in items:
        if it[0] in ("inline", "num"):
            out.append(it[1])
        elif it[0] == "br":
            out.append("<br>")
        elif it[0] == "par":
            out.append(" ")
        elif it[0] == "block":
            out.append(it[1])
    return "".join(out).strip()


def render_group(nodes, book):
    classes, style = [], []
    rest = list(nodes)
    while rest and rest[0][0] in ("cmd", "text"):
        node = rest[0]
        if node[0] == "text" and not node[1].strip():
            rest.pop(0)
            continue
        if node[0] != "cmd":
            break
        name, args = node[1], node[4]
        if name in DECLARATIONS:
            classes.append(DECLARATIONS[name])
        elif name == "fontsize":
            size = float(re.sub(r"[a-z]+", "", args[0]))
            style.append(f"font-size:{size / 11:.2f}em")
        elif name == "color":
            classes.append("accent" if args[0] == "accent" else "")
            if args[0] != "accent":
                style.append(f"color:{args[0]}")
        elif name == "selectfont":
            pass
        else:
            break
        rest.pop(0)
    inner = render(rest, book)
    if not classes and not style:
        return inner
    has_blocks = any(it[0] in ("block", "par", "stretch") for it in inner)
    attrs = ""
    if classes:
        attrs += f' class="{" ".join(c for c in classes if c)}"'
    if style:
        attrs += f' style="{";".join(style)}"'
    if has_blocks:
        return [("block", f"<div{attrs}>{assemble(inner)}</div>")]
    return [("inline", f"<span{attrs}>{inline_html(inner)}</span>")]


def heading_anchor(prefix, *nums):
    return prefix + "-" + "-".join(str(n) for n in nums)


def render_cmd(name, star, opts, args, book):
    if name == "part":
        book.part += 1
        anchor = heading_anchor("part", book.part)
        title = inline_html(render(parse(args[0]), book))
        book.toc.append((0, nep(book.part), title, anchor))
        return [("block",
                 f'<section class="part" id="{anchor}">'
                 f'<div class="part-label">भाग {nep(book.part)}</div>'
                 f'<h1 class="part-title">{title}</h1></section>')]
    if name == "chapter":
        title = inline_html(render(parse(args[0]), book))
        if star:
            book.front += 1
            anchor = heading_anchor("front", book.front)
            label = '<div class="chapter-label">&nbsp;</div>'
            book.last_anchor = anchor
        else:
            book.chapter += 1
            book.section = 0
            anchor = heading_anchor("ch", book.chapter)
            label = f'<div class="chapter-label">अध्याय {nep(book.chapter)}</div>'
            book.toc.append((1, nep(book.chapter), title, anchor))
        return [("block",
                 f'<header class="chapter" id="{anchor}">{label}'
                 f'<h2 class="chapter-title">{title}</h2></header>')]
    if name == "section":
        title = inline_html(render(parse(args[0]), book))
        if star:
            return [("block", f'<h3 class="section">{title}</h3>')]
        book.section += 1
        num = f"{nep(book.chapter)}.{nep(book.section)}"
        anchor = heading_anchor("sec", book.chapter, book.section)
        book.toc.append((2, num, title, anchor))
        return [("block",
                 f'<h3 class="section" id="{anchor}"><span class="secnum">{num}</span>'
                 f"{title}</h3>")]
    if name == "addcontentsline":
        if args[0] == "toc" and book.last_anchor:
            title = inline_html(render(parse(args[2]), book))
            book.toc.append((1, "", title, book.last_anchor))
        return []
    if name == "tableofcontents":
        return [("block", "<!--TOC-->")]
    if name == "newpage":
        return [("page",)]
    if name == "mainmatter":
        book.main_matter = True
        return []
    if name == "vspace":
        m = re.fullmatch(r"\s*\\stretch\{([\d.]+)\}\s*", args[0])
        return [("stretch", float(m.group(1)))] if m else []
    if name == "hfill":
        return [("hfill",)]
    if name == "par":
        return [("par",)]
    if name == "textbullet":
        return [("inline", "•")]
    if name == "zwj":
        return [("inline", "\u200d")]
    if name == "zwnj":
        return [("inline", "\u200c")]
    if name == "today":
        d = datetime.date.today()
        return [("inline", nep(f"{d.year}.{d.month:02d}.{d.day:02d}"))]
    if name == "href":
        text = inline_html(render(parse(args[1]), book))
        return [("inline", f'<a href="{html.escape(args[0])}">{text}</a>')]
    if name == "includegraphics":
        src = args[0].strip()
        copy_asset(src)
        return [("block", f'<img class="figure" src="{html.escape(src)}" alt="">')]
    if name == "makebox":
        inner = render(parse(args[0]), book)
        if any(it[0] == "hfill" for it in inner):
            cells, cur = [], []
            for it in inner:
                if it[0] == "hfill":
                    cells.append(cur)
                    cur = []
                else:
                    cur.append(it)
            cells.append(cur)
            spans = "".join(f"<span>{inline_html(c)}</span>" for c in cells if inline_html(c))
            return [("block", f'<div class="spread">{spans}</div>')]
        return inner
    if name == "padyanum":
        return [("num", inline_html(render(parse(args[0]), book)))]
    if name in ("emph", "keyterm", "textbf"):
        return [("inline", f'<span class="hd">{inline_html(render(parse(args[-1]), book))}</span>')]
    if name == "draftnote":
        return [("inline", f'<span class="draft">[{html.escape(args[0])}]</span>')] if DRAFT else []
    if name in IGNORED or name == "stretch":
        return []
    warnings.add(name)
    return []


def render_env(name, nodes, book):
    items = render(nodes, book)
    if name == "padya":
        return [("block", assemble_padya(items))]
    if name == "center":
        return [("block", f'<div class="center">{assemble(items)}</div>')]
    if name == "flushright":
        return [("block", f'<div class="right">{assemble(items)}</div>')]
    warnings.add("env:" + name)
    return items


# ---------------------------------------------------------------------------
# Assembling items into HTML blocks
# ---------------------------------------------------------------------------

def assemble(items):
    out, para = [], []

    def flush():
        while para and para[-1][0] == "br":
            para.pop()
        text = inline_html(para)
        if text:
            out.append(f"<p>{text}</p>")
        para.clear()

    for it in items:
        kind = it[0]
        if kind in ("inline", "br", "num"):
            if kind == "br" and not para:
                continue
            para.append(it)
        elif kind == "par":
            flush()
        elif kind == "block":
            flush()
            out.append(it[1])
        elif kind == "stretch":
            flush()
            out.append(f'<div class="stretch" style="flex-grow:{it[1]:g}"></div>')
    flush()
    return "\n".join(out)


def assemble_padya(items):
    """Stanzas are split by blank lines (and headings); lines by \\\\."""
    out, stanza, line = [], [], []

    def end_line():
        if any(it[0] in ("inline", "num") and it[1].strip() for it in line):
            stanza.append(list(line))
        line.clear()

    def end_stanza():
        end_line()
        if stanza:
            rows = []
            for ln in stanza:
                text = inline_html([it for it in ln if it[0] == "inline"])
                nums = [it[1] for it in ln if it[0] == "num"]
                if nums:
                    rows.append(f'<div class="line numbered"><span class="text">{text}</span>'
                                f'<span class="num">{"".join(nums)}</span></div>')
                else:
                    rows.append(f'<div class="line"><span class="text">{text}</span></div>')
            out.append('<div class="stanza">' + "".join(rows) + "</div>")
        stanza.clear()

    for it in items:
        kind = it[0]
        if kind in ("inline", "num"):
            line.append(it)
        elif kind == "br":
            end_line()
        elif kind == "par":
            end_stanza()
        elif kind == "block":
            end_stanza()
            out.append(it[1])
    end_stanza()
    return '<div class="padya">' + "\n".join(out) + "</div>"


# ---------------------------------------------------------------------------
# Page
# ---------------------------------------------------------------------------

def copy_asset(name):
    src = ROOT / name
    if src.exists():
        OUT_DIR.mkdir(exist_ok=True)
        shutil.copy2(src, OUT_DIR / src.name)
    else:
        warnings.add("missing file: " + name)


def toc_html(book):
    rows = []
    for level, num, title, anchor in book.toc:
        num_html = f'<span class="tocnum">{num}</span>' if num else ""
        cls = ["toc-part", "toc-chapter", "toc-section"][level]
        prefix = "भाग " if level == 0 else ""
        rows.append(f'<li class="{cls}"><a href="#{anchor}">{prefix}{num_html}{title}</a></li>')
    return ('<nav class="toc"><h2 class="chapter-title">विषयसूची</h2><ul>'
            + "".join(rows) + "</ul></nav>")


CSS = """
@font-face { font-family: "Vesper Libre"; src: url("fonts/VesperLibre-Regular.ttf"); font-weight: 400; }
@font-face { font-family: "Vesper Libre"; src: url("fonts/VesperLibre-Medium.ttf"); font-weight: 500; }
@font-face { font-family: "Vesper Libre"; src: url("fonts/VesperLibre-Bold.ttf"); font-weight: 700; }
:root { --accent: #5C3317; }
* { box-sizing: border-box; }
html { font-size: clamp(14px, 3.9vw, 18px); }   /* ~16px on a phone: verse lines fit like the PDF */
body { margin: 0; background: #faf8f5; color: #1a1a1a;
       font-family: "Vesper Libre", serif; line-height: 1.6; }
main { max-width: 34rem; margin: 0 auto; padding: 0 .9rem 4rem; background: #fff;
       box-shadow: 0 0 1.5rem rgba(0,0,0,.06); }
a { color: var(--accent); }
p { margin: 0 0 .7em; }
.page { padding: 2.5rem 0; border-bottom: 1px solid #eee; }
.page.cover { min-height: 100vh; min-height: 100svh; display: flex; flex-direction: column;
              padding: 2rem 0; }
.cover .center { flex: 1; display: flex; flex-direction: column; }
.center { text-align: center; }
.right { text-align: right; }
.stretch { flex-basis: 1.5rem; }
.spread { display: flex; justify-content: space-between; gap: .5em; margin-top: .3em; }
.figure { display: block; max-width: 100%; height: 40vh; margin: 0 auto; object-fit: contain; }
.hd { font-weight: 500; }
.bold { font-weight: 700; }
.huge { font-size: 2.2em; line-height: 1.3; }
.large { font-size: 1.4em; }
.small { font-size: .8em; }
.accent { color: var(--accent); }
.draft { color: red; }
.part { text-align: center; padding: 4rem 0 3rem; }
.part-label { color: var(--accent); }
.part-title { color: var(--accent); font-weight: 500; font-size: 2.2rem; margin: .3em 0 0; }
.chapter { margin-top: 3rem; }
.chapter-label { color: var(--accent); font-size: .9rem; }
.chapter-title { color: var(--accent); font-weight: 500; font-size: 1.7rem; margin: .1em 0 .8em;
                 padding-bottom: .25em; border-bottom: 1.5px solid var(--accent); }
.section { font-weight: 700; font-size: 1.1rem; margin: 1.6em 0 .5em; }
.secnum { margin-right: .8em; }
.padya { margin: 1em 0; }
.stanza { margin-bottom: 1.1em; }
.line { padding-left: 1.5em; text-indent: -1.5em; }
.line.numbered { display: flex; align-items: baseline; gap: .75em; }
.line.numbered .text { flex: 1; }
.num { white-space: nowrap; text-indent: 0; }
.toc ul { list-style: none; padding: 0; margin: 0; }
.toc li { margin: .35em 0; }
.toc a { text-decoration: none; }
.toc-part { margin-top: 1em !important; font-weight: 700; }
.toc-chapter { font-weight: 700; }
.toc-section { padding-left: 2.2em; font-size: .92em; }
.tocnum { display: inline-block; min-width: 2.2em; }
.toc-part .tocnum { min-width: 0; margin-right: .8em; }
"""


def main():
    body = load_body()
    book = Book()
    items = render(parse(body), book)

    # split into pages at \newpage
    pages, cur = [], []
    for it in items:
        if it[0] == "page":
            pages.append(cur)
            cur = []
        else:
            cur.append(it)
    pages.append(cur)

    sections = []
    for n, page in enumerate(pages):
        content = assemble(page)
        if not content.strip():
            continue
        cls = "page cover" if n == 0 else "page"
        sections.append(f'<section class="{cls}">\n{content}\n</section>')
    doc = "\n".join(sections).replace("<!--TOC-->", toc_html(book))

    title_m = re.search(r"pdftitle=\{([^}]*)\}", MAIN.read_text(encoding="utf-8"))
    title = title_m.group(1) if title_m else MAIN.stem

    OUT_DIR.mkdir(exist_ok=True)
    (OUT_DIR / "fonts").mkdir(exist_ok=True)
    for f in FONTS:
        src = ROOT / f
        if not src.exists():
            src = Path.home() / ".local/share/fonts" / f
        shutil.copy2(src, OUT_DIR / "fonts" / f)

    OUT.write_text(
        "<!DOCTYPE html>\n<html lang=\"ne\">\n<head>\n<meta charset=\"utf-8\">\n"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
        f"<title>{html.escape(title)}</title>\n<style>{CSS}</style>\n</head>\n"
        f"<body>\n<main>\n{doc}\n</main>\n</body>\n</html>\n",
        encoding="utf-8")

    print(f"wrote {OUT.relative_to(ROOT)}")
    for w in sorted(warnings):
        print(f"warning: not converted: \\{w}" if not w.startswith(("env:", "missing")) else f"warning: {w}",
              file=sys.stderr)


if __name__ == "__main__":
    main()
