"""Milestone 2 - .bib cases met in the group's corpus, each with its expected result.

  * @type( ... ) entries: closed by the ) outside braces and quotes (before: the first ")\\n",
    so a \\r line end, a space after ) or the end of the file lost the entry or swallowed the next ones);
  * an @word{ in the middle of a value ("@WMT{'}17" in an ACL Anthology booktitle) is not an entry,
    while an entry swallowed by a missing brace of the entry before is still read;
  * crossref chains of any length, in any order, and loops.

    python -m unittest src/tests/m2/test_bib_edge_cases.py
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SRC))

from reference_parser import bibitem_parser  # noqa: E402
from reference_parser.bibitem_parser import parse, parse_bib  # noqa: E402
from reference_parser.ref_text import read_parened  # noqa: E402

DOC = "\\documentclass{article}\\begin{document}\n%s\n\\bibliography{refs}\\end{document}"


def keys(entries):
    return [e["citation_key"] for e in entries]


def by_key(entries):
    return {e["citation_key"]: e["fields"] for e in entries}


class ParenEntryTest(unittest.TestCase):
    def test_read_parened(self):
        self.assertEqual(read_parened("(a, t = {x)y}, u = \"p)q\")", 0), ('a, t = {x)y}, u = "p)q"', 25))
        self.assertEqual(read_parened("(a, t = {x})", 0), ("a, t = {x}", 12))
        self.assertEqual(read_parened("(never", 0), None)
        self.assertEqual(read_parened("x(a)", 0), None)

    def test_carriage_return_line_ends(self):
        """Seen in 2605.14278 main.bib: @String( lines ended by \\r only."""
        bib = "@String(PAMI = {IEEE TPAMI})\r@String(CVPR = {IEEE CVPR})\r" \
              "@inproceedings(he16, title = {ResNet}, booktitle = CVPR, year = 2016)\r"
        entries = parse_bib(bib)
        self.assertEqual(by_key(entries), {"he16": {"title": "ResNet", "booktitle": "IEEE CVPR", "year": "2016"}})

    def test_end_of_file_space_and_parenthesis_inside(self):
        bib = '@article(a, title = {Size (in bytes)}, note = "see (2)") \n@article(b, title = {B})'
        self.assertEqual(by_key(parse_bib(bib)), {"a": {"title": "Size (in bytes)", "note": "see (2)"},
                                                  "b": {"title": "B"}})

    def test_one_entry_does_not_swallow_the_next(self):
        bib = "@article(a, title = {A})@article(b, title = {B})\n"
        self.assertEqual(keys(parse_bib(bib)), ["a", "b"])


class AtInsideAnEntryTest(unittest.TestCase):
    def test_at_sign_in_a_value_is_not_an_entry(self):
        """ACL Anthology booktitles such as "...Translation @WMT{'}17" (2605.13373 anthology.bib)."""
        bib = ('@inproceedings{burlot2017,\n    title = "Evaluating",\n'
               '    booktitle = "Proceedings of the Conference on Machine Translation @WMT{\'}17",\n'
               '    year = "2017"\n}\n'
               '@misc{edo, note = {see @Edo{\\dots}}, title = {E}}\n')
        entries = parse_bib(bib)
        self.assertEqual(keys(entries), ["burlot2017", "edo"])
        self.assertIn("@WMT{'}17", entries[0]["fields"]["booktitle"])
        everything = parse(DOC % "\\nocite{*}", {"refs.bib": bib})
        self.assertEqual(keys(everything), ["burlot2017", "edo"])
        self.assertEqual(bibitem_parser.LAST_STATS["bib_entries_total"], 2)

    def test_entry_swallowed_by_a_missing_brace_is_still_read(self):
        """IEEEfull.bib (2605.14298): an entry without its closing brace runs over the next ones."""
        bib = ("@article{broken, title = {No closing brace,\n  year = {1999}\n\n"
               "@article{next1,\n  title = {Next one},\n  year = {2000}\n}\n"
               "  @article{next2, title = {Indented}, year = {2001}}\n}}\n")  # "broken" closes only here
        self.assertEqual(keys(parse_bib(bib)), ["broken", "next1", "next2"])
        self.assertEqual(by_key(parse_bib(bib))["next1"], {"title": "Next one", "year": "2000"})

    def test_entry_after_a_brace_on_the_same_line(self):
        bib = "@article{a, title = {A}, note = {x}@inproceedings{b, title = {B}, year = {2019}}}\n"
        self.assertEqual(keys(parse_bib(bib)), ["a", "b"])


class CommentTest(unittest.TestCase):
    """@comment{...} does not hide what it holds: BibTeX 0.99 reads the entries inside (to disable an entry one
    removes its @). 2605.16246 wraps 10 entries in @Comment{ % UNUSED ... }, and its text cites 6 of them."""

    def test_entry_inside_comment_is_read(self):
        bib = ("@Comment{\n% UNUSED -- not cited\n@article{hastings1970, title = {Monte Carlo}, year = {1970}}\n}\n"
               "@article{other, title = {O}}\n")
        self.assertEqual(by_key(parse(DOC % "\\cite{hastings1970}", {"refs.bib": bib})),
                         {"hastings1970": {"title": "Monte Carlo", "year": "1970"}})

    def test_string_inside_comment_is_read(self):
        bib = "@comment{\n@string{jp = {J. Phys.}}\n}\n@article{a, journal = jp, title = {T}}\n"
        self.assertEqual(by_key(parse_bib(bib))["a"]["journal"], "J. Phys.")


class LargeMalformedFileTest(unittest.TestCase):
    def test_170000_entries_with_broken_ones(self):
        """170,000 entries, one in 1,000 without its closing brace (it then runs over the next entries):
        every cited entry that is not broken is found, with its fields."""
        parts, cited = [], []
        for i in range(170_000):
            if i % 1000 == 7:
                parts.append(f"@article{{broken{i}, title = {{No closing brace}}, year = {{2001}}\n")
            else:
                parts.append(f"@article{{k{i}, title = {{T {i}}}, year = {{{1990 + i % 30}}}}}\n")
                if i % 1700 == 0:
                    cited.append(f"k{i}")
        entries = by_key(parse(DOC % ("\\cite{%s}" % ",".join(cited)), {"refs.bib": "".join(parts)}))
        self.assertEqual(sorted(entries), sorted(cited))
        self.assertEqual(entries["k1700"], {"title": "T 1700", "year": "2010"})


class CrossrefTest(unittest.TestCase):
    def test_chain_child_first(self):
        """The child comes before its parent, the parent before the grandparent (software.bib of 2605.12445)."""
        bib = ("@inproceedings{child, title = {A Part}, crossref = {parent}}\n"
               "@proceedings{parent, title = {The Proceedings}, crossref = {grand}}\n"
               "@proceedings{grand, publisher = {Big Press}, year = {2020}}\n")
        fields = by_key(parse(DOC % "\\cite{child}", {"refs.bib": bib}))["child"]
        self.assertEqual(fields["booktitle"], "The Proceedings")
        self.assertEqual(fields["publisher"], "Big Press")  # lost before: the parent had not been completed yet
        self.assertEqual(fields["year"], "2020")

    def test_chain_parent_first_unchanged(self):
        bib = ("@proceedings{grand, publisher = {Big Press}, year = {2020}}\n"
               "@proceedings{parent, title = {The Proceedings}, crossref = {grand}}\n"
               "@inproceedings{child, title = {A Part}, crossref = {parent}}\n")
        fields = by_key(parse(DOC % "\\cite{child}", {"refs.bib": bib}))["child"]
        self.assertEqual((fields["booktitle"], fields["publisher"], fields["year"]), ("The Proceedings", "Big Press", "2020"))

    def test_loop(self):
        bib = ("@article{a, title = {A}, crossref = {b}}\n"
               "@article{b, journal = {J}, crossref = {a}}\n")
        fields = by_key(parse(DOC % "\\cite{a,b}", {"refs.bib": bib}))
        self.assertEqual(fields["a"], {"title": "A", "crossref": "b", "journal": "J"})  # a takes from b
        self.assertEqual(fields["b"], {"journal": "J", "crossref": "a"})  # b would take back from a: the loop stops

    def test_loop_in_the_other_order(self):
        bib = ("@article{b, journal = {J}, crossref = {a}}\n"
               "@article{a, title = {A}, crossref = {b}}\n")
        with self.assertLogs("m2.references", "WARNING") as logs:
            fields = by_key(parse(DOC % "\\cite{a,b}", {"refs.bib": bib}))
        self.assertIn("crossref loop", logs.output[0])
        self.assertEqual(fields["b"], {"journal": "J", "crossref": "a", "title": "A", "booktitle": "A"})  # b takes from a
        self.assertEqual(fields["a"], {"title": "A", "crossref": "b"})  # a would take back from b: the loop stops

    def test_itself(self):
        """2605.16251 sapref.bib has one (Pressnitzer2005); it raised RuntimeError before."""
        bib = "@book{p, title = {Auditory}, crossref = {p}}\n"
        self.assertEqual(by_key(parse(DOC % "\\cite{p}", {"refs.bib": bib}))["p"], {"title": "Auditory", "crossref": "p"})

    def test_parent_in_another_file(self):
        files = {"a.bib": "@inproceedings{child, title = {Part}, crossref = {proc}}\n",
                 "b.bib": "@proceedings{proc, title = {Proc}, year = {2021}}\n"}
        fields = by_key(parse(DOC % "\\cite{child}", files))["child"]
        self.assertEqual((fields["booktitle"], fields["year"]), ("Proc", "2021"))


if __name__ == "__main__":
    unittest.main()
