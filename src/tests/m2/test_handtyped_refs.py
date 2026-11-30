"""Milestone 2 experiment - reference lists typed by hand (src/handtyped_refs.py).

Synthetic lists in the forms found in the 81 publications of the source scan.

    python -m unittest src/tests/m2/test_handtyped_refs.py
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # src/

import handtyped_refs as h  # noqa: E402

DOC = "\\documentclass{article}\\begin{document}\nBody text.\n%s\n\\end{document}"


def keys_and_titles(text: str):
    rows = h.parse_list(DOC % text)
    return [r["citation_key"] for r in rows], [r["title"] for r in rows]


class FindListTest(unittest.TestCase):
    def test_heading_and_end(self):
        found = h.find_list(DOC % "\\section*{References}\n[1] A. Smith, Title one, J. 1 (2001).\n"
                                  "\\appendix\n\\section{Proofs} 1. Not a reference 2020.")
        self.assertEqual(found[0], "\\section*{References}")
        self.assertIn("Title one", found[1])
        self.assertNotIn("Proofs", found[1])

    def test_bold_heading(self):
        found = h.find_list(DOC % "\\noindent\\textbf{References:} \\small{Casey 2016, ApJ, 824, 36}")
        self.assertTrue(found[1].lstrip().startswith("\\small"))

    def test_last_heading_of_the_body(self):
        text = "\\documentclass{article}\\newcommand{\\x}{\\section*{References}}\\begin{document}" \
               "\\section{Related references} x \\section*{References}\n[1] B 2020, J.\\end{document}"
        self.assertIn("[1] B 2020", h.find_list(text)[1])

    def test_environment_defined_in_the_preamble(self):
        text = ("\\documentclass{article}\\newenvironment{References}{\\par\\noindent\\textbf{\\large References}"
                "\\begin{list}{}{}}{\\end{list}}\\begin{document}Body\n\\begin{References}\n"
                "\\item Smith, J. (2020). A first title. J. 1.\n\\item Doe, A. (2021). A second title. J. 2.\n"
                "\\end{References}\\end{document}")
        found = h.find_list(text)
        self.assertEqual(found[0], "\\begin{References}")
        self.assertEqual(len(h.split_entries(found[1])[0]), 2)

    def test_no_heading(self):
        self.assertIsNone(h.find_list(DOC % "Nothing here."))


class StylesTest(unittest.TestCase):
    def style(self, text: str):
        found = h.find_list(DOC % text)
        pieces, style = h.split_entries(found[1])
        return style, [raw for _, raw in pieces]

    def test_numbered_brackets(self):
        style, raws = self.style("\\section*{References}\n\n[1] Caves, C.M. (2002). Quantum probabilities. "
                                 "\\textit{Phys. Rev. A} \\textbf{65}.\n\n[2] Hall, B.C. (2013) \\textit{Quantum Theory.} "
                                 "Springer.\n\n[3] Helland, I.S. (2021) Epistemic Processes. Springer.")
        self.assertEqual(style, "numbered")
        self.assertEqual(len(raws), 3)
        self.assertTrue(raws[0].startswith("Caves"))

    def test_numbered_on_one_line(self):
        style, raws = self.style("\\subsection*{References}\n[1] Skidmore et al. 2015, RAA, 15, 1945 [2] Baldry et al. "
                                 "2008, MNRAS, 388, 945 $\\bullet$ [3] Read et al. 2017, MNRAS, 467, 2019")
        self.assertEqual(style, "numbered")
        self.assertEqual([r.split()[0] for r in raws], ["Skidmore", "Baldry", "Read"])

    def test_numbered_with_dots_and_noindent(self):
        style, raws = self.style("\\section*{References}\n\\noindent 1. Spiegelhalter D. The Art of Statistics. 2019. \\\\\n"
                                 "\\noindent 2. Wasserstein RL. The ASA's Statement. 2016. \\\\")
        self.assertEqual(style, "numbered")
        self.assertEqual(len(raws), 2)
        self.assertTrue(raws[1].startswith("Wasserstein"))

    def test_bold_numbers_and_semicolons(self):
        style, raws = self.style("\\section*{References}\n{\\footnotesize\n{\\bf [1]} Skillman et al. 2017, ApJ, 837:102;\n"
                                 "{\\bf [2]} Gallart et al. 2024, A\\&A, 687:A168;\n{\\bf [3]} Brown et al. 2009, ApJSS, 184:152;}")
        self.assertEqual(style, "numbered")
        self.assertEqual(raws[2], "Brown et al. 2009, ApJSS, 184:152")

    def test_items_and_lyxlist_labels(self):
        style, raws = self.style("\\section*{References}\n\\begin{lyxlist}{XXX}\n\\item [{Abramsky,}] S., and A. Brandenburger "
                                 "(2011). ``The sheaf-theoretic structure.'' \\emph{NJP} 13.\n\\item [{Barandes,}] J. A. (2025). "
                                 "``Indivisible Stochastic Processes.'' arXiv.\n\\end{lyxlist}")
        self.assertEqual(style, "item")
        self.assertTrue(raws[0].startswith("Abramsky, S., and A. Brandenburger"))

    def test_item_numbers_are_dropped(self):
        style, raws = self.style("\\section*{References}\n\\begin{list}{}{\\setlength{\\leftmargin}{2em}}\n"
                                 "\\item[1.] He, K. \\emph{Deep Residual Learning}. CVPR, 2016.\n"
                                 "\\item[2.] Vaswani, A. \\emph{Attention Is All You Need}. NeurIPS, 2017.\n\\end{list}")
        self.assertEqual(style, "item")
        self.assertTrue(raws[0].startswith("He, K."))

    def test_pandoc_anchors(self):
        keys, titles = keys_and_titles(
            "\\section*{References}\n\\hypertarget{refs}{}\n\\begin{CSLReferences}{1}{0}\n"
            "\\leavevmode\\vadjust pre{\\hypertarget{ref-barnes1986}{}}Barnes, J. \\& Hut, P. (1986). \\emph{A hierarchical "
            "force-calculation algorithm}. Nature, 324, 446.\n\n"
            "\\leavevmode\\vadjust pre{\\hypertarget{ref-smith2020}{}}Smith, A. (2020). \\emph{Another title here}. J. 1.\n"
            "\\end{CSLReferences}")
        self.assertEqual(keys, ["ref-barnes1986", "ref-smith2020"])
        self.assertEqual(titles[0], "A hierarchical force-calculation algorithm")

    def test_bullets(self):
        style, raws = self.style("\\noindent\\textbf{References:} \\small{Bartelmann, M. \\& Schneider, P. 2001, Phys. Rep., "
                                 "340, 291 $\\bullet$ Bonavera, L., et al. 2021, A\\&A, 656, A99 $\\bullet$ Cueli, M.M., et al. "
                                 "2024a, A\\&A, 686, A190}")
        self.assertEqual(style, "bullet")
        self.assertEqual(raws[-1], "Cueli, M.M., et al. 2024a, A\\&A, 686, A190")

    def test_alpha_labels(self):
        keys, _ = keys_and_titles("\\section{References}\n\\noindent [Ati71]\\, M. Atiyah --- {\\it Riemann Surfaces and Spin "
                                  "Structures} --- Ann. Sci. ENS {\\bf 4} (1971), 47-62.\n\n\\noindent [Bar11]\\, C. Bar --- "
                                  "{\\it Spin Geometry} --- Lecture notes (2011).")
        self.assertEqual(keys, ["Ati71", "Bar11"])

    def test_paragraphs_apa(self):
        style, raws = self.style("\\section{References}\n\nAdair JG (1984) The Hawthorne effect: A reconsideration of the\n"
                                 "methodological artifact. J Appl Psychol 69(2):334--345.\n\nBaars BJ (1988) A cognitive theory "
                                 "of consciousness. Cambridge\nUniversity Press, Cambridge\n\n\\textbf{Further reading}\n\n"
                                 "Bell A (1984) Language style as audience design. Lang Soc 13(2):145--204.")
        self.assertEqual(style, "paragraph")
        self.assertEqual([r.split()[0] for r in raws], ["Adair", "Baars", "Bell"])  # the sub-heading is dropped

    def test_separator(self):
        style, raws = self.style("\\section*{References}\nAmaro-Seoane, P., et al. 2023, Living Reviews in Relativity, 26, 1 - "
                                 "Babak, S., et al. 2017, PhRv, D95, 103012 -  Korol, V., et al. 2017, MNRAS, 470, 1894")
        self.assertEqual(style, "separator")
        self.assertEqual(len(raws), 3)

    def test_macro(self):
        keys, titles = keys_and_titles(
            "\\centerline{\\bf References}\n\\def\\ref#1#2{{\\noindent {[#1]} \\hangindent=20pt #2\\smallskip}}\n"
            "\\ref{1}{Billingsley, P. (1961).\n{\\sl Statistical Inference for Markov Processes.}\nUniversity of Chicago press.}\n"
            "\\ref{2}{Billingsley, P. (1968).\n{\\sl Convergence of Probability Measures.}\nWiley, New York.}")
        self.assertEqual(len(keys), 2)
        self.assertEqual(keys, ["billingsley1961", "billingsley1968"])

    def test_not_a_list(self):
        found = h.find_list(DOC % "\\section*{References}\nBibliography to be completed.")
        self.assertEqual(h.split_entries(found[1])[0], [])


class RowsTest(unittest.TestCase):
    def test_fields(self):
        rows = h.parse_list(DOC % "\\section*{References}\n\n[1] Vaswani, A., Shazeer, N. (2017). Attention is all you need. "
                                  "\\emph{NeurIPS}. arXiv:1706.03762\n\n[2] Hinton, G. (2015). Distilling the knowledge. arXiv.")
        self.assertEqual(rows[0]["citation_key"], "vaswani2017")
        self.assertEqual(rows[0]["title"], "Attention is all you need")
        self.assertEqual(rows[0]["year"], 2017)
        self.assertEqual(rows[0]["url"], "https://arxiv.org/abs/1706.03762")

    def test_short_astronomy_form(self):
        rows = h.parse_list(DOC % "\\section*{References}\nAndrews et al. 2018, ApJL 869, L41 $\\bullet$ Corbel \\& Fender 2002, "
                                  "ApJL, 573, L35 $\\bullet$ Casey 2016, ApJ, 824, 36")
        self.assertEqual([r["authors"] for r in rows], [["Andrews"], ["Corbel", "Fender"], ["Casey"]])
        self.assertEqual([r["citation_key"] for r in rows], ["andrews2018", "corbel2002", "casey2016"])

    def test_same_author_and_year_get_suffixes(self):
        rows = h.parse_list(DOC % "\\section*{References}\n\n[1] Cox, D. R. (1958a). Some problems. Ann. Math. Statist.\n\n"
                                  "[2] Cox, D. R. (1958b). Other problems. Ann. Math. Statist.\n\n"
                                  "[3] Cox, D. R. (1958). A third one. Ann. Math. Statist.\n\n[4] Cox, D. R. (1958). A fourth. J.")
        self.assertEqual([r["citation_key"] for r in rows], ["cox1958a", "cox1958b", "cox1958", "cox1958_2"])

    def test_structured_sources_are_not_hand_typed(self):
        self.assertFalse(h.is_handtyped("\\begin{thebibliography}{9}\\bibitem{a} A.\\end{thebibliography}"))
        self.assertFalse(h.is_handtyped("text", {"refs.bib": "@article{a}"}))
        self.assertFalse(h.is_handtyped("text", None, ["main.bbl"]))
        self.assertTrue(h.is_handtyped("\\section*{References} [1] A. B 2020."))


if __name__ == "__main__":
    unittest.main()
