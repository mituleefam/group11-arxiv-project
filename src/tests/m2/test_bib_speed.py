"""Milestone 2 - the faster .bib reading gives the same references as before.

Two changes make large .bib files cheap (see docs/m2_references.md, "Large .bib files"):
  1. ref_text.read_braced jumps from brace to brace with a regular expression
     instead of walking every character;
  2. bibitem_parser.parse reads field by field only the .bib entries the
     version cites, plus the entries they reach through crossref.
These tests compare both with the previous behaviour on random input.

    python -m unittest src/tests/m2/test_bib_speed.py
"""

from __future__ import annotations

import random
import re
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

SRC = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SRC))

from reference_parser import bibitem_parser  # noqa: E402
from reference_parser.bibitem_parser import parse, parse_bib  # noqa: E402
from reference_parser.ref_text import _read_braced_walk, read_braced  # noqa: E402

DOC = "\\documentclass{article}\\begin{document}\n%s\n\\bibliography{refs}\\end{document}"


def read_everything(text: str, bib_files: dict[str, str]):
    """parse() as it was: every .bib entry read field by field."""
    real = bibitem_parser._read_bib_files
    with mock.patch.object(bibitem_parser, "_read_bib_files", lambda files, cited: real(files, None)):
        entries = parse(text, bib_files)
        return entries, dict(bibitem_parser.LAST_STATS)


def random_bib(rng: random.Random, n: int, prefix: str = "k") -> str:
    """Entries with @string, # joins, crossref chains in both orders, duplicates,
    parentheses, unclosed groups, escaped braces and an @ inside a value."""
    out = ['@string{jp = "J. Phys."}\n', "@preamble{ \"\\newcommand{\\x}{y}\" }\n", "@comment{ @article{nope, title={x}} }\n"]
    for i in range(n):
        kind = rng.choice(["article", "inproceedings", "book", "misc", "proceedings"])
        key = f"{prefix}{i}"
        fields = [f"title = {{A {{Nested}} title \\{{ {i} \\}}}}", f"year = {2000 + i % 25}"]
        if rng.random() < 0.3:
            fields.append("journal = jp # \" Lett.\"")
        if rng.random() < 0.25 and i > 0:
            fields.append(f"crossref = {{{prefix}{rng.randrange(n)}}}")  # parent before or after the child
        if rng.random() < 0.1:
            fields.append("note = {mail me at a@b.org {or} @misc{inside, title={not an entry}}}")
        if rng.random() < 0.05:
            out.append(f"@string{{s{i} = {{Value {i}}}}}\n")
            fields.append(f"series = s{i}")
        body = ",\n  ".join(fields)
        if rng.random() < 0.05:
            out.append(f"@{kind}({key},\n  {body}\n)\n")
        else:
            out.append(f"@{kind}{{{key},\n  {body}\n}}\n")
        if rng.random() < 0.03:
            out.append(f"@article{{{key}, title={{Second definition {i}}}}}\n")  # duplicate key
        if rng.random() < 0.01:
            out.append(f"@article{{broken{i}, title={{never closed}}\n")
    return "".join(out)


def outcome(f, *args):
    """The result of f(*args), or the type of the exception it raises."""
    try:
        return f(*args)
    except Exception as exc:  # noqa: BLE001 - the two versions must fail the same way
        return type(exc)


class ReadBracedTest(unittest.TestCase):
    def test_same_as_the_walk(self):
        rng = random.Random(7)
        alphabet = "ab{}\\ \n%@x,"
        for _ in range(3000):
            s = "".join(rng.choice(alphabet) for _ in range(rng.randrange(0, 40)))
            for i in range(-2, len(s) + 2):
                self.assertEqual(outcome(read_braced, s, i), outcome(_read_braced_walk, s, i), (s, i))

    def test_one_pass_ends_are_read_braced(self):
        """bibitem_parser._brace_ends (one pass for a whole file) against read_braced at every "{"."""
        rng = random.Random(9)
        texts = [random_bib(rng, 60) for _ in range(30)]
        texts += ["".join(rng.choice("ab{}\\ \n@x,") for _ in range(rng.randrange(0, 80))) for _ in range(3000)]
        for s in texts:
            # every "{" that is not escaped (an entry's "{" follows a letter or a space, never a backslash)
            opens = {m.start() for m in re.finditer(r"\\.|\{", s, re.S) if m.group() == "{"}
            ends = bibitem_parser._brace_ends(s, opens)
            for i in opens:
                group = read_braced(s, i)
                self.assertEqual(ends.get(i), group[1] if group else None, (s, i))

    def test_examples(self):
        self.assertEqual(read_braced("{a{b}c}d", 0), ("a{b}c", 7))
        self.assertEqual(read_braced("{a\\}b}", 0), ("a\\}b", 6))
        self.assertEqual(read_braced("{a\\", 0), None)
        self.assertEqual(read_braced("x{a}", 0), None)
        self.assertEqual(read_braced("{never", 0), None)


class CitedEntriesOnlyTest(unittest.TestCase):
    def test_random_documents(self):
        rng = random.Random(11)
        for trial in range(150):
            n = rng.randrange(5, 120)
            bibs = {"refs.bib": random_bib(rng, n)}
            if rng.random() < 0.3:
                bibs["more.bib"] = random_bib(rng, rng.randrange(3, 30), prefix=rng.choice(["k", "m"]))
            keys = rng.sample([f"k{i}" for i in range(n)] + ["missing1", "K3"], rng.randrange(0, min(n, 25)))
            cites = ("\\cite{%s}" % ",".join(keys)) if keys else "no citation"
            if rng.random() < 0.1:
                cites += " \\nocite{*}"
            text = DOC % cites
            new = parse(text, bibs)
            stats = dict(bibitem_parser.LAST_STATS)
            old, old_stats = read_everything(text, bibs)
            self.assertEqual(new, old, f"trial {trial}")
            self.assertEqual(stats, old_stats, f"trial {trial}")

    def test_crossref_to_itself(self):
        """Raised RuntimeError (dictionary changed size during iteration) before."""
        bib = "@article{self, title={Alone}, crossref={self}}\n@article{other, title={O}}\n"
        entries = parse(DOC % "\\cite{self}", {"refs.bib": bib})
        self.assertEqual(entries[0]["fields"], {"title": "Alone", "crossref": "self"})

    def test_crossref_chain_to_uncited_entries(self):
        bib = ("@inproceedings{child, title={A Part}, crossref={parent}}\n"
               "@unused{filler, title={x}}\n"
               "@proceedings{parent, booktitle={The Proceedings}, crossref={grand}}\n"
               "@proceedings{grand, publisher={Big Press}, year={2020}}\n")
        new = parse(DOC % "\\cite{child}", {"refs.bib": bib})
        old, _ = read_everything(DOC % "\\cite{child}", {"refs.bib": bib})
        self.assertEqual(new, old)
        self.assertEqual([e["citation_key"] for e in new], ["child"])
        self.assertEqual(new[0]["fields"]["booktitle"], "The Proceedings")

    def test_uncited_entries_are_not_read(self):
        bib = "".join(f"@article{{e{i}, title={{T {i}}}, year={{2020}}}}\n" for i in range(5000))
        with mock.patch.object(bibitem_parser, "_fields", wraps=bibitem_parser._fields) as fields:
            entries = parse(DOC % "\\cite{e1,e4999}", {"refs.bib": bib})
        self.assertEqual([e["citation_key"] for e in entries], ["e1", "e4999"])
        self.assertEqual(fields.call_count, 2)
        self.assertEqual(bibitem_parser.LAST_STATS["bib_entries_total"], 5000)
        self.assertEqual(bibitem_parser.LAST_STATS["bib_uncited_dropped"], 4998)

    def test_parse_bib_without_keep_reads_everything(self):
        entries = parse_bib("@article{a, title={T}}\n@article{b, title={U}}")
        self.assertEqual([e["fields"] for e in entries], [{"title": "T"}, {"title": "U"}])

    def test_large_file_is_fast(self):
        """A 20,000-entry .bib cited 100 times takes well under half the time of reading every entry
        (\\nocite{*}) on the same machine: a ratio, not a number of seconds, so a slow machine does not fail it."""
        rng = random.Random(3)
        bib = "".join(f"@article{{key{i},\n  author = {{Last{i}, First and Other, A.}},\n  title = {{{{A study {i}}}}},\n"
                      f"  journal = {{Phys. Rev. D}},\n  year = {{{1990 + i % 35}}}\n}}\n" for i in range(20000))
        cites = DOC % ("\\cite{%s}" % ",".join(f"key{i}" for i in rng.sample(range(20000), 100)))

        def seconds(text):
            started = time.perf_counter()
            entries = parse(text, {"refs.bib": bib})
            return time.perf_counter() - started, len(entries)

        every, n_every = seconds(DOC % "\\nocite{*}")
        cited, n_cited = seconds(cites)
        self.assertEqual((n_every, n_cited), (20000, 100))
        self.assertLess(cited, every / 2)


if __name__ == "__main__":
    unittest.main()
