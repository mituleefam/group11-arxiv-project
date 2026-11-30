"""Narrow literal detection: preserve legacy recovery for ambiguous source."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from reference_parser import bibitem_parser as p


def keys(source):
    return [e['citation_key'] for e in p.parse_bib(source)]


class InlineEntryTest(unittest.TestCase):
    def test_braced_literal_and_real_duplicate(self):
        source = '@article{a,note={Example @article{b,title={Fake}}}}\n@article{b,title={Real}}'
        self.assertEqual(keys(source), ['a', 'b'])
        out = p.parse(r'\cite{b}', {'x.bib': source})
        self.assertEqual(out[0]['fields']['title'], 'Real')
        self.assertEqual(p.LAST_STATS['bib_entries_total'], 2)
        self.assertEqual(p.LAST_STATS['duplicate_keys'], 0)

    def test_quoted_literal_parentheses(self):
        source = '@article(a,title="Example @article{fake,title={F}}",year=2020)\n@article{b,title={B}}'
        self.assertEqual(keys(source), ['a', 'b'])
        self.assertIn('@article{fake', p.parse_bib(source)[0]['fields']['title'])

    def test_concatenation_and_nested_literal(self):
        source = '@article{a,note="Prefix " # {nested { @misc{fake,title={F}} }} # " suffix",year=2020}'
        self.assertEqual(keys(source), ['a'])
        self.assertIn('@misc{fake', p.parse_bib(source)[0]['fields']['note'])

    def test_fake_macro_not_applied(self):
        source = '@string{j={Example @string{evil={X}}}}\n@article{a,journal=evil,series=j}'
        rows = p.parse_bib(source)
        self.assertEqual([e['citation_key'] for e in rows], ['a'])
        self.assertEqual(rows[0]['fields']['journal'], 'evil')
        self.assertIn('@string{evil', rows[0]['fields']['series'])

    def test_multiline_recovery_preserved(self):
        source = ('@article{broken,title={No closing brace,\n  year={1999}\n'
                  '@article{next,title={Next}}\n}}\n@article{last,title={Last}}')
        self.assertEqual(keys(source), ['broken','next','last'])

    def test_malformed_same_line_recovery_preserved(self):
        source = '@article{a,title={A},note={x}@inproceedings{b,title={B}}}'
        self.assertEqual(keys(source), ['a','b'])

    def test_comment_entry_kept_but_literal_not_counted(self):
        source = '@comment{\n@article{a,note={Example @misc{fake,title={F}}}}\n}\n@article{b,title={B}}'
        self.assertEqual(keys(source), ['a','b'])

    def test_selective_and_keep_all_agree(self):
        source = '@article{a,note={Example @article{fake,title={F}}}}\n@article{b,title={B}}'
        for text in (r'\cite{a,b,fake}', r'\nocite{*}'):
            out = p.parse(text, {'x.bib':source})
            self.assertEqual([e['citation_key'] for e in out], ['a','b'])
            self.assertEqual(p.LAST_STATS['bib_entries_total'], 2)
        self.assertEqual(p.parse_bib(source, keep={'b'})[0]['fields'], {})
