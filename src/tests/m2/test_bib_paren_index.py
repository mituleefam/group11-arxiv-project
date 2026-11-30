import random
import unittest

from reference_parser import bibitem_parser as bib
from reference_parser.ref_text import read_parened


class ParenthesesIndexTest(unittest.TestCase):
    def compare(self, text, opens, **kwargs):
        expected = {}
        for pos in opens:
            group = read_parened(text, pos)
            if group is not None:
                expected[pos] = group[1]
        self.assertEqual(bib._paren_ends(text, opens, **kwargs), expected)

    def test_random_independent_starts(self):
        rng = random.Random(1729)
        for _ in range(1000):
            text = ''.join(rng.choice('(){}"\\abc\n') for _ in range(180))
            self.compare(text, {i for i,c in enumerate(text) if c == '('})

    def test_quoted_braced_escaped(self):
        text = r'@article(k,title="x)y{z\"}q",note={a(b)c},year=2020)' * 12
        self.compare(text, {i for i,c in enumerate(text) if c == '('})

    def test_malformed_nested(self):
        text = '@article(broken,title={x\n' * 40 + '@article(ok,title={yes})'
        self.compare(text, {i for i,c in enumerate(text) if c == '('})

    def test_unmatched_closes(self):
        text = ')}(}}"x)" {a} (b))' * 20
        self.compare(text, {i for i,c in enumerate(text) if c == '('})

    def test_small_and_budget_fallback(self):
        text = '(abc)' * 20
        self.compare(text, {0})
        self.compare(text, {i for i,c in enumerate(text) if c == '('}, token_limit=3)

    def test_parse_recovery(self):
        text = '\n'.join('@article(bad%d,title={oops' % i for i in range(12))
        text += '\n@article(good,title={Valid},year=2020)'
        entries = bib.parse_bib(text)
        self.assertEqual([e['citation_key'] for e in entries], ['good'])
        self.assertEqual(entries[0]['fields']['title'], 'Valid')
