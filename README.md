# गुण-रत्नमाला

A Nepali book by पण्डित श्री जगन्नाथ उपाध्याय गुरागाञी (third edition, सम्वत् २००८), typeset for reading on a phone. The same source produces:

- **PDF**: a 170 mm × 95 mm page, built with XeLaTeX and the memoir class.
- **HTML**: one responsive page, built by a small Python script.

## Files

| Path | What it is |
|---|---|
| `gunaratnamala.tex` | Main file: cover page, contents, भूमिका, parts and chapters, licence page |
| `layout.tex` | All styling: page size, fonts, colours, headings, page numbering, the `padya` verse environment and the macros |
| `chapters/ch-NN-*.tex` | Chapter text, one file per chapter, pulled in with `\input` |
| `krishna.png` | Cover picture (original colour) |
| `krishna-gray.png` | Grayscale copy, used on the cover |
| `build-html.py` | Converts the LaTeX source to `html/gunaratnamala.html` |
| `html/` | Generated HTML, with fonts and image copied in. Don't edit it by hand |

## Requirements

- TeX Live with XeLaTeX, `latexmk`, memoir and babel (Nepali).
- The **Vesper Libre** font (Regular, Medium and Bold) installed on the system, for example in `~/.local/share/fonts/`. For the HTML, the `.ttf` files are copied into `html/fonts/`.
- Python 3 for the HTML build (standard library only).

## Building

```sh
latexmk -xelatex gunaratnamala.tex     # PDF  -> gunaratnamala.pdf
python3 build-html.py                  # HTML -> html/gunaratnamala.html
python3 build-html.py --draft          # HTML, using the \draft branch of the licence page
latexmk -c                             # remove LaTeX auxiliary files
```

`build-html.py` prints `warning: not converted: \name` for any LaTeX command it doesn't know. Add it to the script before relying on that output.

## Adding a chapter

1. Create `chapters/ch-NN-name.tex` with the text.
2. Add it to `gunaratnamala.tex`, after the right `\part`:
   ```latex
   \chapter{अध्यायको नाम}
   \input{chapters/ch-NN-name.tex}
   ```
3. Rebuild the PDF and the HTML.

## Writing verse

Put verse inside `padya`. End each line with `\\` and leave a blank line between stanzas. Put verse numbers in `\padyanum`, which right-aligns them:

```latex
\begin{padya}
भज गोविन्दं भज गोविन्दं \\
गोविन्दं भज मूढमते \padyanum{।।१।।} \\

अर्को श्लोकको पहिलो पङ्क्ति \\
...
\end{padya}
```

The `padya` environment works like this:

- **Long lines:** a line that is too long is fitted by shrinking only the word spaces, to as little as 50%. The font size never changes.
- **Line too long even then:** the verse number moves to the next line rather than a word wrapping.
- **Page breaks:** a stanza is never split across pages.

Settings at the top of the verse section in `layout.tex`:

| Setting | Default | Controls |
|---|---|---|
| `\padyaindent` | `0pt` | Left indent of verse |
| `\padyaskip` | `1.5ex plus 0.5ex` | Space between stanzas |
| `\padyashrink` | `0.5` | How far word spaces may shrink (0.5 = half) |

## Typing notes

- **Eyelash ra** (र्‍): write `ऱ्`, that is U+0931 followed by the virama, for example `पैऱ्य`. Vesper Libre does not form it from `र्` + ZWJ.
- **ZWJ / ZWNJ:** use `\zwj{}` and `\zwnj{}`. Always add the `{}`.
- **Emphasis:** `\emph{...}` sets text in Vesper Libre Medium. The font has no italics.

## Layout details

- **Colours:** part and chapter titles use the `accent` colour, dark brown `#5C3317`, in Vesper Libre Medium.
- **Page numbers:** front matter is numbered in roman (i, ii, …). The count restarts at १ on the first chapter of Part 1, in Devanagari numerals.
- **Credit:** the layout is based on François Fleuret's "Little Book" template.
