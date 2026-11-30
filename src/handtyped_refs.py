"""Milestone 2 experiment - reference lists typed by hand.

A few publications type their reference list as ordinary text under a
"References" heading, without thebibliography (\\bibitem), amsrefs, a .bib or
a .bbl file:

    \\section*{References}
    [1] Caves, C.M., Fuchs, C.A., and Schack, B. (2002). Quantum probabilities ...
    [2] Hall, B.C. (2013) \\textit{Quantum Theory for Mathematicians.} Springer.

Milestone 2 reads only the structured forms, so such a publication gets no
row in the bibtex table. A scan of the Milestone 1 sources found 81 of them
(0.35% of the publications with a source). This module reads them, as an
experiment run apart from the pipeline. It is not part of the
Milestone 2 pipeline: it is not imported by pipeline_m2.py and it lies outside
reference_parser/, so the code version of Milestone 2 (and the published
tables) do not change.

    found = find_list(text)                 # (heading, list text) or None
    pieces, style = split_entries(found[1])  # [(label, raw text)], how the list was cut
    rows = parse_list(text)                  # bibtex rows (bibtex_converter.convert_one)

How a list is cut into entries, in this order (the first rule that gives at
least two entries that look like references wins):
  1. macro:     a macro defined in the list, \\def\\ref#1#2{...}, used once per entry;
  2. item:      \\item of enumerate / itemize / description / list / lyxlist;
  3. numbered:  labels [1], {[1]}, \\textbf{[1]}, "1." or "1)" whose numbers
                run 1, 2, 3, ... (they may stand on one line);
  4. anchor:    Pandoc's \\hypertarget{ref-key}{} or \\phantomsection\\label{ref-key};
  5. bullet:    entries joined by $\\bullet$ (short astronomy proceedings);
  6. alpha:     [Ati71], [{\\bf BLV}] at the start of a line;
  7. paragraph: blank lines, \\\\, \\par, \\noindent, \\hangindent, \\medskip ...;
  8. separator: one long paragraph cut at ";" or " - ".
An entry "looks like a reference" when it has at least 8 letters and a year
(or "in press", "submitted", "preprint", "arXiv"). Each entry is then read by
the free-text rules Milestone 2 applies to a \\bibitem
(bibtex_converter.parse_free_text).

The experiment itself (run on the Milestone 1 snapshots, matched against the
Semantic Scholar references with the Milestone 3 automatic labelling rules):

    python src/handtyped_refs.py --scan scan.csv --snapshots M1_RANGES_DIR --work WORK
                                 --references M3_WORK/references_clean.parquet --out OUT
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import re
import sys
import tarfile
from collections import Counter, defaultdict
from pathlib import Path

SRC = Path(__file__).resolve().parent
sys.path.insert(0, str(SRC))

from reference_parser.bibtex_converter import convert_one  # noqa: E402
from reference_parser.ref_text import latex_to_text, read_braced, surname_key  # noqa: E402

# ---------------------------------------------------------------------------
# Finding the list
# ---------------------------------------------------------------------------

_WORD = r"(?:references?|bibliography|literature\s+cited|works\s+cited|reference\s+list|referencias|literatur)"
HEADING = re.compile(
    r"\\(?:section|subsection|chapter|paragraph|subsubsection)\*?\s*\{\s*(?:\\[a-zA-Z]+\s*)*\{?\s*"
    + _WORD + r"\s*\}?\s*\}"
    r"|\\(?:textbf|textsc|large|Large|bf|bff|noindent|centerline|begin\{center\})[^\n]{0,40}?\b(?:references|bibliography)\b"
    r"(?:[\s:.]*\})*[\s:.]*\}?",
    re.I)
STRUCTURED = re.compile(r"\\bibitem(?![A-Za-z@])|\\bib\*?\s*\{|\\harvarditem|\\begin\s*\{thebibliography\}")
BEGIN_DOCUMENT = re.compile(r"\\begin\s*\{document\}")
# what ends the list: the end of the document, an appendix or the next heading
LIST_END = re.compile(r"\\end\s*\{document\}|\\appendix(?![A-Za-z])|\\begin\s*\{(?:appendix|appendices)\}"
                      r"|\\(?:part|chapter|section|subsection|subsubsection)\*?\s*[\[{]")
YEAR = re.compile(r"(?<!\d)(?:1[5-9]\d\d|20\d\d)(?!\d)|\bin press\b|\bsubmitted\b|\bpreprint\b|\barxiv\b", re.I)


def find_list(text: str) -> tuple[str, str] | None:
    """(heading, text of the list) of the last References-like heading of the
    document body; None when there is none. A heading written inside a
    \\newenvironment of the preamble (\\begin{References}...) gives the
    content of that environment in the body."""
    begin = BEGIN_DOCUMENT.search(text)
    body = text[begin.end():] if begin else text
    last = None
    for m in HEADING.finditer(body):
        last = m
    if last is None:
        env = _references_environment(text[:begin.start()] if begin else "")
        if env:
            m = re.search(r"\\begin\s*\{" + re.escape(env) + r"\}(.*?)\\end\s*\{" + re.escape(env) + r"\}", body, re.S)
            if m:
                return f"\\begin{{{env}}}", m.group(1)
        return None
    rest = body[last.end():]
    end = LIST_END.search(rest)
    return last.group(0).strip(), rest[:end.start()] if end else rest


def _references_environment(preamble: str) -> str | None:
    """Name of an environment defined in the preamble that prints a References heading."""
    for m in re.finditer(r"\\newenvironment\s*\{([A-Za-z]+)\}", preamble):
        if re.search(_WORD, preamble[m.end():m.end() + 200], re.I):
            return m.group(1)
    return None


def is_handtyped(text: str, bib_files: dict | None = None, bbl_files: list | None = None) -> bool:
    """No structured reference source: no .bib, no .bbl, no \\bibitem / amsrefs."""
    return not bib_files and not bbl_files and not STRUCTURED.search(text)


# ---------------------------------------------------------------------------
# Cutting the list into entries
# ---------------------------------------------------------------------------

# environments around the list: \begin{name} and its arguments are dropped
_ENV_ARGS = {"list": 2, "lyxlist": 1, "CSLReferences": 2, "multicols": 1, "thebibliography": 1}
_LAYOUT = re.compile(
    r"\\(?:hangindent|hangafter|parindent|parskip|baselineskip|leftskip|itemsep|labelsep)\s*=?\s*-?[\d.]+\s*[a-z]*"
    r"|\\(?:vskip|hskip)\s*-?[\d.]+\s*[a-z]+(?:\s*plus\s*[\d.]+\s*[a-z]+)?"
    r"|\\(?:vspace|hspace)\*?\s*\{[^{}]*\}"
    r"|\\setlength\s*\{[^{}]*\}\s*\{[^{}]*\}|\\addtolength\s*\{[^{}]*\}\s*\{[^{}]*\}"
    r"|\\addcontentsline\s*\{[^{}]*\}\s*\{[^{}]*\}\s*\{[^{}]*\}"
    r"|\\label\s*\{[^{}]*\}\s*(?:\{\s*\})?"
    r"|\\(?:protect|phantomsection|leavevmode|raggedright|centering|small|footnotesize|scriptsize|normalsize"
    r"|begingroup|endgroup|makeatletter|makeatother|sloppy|frenchspacing|indent|newpage|clearpage|cleardoublepage"
    r"|pagebreak|vfill|hfill|normalsize|onecolumn|twocolumn)(?![A-Za-z])"
    r"|\\vadjust\s*pre\s*\{\\hypertarget\s*\{[^{}]*\}\s*\{\s*\}\}"
    r"|\\def\\labelenumi\s*\{[^{}]*\}")
# what separates two paragraphs of a list
_BREAK = re.compile(r"\n[ \t]*\n|\\\\(?:\[[^\]]*\])?|\\par(?![A-Za-z])|\\noindent(?![A-Za-z])"
                    r"|\\(?:medskip|smallskip|bigskip|newline|mp|sp)(?![A-Za-z])|\\end\s*\{[A-Za-z*]+\}")
_NUMBERED = re.compile(
    r"(?:^|(?<=[\n;,.}]))[ \t~]*(?:\\textbf\s*\{|\{\\bf\s*|\{)?\s*\[(\d{1,3})\]\s*\}?[\s.~:]*"
    r"|(?:^|(?<=\n))[ \t]*(\d{1,3})[.)](?=\s)\s*", re.M)
_INLINE_NUMBERED = re.compile(r"(?:\\textbf\s*\{|\{\\bf\s*|\{)?\[(\d{1,3})\]\}?[\s.~:]*")
_ALPHA = re.compile(r"(?:^|(?<=\n))[ \t]*\[\s*(?:\{\\bf\s*)?([A-Za-z][^\[\]\n]{0,18}?)(?:\\/)?\s*\}?\s*\][\s,.~]*", re.M)
_ANCHOR = re.compile(r"\\hypertarget\s*\{(ref-[^{}]+)\}\s*\{\s*\}|\\label\s*\{(ref-[^{}]+)\}\s*(?:\{\s*\})?")
_BULLET = re.compile(r"\$\s*\\bullet\s*\$|\\textbullet(?![A-Za-z])")


def _drop_environments(body: str) -> str:
    """\\begin{name}[...]{...} -> paragraph break; \\end{name} is kept (a break)."""
    out, i = [], 0
    for m in re.finditer(r"\\begin\s*\{([A-Za-z*]+)\}", body):
        if m.start() < i:
            continue
        out.append(body[i:m.start()] + "\n\n")
        j = m.end()
        name = m.group(1)
        if body[j:j + 1] == "[":
            close = body.find("]", j)
            j = close + 1 if close >= 0 else j
        for _ in range(_ENV_ARGS.get(name, 0)):
            while j < len(body) and body[j].isspace():
                j += 1
            group = read_braced(body, j)
            if group is None:
                break
            j = group[1]
        i = j
    out.append(body[i:])
    return "".join(out)


def looks_like_reference(raw: str) -> bool:
    return len(re.findall(r"[A-Za-z\u00C0-\u024F]", raw)) >= 8 and bool(YEAR.search(raw))


def _accept(pieces: list[tuple[str | None, str]]) -> bool:
    good = sum(looks_like_reference(p) for _, p in pieces)
    return good >= 2 and good >= 0.6 * len(pieces)


def _cut(body: str, starts: list[tuple[int, int, str | None]]) -> list[tuple[str | None, str]]:
    """Pieces from (start, end of the label, label) positions; text before the first start is dropped."""
    pieces = []
    for k, (start, after, label) in enumerate(starts):
        end = starts[k + 1][0] if k + 1 < len(starts) else len(body)
        pieces.append((label, body[after:end]))
    return pieces


def _by_macro(body: str):
    m = re.search(r"\\def\s*\\([A-Za-z]+)\s*#1\s*#2|\\(?:re)?newcommand\s*\{?\\([A-Za-z]+)\}?\s*\[2\]", body)
    if not m:
        return None
    name = m.group(1) or m.group(2)
    pieces, i = [], m.end()
    call = re.compile(r"\\" + name + r"(?![A-Za-z])\s*")
    while True:
        c = call.search(body, i)
        if not c:
            break
        first = read_braced(body, c.end())
        if first is None:
            i = c.end()
            continue
        j = first[1]
        while j < len(body) and body[j].isspace():
            j += 1
        second = read_braced(body, j)
        if second is None:
            i = first[1]
            continue
        pieces.append((first[0].strip() or None, second[0]))
        i = second[1]
    return pieces


def _by_item(body: str):
    starts = []
    for m in re.finditer(r"\\item(?![A-Za-z])\s*", body):
        label, after = None, m.end()
        if body[after:after + 1] == "[":
            depth, j = 0, after
            while j < len(body):
                depth += {"[": 1, "]": -1}.get(body[j], 0)
                if depth == 0:
                    break
                j += 1
            label, after = body[after + 1:j], j + 1
        starts.append((m.start(), after, label))
    pieces = []
    for label, raw in _cut(body, starts):
        text = (label or "").strip().strip("{}").strip()
        if text and text.endswith(","):  # lyxlist: \item [{Abramsky,}] S., and ... is the first author
            raw, label = text + " " + raw, None
        elif text and re.fullmatch(r"\W*\d+\W*", text):
            label = None
        key = re.search(r"\\label\s*\{([^{}]+)\}", raw)
        pieces.append((key.group(1) if key else (label or None), raw))
    return pieces


def _consecutive(matches: list) -> list:
    """The matches whose numbers run 1, 2, 3, ... (the first is 1; a number may be skipped)."""
    kept, expected = [], 1
    for m in matches:
        n = int(next(g for g in m.groups() if g))
        if expected <= n <= expected + 1:
            kept.append(m)
            expected = n + 1
    return kept


def _by_numbered(body: str):
    body = _breaks(body)
    kept = _consecutive(list(_NUMBERED.finditer(body)))
    if len(kept) < 2:
        kept = _consecutive(list(_INLINE_NUMBERED.finditer(body)))
    return _cut(body, [(m.start(), m.end(), None) for m in kept]) if len(kept) >= 2 else None


def _by_anchor(body: str):
    found = list(_ANCHOR.finditer(body))
    return _cut(body, [(m.start(), m.end(), m.group(1) or m.group(2)) for m in found]) if len(found) >= 2 else None


def _by_bullet(body: str):
    parts = _BULLET.split(_breaks(body))
    return [(None, p) for p in parts] if len(parts) >= 3 else None


def _by_alpha(body: str):
    text = _breaks(body)
    found = list(_ALPHA.finditer(text))
    return _cut(text, [(m.start(), m.end(), m.group(1).strip()) for m in found]) if len(found) >= 2 else None


def _breaks(body: str) -> str:
    return _BREAK.sub("\n\n", _LAYOUT.sub(" ", body))


def _by_paragraph(body: str):
    return [(None, p) for p in re.split(r"\n\s*\n", _breaks(body)) if p.strip()]


def _by_separator(body: str):
    best = None
    for sep in (r";\s*", r"\s+-\s+"):
        pieces = [(None, p) for p in re.split(sep, _breaks(body)) if p.strip()]
        good = sum(looks_like_reference(p) for _, p in pieces)
        if len(pieces) >= 3 and (best is None or good > best[0]):
            best = (good, pieces)
    return best[1] if best else None


STYLES = [("macro", _by_macro), ("item", _by_item), ("numbered", _by_numbered), ("anchor", _by_anchor),
          ("bullet", _by_bullet), ("alpha", _by_alpha), ("paragraph", _by_paragraph), ("separator", _by_separator)]


def split_entries(body: str) -> tuple[list[tuple[str | None, str]], str]:
    """([(label, raw text)], style) of a list typed by hand. The pieces that do
    not look like a reference (a sub-heading, "Bibliography to be completed")
    are dropped; a long last piece is cut where the list visibly ends."""
    body = re.sub(r"\$(?:\\[ ,;!]|\s|~)*\$", " ", body)        # $\ \ \ $ used as an indent
    body = re.sub(r"^[\s:.}]*", "", body)                       # what is left of "\textbf{References:}"
    body = _drop_environments(body)
    tried = []
    for name, rule in STYLES:
        pieces = rule(body)
        if pieces and name == "paragraph" and len(pieces) == 1:
            pieces = None  # one paragraph: let the separators cut it
        if pieces:
            pieces = [(label, clean_raw(raw)) for label, raw in pieces]
            if _accept(pieces):
                return [p for p in pieces if looks_like_reference(p[1])], name
            tried.append((sum(looks_like_reference(p) for _, p in pieces), name, pieces))
    if not tried:
        return [], "none"
    good, name, pieces = max(tried, key=lambda t: t[0])
    return [p for p in pieces if looks_like_reference(p[1])], name


def clean_raw(raw: str) -> str:
    """The text of one entry, ready for parse_free_text: layout commands, anchors
    and a leading number removed, \\hypertarget{key}{text} replaced by its text."""
    raw = re.sub(r"\\nolinkurl\s*\{", r"\\url{", raw)
    raw = re.sub(r"\\hypertarget\s*\{[^{}]*\}\s*\{([^{}]*)\}", r"\1", raw)
    raw = _LAYOUT.sub(" ", raw)
    raw = _BREAK.sub(" ", raw)
    raw = re.sub(r"\\end\s*\{[A-Za-z*]+\}|\\begin\s*\{[A-Za-z*]+\}", " ", raw)
    raw = re.sub(r"^\s*(?:\\textbf\s*\{|\{\\bf\s*|\{)?\s*\[\d{1,3}\]\s*\}?[\s.~:]*", "", raw)
    raw = re.sub(r"^\s*\d{1,3}[.)]\s+", "", raw)
    raw = re.sub(r"^(?:\s|\\[,;! ])+", "", raw)                  # \, left after [Ati71]\,
    raw = re.sub(r"\s+-{2,3}\s+", ". ", raw)                     # "A. Author --- {\it Title} --- Journal"
    raw = re.sub(r"^[\s}]*\}", "", raw)                          # a group closed after the label
    if raw.lstrip().startswith("{") and raw.count("{") > raw.count("}"):
        raw = raw.lstrip()[1:]                                   # the opening brace of {\small ...}
    while raw.count("{") < raw.count("}"):                      # the closing brace of \small{...} or \footnotesize{
        raw = raw[:raw.rfind("}")] + raw[raw.rfind("}") + 1:]
    raw = re.sub(r"[\s;,]*(?:\$\s*\\bullet\s*\$)?[\s;,]*$", "", raw)
    return re.sub(r"\s+", " ", raw).strip()


# "Andrews et al. 2018, ApJL 869, L41", "Corbel \& Fender 2002, ApJL", "Bae et al. (2023)": the short
# form of astronomy proceedings, where the free-text rules find no author (no initials, no title)
_SHORT_FORM = re.compile(
    r"^\s*(?P<a>[A-Z][^\s,;()\d]{1,30}(?:[ -][A-Z][^\s,;()\d]{1,30})?)"
    r"(?:\s*,?\s*(?:et\s*al\.?|\+)|\s*(?:\\&|&|and)\s*(?P<b>[A-Z][^\s,;()\d]{1,30}))?"
    r"\s*,?\s*\(?(?:1[5-9]|20)\d\d[a-z]?\)?\s*[,.;]")


def row_of(entry: dict) -> dict:
    """bibtex_converter.convert_one, plus the first author(s) of the short astronomy form."""
    row = convert_one(entry)
    if not row["authors"]:
        m = _SHORT_FORM.match(latex_to_text(entry["raw"]))
        if m:
            row["authors"] = [n for n in (m.group("a"), m.group("b")) if n]
    return row


def _key(label: str | None, row: dict, raw: str, n: int) -> str:
    """A citation key for an entry that has none: the label the authors gave
    ([Ati71], ref-smith2020), else first author + year as BibTeX tools do
    (cox1958a), else its position. A key made from the content stays the same
    when another version adds or removes an entry above it, so the
    deduplication across versions can join the two rows (a title-less
    "Casey 2016, ApJ, 824, 36" has nothing else to be joined by)."""
    if label and len(label) <= 40 and re.search(r"[A-Za-z]", label):
        return re.sub(r"\s+", "", label)
    surname = surname_key((row.get("authors") or [""])[0])
    letter = re.search(r"(?<!\d)(?:1[5-9]|20)\d\d([a-z])(?![a-z])", raw)
    if surname and row.get("year"):
        return f"{surname}{row['year']}{letter.group(1) if letter else ''}"
    return f"handtyped{n}"


def entries_of(text: str) -> tuple[list[dict], str, str | None]:
    """(entries in the shape of bibitem_parser.parse, style, heading) of one version's text."""
    found = find_list(text)
    if not found:
        return [], "no_heading", None
    pieces, style = split_entries(found[1])
    entries, used = [], Counter()
    for n, (label, raw) in enumerate(pieces, 1):
        entry = {"citation_key": f"handtyped{n}", "source": "bibitem", "entry_type": None, "fields": {},
                 "raw": raw, "label": None, "origin": "handtyped"}
        key = _key(label, row_of(entry), raw, n)
        used[key.lower()] += 1
        entry["citation_key"] = key if used[key.lower()] == 1 else f"{key}_{used[key.lower()]}"
        entries.append(entry)
    return entries, style, found[0]


def parse_list(text: str) -> list[dict]:
    """Rows of the bibtex table (without arxiv_id) for one version's text."""
    return [row_of(e) for e in entries_of(text)[0]]


# ---------------------------------------------------------------------------
# The experiment
# ---------------------------------------------------------------------------

def extract(scan: Path, snapshots: Path, work: Path) -> dict[str, Path]:
    """Corpus folders of the hand-typed publications of the scan, copied out of
    the Milestone 1 snapshot archives (later archives overwrite earlier ones,
    as a restore does). Returns arxiv folder name -> folder."""
    rows = [r for r in csv.DictReader(open(scan, encoding="utf-8-sig")) if r["kind"] == "handwritten"]
    wanted = defaultdict(set)
    for r in rows:
        wanted[r["range"]].add(r["paper"])
    folders = {}
    for rng, papers in sorted(wanted.items()):
        for paper in papers:
            folders[paper] = work / rng / "corpus" / paper
        if all((work / rng / "corpus" / p).is_dir() for p in papers):
            continue
        for archive in sorted((snapshots / rng / "snapshots").glob("*.tar.gz")):
            with tarfile.open(archive, "r:gz") as tf:
                for member in tf:
                    parts = member.name.split("/")
                    if member.isfile() and len(parts) >= 3 and parts[0] == "corpus" and parts[1] in papers \
                            and ".." not in parts:
                        dest = work / rng / member.name
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        dest.write_bytes(tf.extractfile(member).read())
    return folders


def run(folders: dict[str, Path], references: Path, out: Path, sample: int, seed: int) -> dict:
    sys.path.insert(0, str(SRC / "m3"))
    import pyarrow.parquet as pq
    from gatherer import gather, read_text
    from reference_parser.dedup_bibtex import dedup
    import m3_data
    import auto_label

    def norm_id(folder: str) -> str:
        return folder.replace("-", ".", 1) if re.fullmatch(r"\d{4}-\d{4,5}", folder) else folder.replace("-", "/", 1)

    ids = {norm_id(f) for f in folders}
    refs = defaultdict(list)
    for r in pq.read_table(references, columns=auto_label.REF_COLS).to_pylist():
        if r["arxiv_id"] in ids:
            refs[r["arxiv_id"]].append(r)

    papers, entries_out, labels_out = [], [], []
    for folder, path in sorted(folders.items()):
        arxiv_id = norm_id(folder)
        rng = path.parent.parent.name
        versions = sorted((v for v in path.iterdir() if re.fullmatch(r"v\d+", v.name)), key=lambda v: int(v.name[1:]))
        by_version, styles, raws, skipped = {}, Counter(), {}, 0
        for v in versions:
            g = gather(v)
            if not g.ok:
                continue
            bib = {rel: read_text(v / rel)[0] for rel in g.bib_files}
            bib.update(g.embedded_bib)
            if not is_handtyped(g.text, bib, g.bbl_files):
                skipped += 1
                continue
            entries, style, _ = entries_of(g.text)
            styles[style] += 1
            if entries:
                by_version[int(v.name[1:])] = [row_of(e) for e in entries]
                raws[int(v.name[1:])] = {e["citation_key"]: e["raw"] for e in entries}
        rows, rename = dedup(by_version) if by_version else ([], {})
        raw_of = {}
        for number in sorted(raws, reverse=True):  # the text of the latest version that has the entry
            for key, raw in raws[number].items():
                raw_of.setdefault(rename.get(key, key), raw)
                raw_of.setdefault(key, raw)
        raws = {r["citation_key"]: raw_of.get(r["citation_key"]) or raw_of.get(re.sub(r"_\d+$", "", r["citation_key"]), "")
                for r in rows}
        clean = [m3_data.clean_entry(dict(r, arxiv_id=arxiv_id)) for r in rows]
        labels = auto_label.label_paper(clean, auto_label.Paper(refs.get(arxiv_id, [])), 0.85, 0.10) \
            if refs.get(arxiv_id) and clean else []
        by_key = {x["citation_key"]: x for x in labels}
        ref_title = {r["ref_arxiv_id"]: r["title_clean"] for r in refs.get(arxiv_id, [])}
        for r in rows:
            lab = by_key.get(r["citation_key"], {})
            entries_out.append({"range": rng, "arxiv_id": arxiv_id, "citation_key": r["citation_key"],
                                "entry_type": r["entry_type"], "title": r["title"],
                                "authors": "; ".join(r["authors"] or []), "year": r["year"], "doi": r["doi"],
                                "journal": r["journal"], "url": r["url"],
                                "matched_ref": lab.get("label_ref_arxiv_id", ""), "rule": lab.get("note", ""),
                                "ref_title": ref_title.get(lab.get("label_ref_arxiv_id", ""), ""),
                                "raw": raws.get(r["citation_key"], "")})
        matched = [x for x in labels if x["is_match"] == "true"]
        labels_out += labels
        papers.append({"range": rng, "arxiv_id": arxiv_id, "versions": len(versions),
                       "style": styles.most_common(1)[0][0] if styles else "", "entries": len(rows),
                       "with_title": sum(bool(r["title"]) for r in rows),
                       "with_authors": sum(bool(r["authors"]) for r in rows),
                       "with_year": sum(r["year"] is not None for r in rows),
                       "s2_arxiv_refs": len(refs.get(arxiv_id, [])), "matched": len(matched),
                       "refs_matched": len({x["label_ref_arxiv_id"] for x in matched}),
                       "versions_structured": skipped})

    out.mkdir(parents=True, exist_ok=True)
    _write(out / "handtyped_papers.csv", papers)
    _write(out / "handtyped_entries.csv", entries_out)
    rng = random.Random(seed)
    pick = rng.sample(entries_out, min(sample, len(entries_out)))
    _write(out / "handtyped_check_sample.csv",
           [dict(e, title_ok="", authors_ok="", year_ok="", note="") for e in pick])
    rules = Counter(x["note"].split()[0] for x in labels_out if x["is_match"] == "true")
    summary = {
        "papers": len(papers),
        "papers_with_entries": sum(p["entries"] > 0 for p in papers),
        "entries": len(entries_out),
        "with_title": sum(p["with_title"] for p in papers),
        "with_authors": sum(p["with_authors"] for p in papers),
        "with_year": sum(p["with_year"] for p in papers),
        "styles": dict(Counter(p["style"] for p in papers).most_common()),
        "s2_arxiv_refs": sum(p["s2_arxiv_refs"] for p in papers),
        "papers_with_s2_arxiv_refs": sum(p["s2_arxiv_refs"] > 0 for p in papers),
        "matched_entries": sum(p["matched"] for p in papers),
        "matched_refs": sum(p["refs_matched"] for p in papers),
        "match_rules": dict(rules.most_common()),
        "papers_with_20_matches": sum(p["matched"] >= 20 for p in papers),
    }
    (out / "handtyped_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def _write(path: Path, rows: list[dict]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]) if rows else ["empty"])
        w.writeheader()
        w.writerows(rows)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--scan", type=Path, required=True, help="CSV of the source scan (kind = handwritten)")
    p.add_argument("--snapshots", type=Path, required=True, help="folder of the Milestone 1 ranges (RANGE/snapshots/*.tar.gz)")
    p.add_argument("--work", type=Path, required=True, help="where the publications are extracted")
    p.add_argument("--references", type=Path, required=True, help="Milestone 3 references_clean.parquet")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--sample", type=int, default=60, help="entries drawn for the check by hand")
    p.add_argument("--seed", type=int, default=11)
    args = p.parse_args(argv)
    folders = extract(args.scan, args.snapshots, args.work)
    summary = run(folders, args.references, args.out, args.sample, args.seed)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
