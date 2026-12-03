# BibTeX core optimization — validation record

## Scope and behavior

Baseline: `m2/bib-dung`, commit `3a68993f6ca3c011d9c98d632ef2fa8d0f9e2789`. Option B builds a unified citation index, avoids repeated full scans for crossref parents, and avoids materializing unused entry bodies/field dictionaries. B+4 Core adds adaptive parentheses indexing, deterministic cycle handling and conservative inline entry detection. Cycle edges do not inherit metadata; acyclic children can still inherit from the original fields of their parent in a cycle. An entry-like expression inside a confidently parsed single-line field is treated as literal text. Recovery for ambiguous multiline fields, malformed source and `@comment` is preserved. The parentheses index has a bounded-token fallback; the inline detector also has a size limit. These are limitations, not claims of complete BibTeX conformance.

Publication-scoped cache experiments (eager and planned) remain on the separate local `m2/bib-opt-plus` branch, not enabled in this candidate: measured wall time improved on a targeted sample but RSS increased, and planned admission incurred extra reads/hashing. No global cache is used.

## Evidence before integration

* Windows regression suite: 227/227. Linux regression suite: 227/227.
* Synthetic three-way ABCCBA benchmark (48 runs): six performance scenarios preserve output, statistics and warnings; cycle and inline-fake fixtures match their intentionally revised expected output. Representative medians: crossref 3.8933 s (baseline) vs 0.8769 s (core); broken parentheses 0.9756 s vs 0.0248 s; parse-all 0.2244 s vs 0.2333 s. These are synthetic parser measurements, not pipeline speedups.
* Windows worker stress test: 24 runs, 192 parsing tasks, 1/2/4/8 workers. Core sampled peak process-tree RSS was 134.00/244.42/453.44/729.40 MiB vs baseline 181.51/328.01/576.62/857.39 MiB. Option B had lower RSS than core in these tests. Not a full pipeline scalability test.
* Colab STEP 27: targeted 105-paper sample of Thu's range, CPU-only declared, 2 workers; six runs ABCCBA. Median wall time: baseline 91.246 s, Option B 86.846 s, core 86.1435 s. Median of sampled peak tree RSS: 855.71875, 850.37305, 844.50977 MiB respectively. All six runs completed 105 papers, all 420 compared JSON file hashes per run matched official output (2,520 comparisons, not unique files). Compared parse statistics also matched. No changed outputs in this sample. Source artifact hashes and six core file hashes were verified against the Windows evidence.
* Earlier Option B validation on Quan's 5,000 papers matched 20,000 compared output hashes, but this was not a B+4 Core run. Do not extrapolate that result to core or the entire corpus.

Evidence names: `m2_bplus_step24_evidence_20261130_101910_051435.zip`, `m2_bplus_step25_26_evidence_20261130_102436_086776.zip`, `m2_bplus_core_step27_evidence.zip`.

RSS is sampled process-tree RSS (shared pages can be counted more than once; transient peaks can be missed). Two runs per configuration and a nonrepresentative targeted sample do not establish statistical significance. No general speedup or RAM reduction across 25,000 papers has been measured yet. Full benchmark must use the integrated commit and audit any output differences; a matching hash for the four selected JSON outputs is not proof of all possible downstream behavior. M3 compatibility and report updates remain pending.

## Integrated code and full benchmark

- Integrated source commit: `607d56c9817fca67eb742a63174888e0aef5a974` (`m2/bib-opt-plus-core`, merged into `main`), remote verified in STEP 29R evidence `m2_core_step29_evidence_20261130_040446_101582.zip`. The Milestone 2 modules on `main` are identical to this commit.
- Integration tests: 227/227 before merge, 249/249 after merge (including 22 handtyped-reference tests); all six core source hashes preserved.
- Full benchmark: the five ranges (25,000 publications) were parsed with this commit on 30/11/2026, on Colab CPU-only, one range after another with `benchmark_m2.py --force --workers 2`, followed by the measured `pipeline_m2.py --export-only` merge and `group_benchmark.py --m2` (the commands of README section 3). Every range has the same number of elements, tree edges and BibTeX entries as the first official run (tag `m2-final`), and the same validation results. The only byte-level difference is in `bibtex.json` of 2511.22344, where three `journal` fields that the old reader left as raw `@String` macros are now expanded. The measurements are in chapter 13 of the Jupyter Book.
