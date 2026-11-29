# Milestone 2 experiment: reference lists typed by hand

Code: `src/handtyped_refs.py`. Tests: `src/tests/m2/test_handtyped_refs.py` (22 tests).

This is an **experiment run on its own**, after the Milestone 2 freeze. It does not change the Milestone 2 pipeline,
the published tables or the Hugging Face dataset:

- `pipeline_m2.py` does not import it;
- the module is in `src/`, not in `src/reference_parser/`, so the code version of Milestone 2 is unchanged
  (`code_version()` gives `d1c99111f1a3` with and without the file);
- its output is a set of CSV files beside the frozen data, not rows added to the `bibtex` table.

## 1. The problem

Milestone 2 reads references from structured sources only: `.bib`, `.bbl`, `\bibitem` (`thebibliography`) and
amsrefs `\bib{...}`. Some authors type their reference list as ordinary text under a "References" heading:

```latex
\section*{References}
[1] Caves, C.M., Fuchs, C.A., and Schack, B. (2002). Quantum probabilities as Bayesian probabilities.
\textit{Physical Review} A \textbf{65}, 022305.
```

Such a publication has a full list of references in its source but **no row in the `bibtex` table**: in the matching
matrix of Milestone 3 it has m = 0 entries, so its Semantic Scholar references can never be matched.

A read-only scan of the Milestone 1 snapshots (23,317 publications with a source) found **81 publications (0.35%)**
with no structured source and a list after a References-like heading. This document describes how they are read
and how well the method works.

## 2. Method

For each version of the 81 publications (read from the Milestone 1 snapshot archives, files gathered by
`gatherer.py` as in Milestone 2):

1. **Guard.** The version is skipped if it has a `.bib`, a `.bbl`, `\bibitem` or amsrefs: Milestone 2 already reads it.
2. **Find the list.** The last References-like heading of the document body (`\section*{References}`,
   `\textbf{References:}`, `\centerline{\bf References}`, ...), up to the end of the document, `\appendix` or the next
   heading. A heading printed by an environment defined in the preamble (`\newenvironment{References}`) gives the
   content of that environment.
3. **Cut the list into entries.** Eight rules, tried in order; the first that gives at least two pieces, 60% of them
   looking like a reference (at least 8 letters and a year, or "in press", "submitted", "preprint", "arXiv"), wins:

   | Rule | Form | Publications |
   |---|---|---|
   | `numbered` | `[1]`, `{[1]}`, `\textbf{[1]}`, `1.`, `1)` whose numbers run 1, 2, 3, ... (also on one line) | 25 |
   | `paragraph` | blank lines, `\\`, `\par`, `\noindent`, `\hangindent`, `\medskip` between entries (APA style) | 21 |
   | `item` | `\item` of `enumerate`, `itemize`, `description`, `list`, `lyxlist` | 20 |
   | `bullet` | entries joined by `$\bullet$` (one-page astronomy proceedings) | 6 |
   | `anchor` | Pandoc's `\hypertarget{ref-key}{}` / `\phantomsection\label{ref-key}` | 3 |
   | `separator` | one paragraph cut at `;` or ` - ` | 3 |
   | `alpha` | `[Ati71]`, `[{\bf BLV}]` at the start of a line | 2 |
   | `macro` | a macro defined in the list, `\def\ref#1#2{...}`, used once per entry | 1 |

   The piece that does not look like a reference (a sub-heading, "Bibliography to be completed") is dropped.
4. **Read each entry** with the free-text rules Milestone 2 already applies to a `\bibitem`
   (`bibtex_converter.parse_free_text`): identifiers, year, authors, title, venue. One addition: the short form of
   astronomy proceedings (`Andrews et al. 2018, ApJL 869, L41`), which has no title and no initials, gets its first
   author from a dedicated pattern.
5. **Citation key.** These lists have no keys, so each entry gets the label the authors wrote (`Ati71`, `ref-smith2020`),
   else first author + year as BibTeX tools do (`cox1958a`), else its position (`handtyped7`). A key made from the
   content stays the same when another version adds an entry above it, so `dedup_bibtex.dedup` can join the versions.
6. **Match** the entries with the Semantic Scholar references of the publication by the Milestone 3 automatic
   labelling rules, unchanged (`auto_label.label_paper`, R1 arXiv id, R2 DOI, R3 same title, R4 close title, with the
   default thresholds 0.85 and margin 0.10).

## 3. Results

| | Value |
|---|---|
| Publications | 81, all with at least one entry |
| Entries (after deduplication across versions) | **1,886** |
| with a title / authors / year | 1,407 (74.6%) / 1,852 (98.2%) / 1,877 (99.5%) |
| Semantic Scholar references with an arXiv id | 218, in 35 publications |
| **References matched** | **196 of 218 (89.9%)**, by 198 entries |
| Rules | R3 same title 110, R1 arXiv id 53, R2 DOI 27, R4 close title 8 |
| Publications with at least 20 matched entries | 1 (2512.01982: 27 of 33) |

Most entries without a title are not errors: the short astronomy form (`Casey 2016, ApJ, 824, 36`) has none.

**Check by hand.** 60 entries drawn at random (seed 11, the `handtyped_check_sample.csv` written by the script) were
compared with their source text; the filled sheet, with a note on each error, is `handtyped_check.csv` in the results:

| Field | Correct |
|---|---|
| Entry boundaries (one piece = one reference) | 60 / 60 |
| Year | 60 / 60 |
| Authors | 54 / 60 (90%) |
| Title | 46 / 60 (77%) |

Title errors: 4 entries with no title received a fragment (journal, "et al", arXiv id); 5 titles were cut or kept the
publisher; 2 took an author; 2 were missed; 1 lost a space. Author errors: names written "First Last" or a first name
split as an author (3), a second or compound name cut (2), an organisation missed (1).

**Matches.** The 198 matched entries were checked against the reference titles: 190 have nearly the same title
(difflib ratio >= 0.8); the other 8 were read by hand and are right, matched by an arXiv id or DOI written in the
entry while the parsed title was damaged or shorter (for example `QuantumXOR Games. ACM Transactions...` for
"Quantum XOR games").

**The 22 references not matched.** The rules are strict on purpose, since they label without a human:

- 9 have an entry with nearly the same title that the rules refuse: a title of 2 words ("Rethinking
  superdeterminism", "Quantum Darwinism"; 4 cases, one of them really another work, a 2025 encyclopedia article
  against a 2009 paper), years 2 apart (a book or journal version cited after the preprint; 3), the given and family
  names swapped (1), and a title typed without a space in the source ("QuantumPseudo-Telepathy"; 1);
- 13 have no entry with a close title: the parsed title is damaged, the work is cited under another title or
  version, or the reference is not in the typed list at all (Semantic Scholar links references the authors did not
  type, for example 3 of publication 2512.00640).

## 4. Why it is not added to the dataset

- The `bibtex` table of the Hugging Face dataset was frozen and submitted (27/11) before the experiment.
- The gain for Milestone 3 is small: 198 matched pairs against the 63,612 labels of `labels.csv`, and only one
  publication has 20 matched entries, the minimum for a publication labelled by hand.
- Adding the publications would change the pool drawn for the automatic labels (they now have m >= 1).

If the group adds them later: run the script, append the rows to the `bibtex` table without touching the others, and
keep the Milestone 3 pools and `splits.json` fixed.

## 5. Limitations

- **Detection** relies on a References-like heading. A list without a heading, in a file with another extension
  (`bib.txt`) or behind a custom macro (`\paperref{key}{...}`, publication 2605.12963, which the scan put among the
  "cites without a list" cases) is not found.
- **Free-text fields** inherit the limits of `parse_free_text` (Milestone 2 limitations): a publisher kept in the
  title, an author taken as the title in unusual orders.
- **Duplicates across versions**: as in Milestone 2, a title shorter than 3 words or 15 characters is not used to join
  two versions, so such an entry can appear twice (63 keys carry a `_2` suffix, part of them real same-author,
  same-year pairs).

## 6. Running it

```bash
python src/handtyped_refs.py --scan scan_refs_khong_chuan.csv --snapshots benchmark_ms1_main \
    --work WORK --references M3_WORK/references_clean.parquet --out OUT
```

- `--scan`: the CSV of the source scan (rows with `kind = handwritten`);
- `--snapshots`: the folder holding `<range>/snapshots/*.tar.gz` of Milestone 1;
- `--work`: where the 81 publications are extracted (about 1.5 minutes the first time, skipped after);
- `--references`: `references_clean.parquet` of Milestone 3 (the Semantic Scholar references, cleaned).

The parse and match take about 10 seconds on a laptop. Output in `OUT`: `handtyped_papers.csv` (one row per
publication), `handtyped_entries.csv` (one row per entry, with the raw text, the fields and the match),
`handtyped_summary.json`, and `handtyped_check_sample.csv` (60 entries to check by hand).
