import itertools
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from reference_parser import bibitem_parser as bib


class DeterministicCrossrefTest(unittest.TestCase):
    def resolve(self, rows, order):
        order = tuple(order)
        entries = {k: {'fields': dict(rows[k])} for k in order}
        bib._crossref(entries)
        self.assertEqual(list(entries), list(order))
        return {k: e['fields'] for k, e in entries.items()}

    def test_two_cycle_all_orders(self):
        rows = {'a': {'title': 'A', 'crossref': 'b'},
                'b': {'journal': 'J', 'crossref': 'a'}}
        for order in itertools.permutations(rows):
            with self.assertLogs('m2.references', 'WARNING') as logs:
                self.assertEqual(self.resolve(rows, order), rows)
            self.assertEqual(len(logs.output), 1)
            self.assertIn('a -> b -> a', logs.output[0])

    def test_three_cycle_with_external_children(self):
        rows = {'a': {'title': 'A', 'crossref': 'b'},
                'b': {'journal': 'J', 'crossref': 'c'},
                'c': {'publisher': 'P', 'crossref': 'a'},
                'd': {'title': 'D', 'crossref': 'a'},
                'e': {'crossref': 'd'}}
        expected = {k: dict(v) for k, v in rows.items()}
        expected['d']['booktitle'] = 'A'
        expected['e'].update(title='D', booktitle='D')
        # Existing acyclic inheritance uses the parent's title for booktitle
        # before later fields, so e's booktitle is D, not A.
        for order in itertools.permutations(rows):
            with self.assertLogs('m2.references', 'WARNING'):
                self.assertEqual(self.resolve(rows, order), expected)

    def test_self_and_disjoint_cycles(self):
        rows = {'a': {'crossref': 'a'}, 'b': {'crossref': 'C'},
                'c': {'crossref': 'b'}, 'd': {'crossref': 'missing'}}
        with self.assertLogs('m2.references', 'WARNING') as logs:
            self.assertEqual(self.resolve(rows, reversed(tuple(rows))), rows)
        self.assertEqual(len(logs.output), 2)

    def test_long_acyclic_chain(self):
        n = 3000
        rows = {str(i): {'crossref': str(i+1)} for i in range(n-1)}
        rows[str(n-1)] = {'year': '2020'}
        self.assertEqual(self.resolve(rows, tuple(rows))['0']['year'], '2020')

    def test_long_cycle(self):
        n = 3000
        rows = {str(i): {'crossref': str((i+1)%n)} for i in range(n)}
        rows['0']['title'] = 'Only here'
        with self.assertLogs('m2.references', 'WARNING') as logs:
            self.assertEqual(self.resolve(rows, tuple(rows)), rows)
        self.assertEqual(len(logs.output), 1)

    def test_public_parse_selective_and_all(self):
        text = '@article{a,title={A},crossref={b}}\n@article{b,journal={J},crossref={a}}\n@article{c,crossref={a}}'
        for cite in (r'\cite{c}', r'\nocite{*}'):
            with self.assertLogs('m2.references', 'WARNING'):
                result = bib.parse(cite, {'x.bib': text})
            fields = {e['citation_key']: e['fields'] for e in result}
            self.assertEqual(fields['c']['title'], 'A')
            self.assertNotIn('journal', fields['c'])
            if 'a' in fields:
                self.assertNotIn('journal', fields['a'])
                self.assertNotIn('title', fields['b'])
