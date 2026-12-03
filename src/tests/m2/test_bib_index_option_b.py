"""Regression tests for indexed selective BibTeX lookup."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from reference_parser import bibitem_parser as p


def parse(keys, files):
    return p.parse(r'\cite{' + keys + '}', files)


class BibIndexOptionBTest(unittest.TestCase):
    def test_macro_history_and_cross_file_parent(self):
        files = {'a.bib': '@string{j="Early"}\n@article{Child,title={C},journal=j,crossref={Parent}}\n'
                 '@string{j="Late"}\n@article{Other,journal=j # " X"}\n',
                 'b.bib': '@string{j="Different file"}\n@book{Parent,publisher=j,crossref={Grand}}\n'
                 '@string{j="Later"}\n@book{Grand,year={2024},series=j}\n'}
        with patch.object(p, '_bib_spans', wraps=p._bib_spans) as scan:
            out = parse('child,Other', files)
        self.assertEqual(scan.call_count, 2)
        self.assertEqual([e['citation_key'] for e in out], ['Child','Other'])
        self.assertEqual(out[0]['fields']['journal'], 'Early')
        self.assertEqual(out[0]['fields']['publisher'], 'Different file')
        self.assertEqual(out[0]['fields']['series'], 'Later')
        self.assertEqual(out[0]['fields']['year'], '2024')
        self.assertEqual(out[1]['fields']['journal'], 'Late X')
        self.assertEqual(p.LAST_STATS['bib_entries_total'], 4)
        self.assertEqual(p.LAST_STATS['bib_uncited_dropped'], 2)

    def test_duplicate_counts_first_definition_and_origin(self):
        files = {'a.bib': '@article{A,title={First}}\n@article{a,title={Second}}\n@misc{unused}\n',
                 'b.bib': '@article{A,title={Third}}\n@misc{UNUSED}\n@article{b,title={B}}'}
        out = parse('a,missing', files)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]['fields'], {'title':'First'})
        self.assertEqual(out[0]['origin'], 'a.bib')
        self.assertEqual(p.LAST_STATS['bib_entries_total'], 6)
        self.assertEqual(p.LAST_STATS['duplicate_keys'], 3)
        self.assertEqual(p.LAST_STATS['bib_uncited_dropped'], 2)
        self.assertEqual(p.LAST_STATS['cited_not_found'], 1)

    def test_unselected_not_materialized(self):
        bib = ''.join(f'@article{{k{i},title={{T{i}}}}}\n' for i in range(1000))
        with patch.object(p, '_bib_entry', wraps=p._bib_entry) as make:
            out = parse('k2,k999', {'x.bib':bib})
        self.assertEqual(make.call_count, 2)
        self.assertEqual(len(out), 2)
        self.assertEqual(p.LAST_STATS['bib_uncited_dropped'], 998)

    def test_keep_all_and_public_api(self):
        bib = '@string{j="J"}\n@article(a,title={T},journal=j)\n@article{b,title={U}}'
        for doc in [r'\nocite{*}', 'no citation']:
            self.assertEqual(len(p.parse(doc, {'x':bib})), 2)
        self.assertEqual(p.parse_bib(bib, keep={'b'})[0]['fields'], {})
        self.assertEqual(p.parse_bib(bib)[0]['fields']['journal'], 'J')

    def test_comment_recovery_and_malformed(self):
        bib = '@comment{ @string{j="J"}\n@article{a,journal=j}\n}\n@article{broken,title={T}\n@article{b,title={B}}'
        out = parse('a,b', {'x':bib})
        self.assertEqual([e['citation_key'] for e in out], ['a','b'])
        self.assertEqual(out[0]['fields']['journal'], 'J')
        self.assertEqual(out[1]['fields']['title'], 'B')

    def test_undefined_macro_then_redefined(self):
        bib = '@article{a,journal=j}\n@string{j="First"}\n@article{b,journal=j}\n@string{j=j # " Next"}\n@article{c,journal=j}'
        out = parse('a,b,c', {'x':bib})
        self.assertEqual([e['fields']['journal'] for e in out], ['j','First','First Next'])

    def test_crossref_cycle_order(self):
        bib = '@article{b,journal={J},crossref={a}}\n@article{a,title={A},crossref={b}}'
        with self.assertLogs('m2.references', 'WARNING'):
            out = parse('a,b', {'x':bib})
        self.assertEqual([e['citation_key'] for e in out], ['b','a'])
        self.assertEqual(out[0]['fields'], {'journal': 'J', 'crossref': 'a'})
        self.assertNotIn('journal', out[1]['fields'])
