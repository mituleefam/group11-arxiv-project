# arXiv Project (Group 11)

Code of the three milestones of the Introduction to Data Science project:

1. **Crawling**: the LaTeX sources of every version of the papers in an assigned arXiv ID range, their
   metadata, and their references from Semantic Scholar.
2. **Parsing and standardization**: the crawled sources turned into three Parquet tables (`elements`,
   `hierarchy`, `bibtex`).
3. **Reference matching**: each BibTeX entry matched with the crawled reference it cites, scored with MRR@5.

**Report (Jupyter Book):** <https://mituleefam.github.io/group11-arxiv-project-jupyter-book/>, built from
its own repository, [group11-arxiv-project-jupyter-book](https://github.com/mituleefam/group11-arxiv-project-jupyter-book).

```
src/
├── main.py, discovery.py, metadata.py,       Milestone 1: the crawler
│   downloader.py, extractor.py, references.py,
│   rate_limiter.py, checkpoint.py, common.py
├── chunked_crawl.py, snapshot.py             Milestone 1: whole ranges in steps, backups to Google Drive
├── validate.py, corpus_statistics.py,        Milestone 1: checks, statistics, benchmark
│   benchmark.py, benchmark_runs.py, group_benchmark.py, ...
├── pipeline_m2.py, gatherer.py, cleaner.py,  Milestone 2: the parser
│   hierarchy.py, reference_parser/, ...
├── validate_m2.py, statistics_m2.py, benchmark_m2.py   Milestone 2: checks, statistics, benchmark
├── m3/                                       Milestone 3: data, labels, features, models, export
├── tests/m1, tests/m2, tests/m3              offline tests
└── requirements.txt
docs/                                         details of each milestone (see section 6)
environment.yml                               conda environment
```

## 1. Setup

Python 3.11 (3.10+ works). Run every command from the repository root.

```bash
git clone https://github.com/mituleefam/group11-arxiv-project.git
cd group11-arxiv-project

# either conda
conda env create -f environment.yml
conda activate arxiv

# or pip
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r src/requirements.txt
```

Optional:

- `S2_API_KEY`: a Semantic Scholar API key. With it the references stage sends 1 request per second;
  without it, one every 3.1 s. Put it in an environment variable (on Colab, in *Secrets*); never commit it.
- `kagglehub` (preinstalled on Colab, otherwise `pip install kagglehub`): reads arXiv's metadata snapshot on
  Kaggle for the submission dates of cited papers (`ref_dates_kaggle.py`) and the assigned ID lists
  (`assigned_ids.py --download`).

Offline tests (no network, a few seconds each):

```bash
python -m unittest discover -s src/tests/m1 -p "test_*.py"
python -m unittest discover -s src/tests/m2 -p "test_*.py"
python -m unittest discover -s src/tests/m3 -p "test_*.py"
```

## 2. Milestone 1: crawling

### 2.1. One range

The range is written as the four columns of the registration sheet (`start_month start_id end_month
end_id`) or as two IDs. `DATA_DIR` is any folder outside the repository.

```bash
python src/main.py --range 2026-04 05535 2026-04 10534 --data-dir DATA_DIR
python src/main.py --start 2604.05535 --end 2604.10534 --data-dir DATA_DIR            # same range
python src/main.py --start 2604.05535 --end 2604.10534 --data-dir DATA_DIR --limit 10 # trial on 10 IDs
```

The stages run in order: **discovery** (which IDs exist and how many versions each has), **metadata**,
then **download** and **references** at the same time (they call different servers, each with its own
rate limit). Failed items are retried in passes at the end. Re-running the same command is safe: it
continues where it stopped and never overwrites finished work.

| Argument | Meaning |
| --- | --- |
| `--range M1 ID1 M2 ID2` / `--start ID --end ID` | The ID range (may span several months). |
| `--data-dir DIR` | Root folder of the corpus, working files and logs (default `data`). |
| `--stages LIST` | Subset of `discovery,metadata,download,references` (discovery must have run once). |
| `--limit N` | Trial run on the first N IDs. |
| `--retry-passes N` | Retry passes for what failed (default 2). |
| `--max-wait-minutes N` | Stop with exit code 3 after N minutes of continuous arXiv refusals (default 30). |
| `--no-arxiv-dates` | Do not ask arXiv for the dates of cited papers; fill them in with `ref_dates_kaggle.py`. |

`src/downloader.py --data-dir DIR` and `src/references.py --data-dir DIR` also run alone (`--ids`, `--limit`;
`references.py --retry not_found,unavailable` crawls those statuses again).

### 2.2. Dates of cited papers, checks and statistics

```bash
# submission dates of the cited arXiv papers from Kaggle instead of the arXiv API
python src/ref_dates_kaggle.py --data-dir DATA_DIR --download

# every ID of the assigned range, then the validation (no network) and the statistics
python src/assigned_ids.py --start 2604.05535 --end 2604.10534 --out assigned_ids.txt --download
python src/validate.py --data-dir DATA_DIR --assigned-ids assigned_ids.txt --finished
python src/corpus_statistics.py --data-dir DATA_DIR --assigned-ids assigned_ids.txt
```

`validate.py` writes `logs/validation_report.csv` (`PASS` / `WARN` / `PENDING` / `FAIL` per check) and
`corpus_statistics.py` writes `logs/summary_statistics.csv`.

### 2.3. Benchmark

The benchmark runs on Google Colab, CPU-only (see section 5). `benchmark.py` runs any command and samples
its RAM, disk use and wall time:

```bash
python src/benchmark.py --data-dir DATA_DIR --interval 2 --disk-interval 300 --heartbeat-seconds 60 \
    -- python src/main.py --start 2604.05535 --end 2604.10534 --data-dir DATA_DIR
python src/benchmark_runs.py --logs-dir DATA_DIR/logs        # every run, cut-off runs marked
python src/per_paper_benchmark.py --output-root SAMPLE_DIR --ids 2604.05535 2604.05600   # one paper alone, from scratch
```

### 2.4. Several ranges in steps (how the group's benchmark was run)

A whole range takes several hours, longer than a Colab runtime can be counted on, and Google Drive is
too slow to crawl on. `chunked_crawl.py` keeps each range's data on the runtime's disk, crawls it in
steps of `chunk_size` papers, each step under `benchmark.py`, and after every step saves what changed as
one `.tar.gz` in `backup_dir` (on Drive). On a new runtime the same command restores the folders and
goes on with the step that was cut off. The ranges run one after the other (one crawler at a time).

```json
{"chunk_size": 1000, "kaggle_dates": true, "max_wait_minutes": 30,
 "runs": [{"name": "R1", "start": "2604.05535", "end": "2604.10534",
           "data_dir": "/content/m1/R1",
           "backup_dir": "/content/drive/MyDrive/m1_backups/R1"}]}
```

```bash
python src/chunked_crawl.py plan.json                  # crawl, or resume after a dead runtime
python src/chunked_crawl.py plan.json --restore-only   # only restore the folders from the backups
python src/group_benchmark.py R1=/content/m1/R1 R2=/content/m1/R2 --one-machine --out GROUP_REPORT
```

Exit codes: 0 every range complete; 4 something still left (run again 1–2 hours later); 3 arXiv kept
refusing; 130 stopped by the user; 1 a step kept failing or a backup failed.

Optional routes for arXiv requests, all sharing the same rate limiter, are turned on by environment
variables: `ARXIV_PROXIES` (Webshare proxies), a WARP SOCKS5 proxy on `127.0.0.1:40000`, and
`AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` (AWS API Gateway). See `docs/m1_crawler.md` section 3.11.

More on Milestone 1: [`docs/m1_crawler.md`](docs/m1_crawler.md) (design and the reasons behind it) and
[`docs/m1_logs_validation.md`](docs/m1_logs_validation.md) (output layout, every log column, rate
limits, how to read the validation, statistics and benchmark).

## 3. Milestone 2: parsing and standardization

`src/pipeline_m2.py` turns a Milestone 1 data folder into three Parquet tables:

| Table | One row per |
| --- | --- |
| `tables/elements/` | distinct element of a paper across its versions: `element_id`, `arxiv_id`, `kind`, `content` |
| `tables/hierarchy/` | node-parent edge of a version: `arxiv_id`, `version`, `element_id`, `parent_id` |
| `tables/bibtex/` | reference after deduplication: `arxiv_id`, `citation_key`, `entry_type`, `title`, `authors`, `year`, `doi`, `journal`, `url` |

Keep `DATA_DIR` on a local disk (on Colab, under `/content`).

### 3.1. One range

```bash
# 1. Add the .bbl files missing from a corpus crawled before .bbl files were kept (the first command sends nothing)
python src/fetch_bbl.py --data-dir DATA_DIR --dry-run
python src/fetch_bbl.py --data-dir DATA_DIR

# 2. Trial on 5 papers
python src/pipeline_m2.py --data-dir DATA_DIR --test --workers 2 --force
python src/validate_m2.py --data-dir DATA_DIR --limit 5 --require-parquet

# 3. The whole range under the benchmark (benchmark_m2.py starts pipeline_m2.py itself)
python src/benchmark_m2.py --data-dir DATA_DIR --workers 2 --force --environment google_colab --cpu-only-declared

# 4. Checks and statistics
python src/validate_m2.py --data-dir DATA_DIR --require-parquet
python src/reference_parser/reference_stats.py --data-dir DATA_DIR
python src/statistics_m2.py --data-dir DATA_DIR --counterfactual-parquet
```

To parse without the benchmark, step 3 is `python src/pipeline_m2.py --data-dir DATA_DIR --workers 2`.
`pipeline_m2.py` skips papers already parsed by the same code; `--force` parses them all again.

### 3.2. Several ranges

Run section 3.1 on each range's folder, then merge the tables under the benchmark and aggregate:

```bash
python src/benchmark.py --data-dir MERGED/tables --output-dir MERGED/export_logs --interval 0.5 -- \
    python src/pipeline_m2.py --data-dir DIR_1 DIR_2 DIR_3 DIR_4 DIR_5 --export-only --out MERGED/tables
python src/group_benchmark.py --m2 R1=DIR_1 R2=DIR_2 R3=DIR_3 R4=DIR_4 R5=DIR_5 \
    --expected-per-member 5000 --tables-dir MERGED/tables \
    --export-summary MERGED/export_logs/performance_summary_<run_id>.json --out MERGED/group_report
```

`group_benchmark.py --m2` adds up the wall times of the ranges and of the merge, keeps the highest RAM
peak, measures the size of the merged tables and recomputes the deduplication rates from the summed counts.
`MERGED/tables` holds the group's three Parquet tables.

### 3.3. Output and further reading

| Path in `DATA_DIR` | Content |
| --- | --- |
| `corpus/<yymm-id>/parsed/` | `elements.json`, `hierarchy.json`, `bibtex.json`, `cite_rename_map.json`, `gathering.json` |
| `tables/` | the three Parquet tables and `tables.json` (row counts and sizes) |
| `logs/parse_log.csv` | one row per paper and run |
| `logs/validation_report_m2.csv` | every check of `validate_m2.py`: `PASS`, `WARN` or `FAIL` |
| `logs/performance_log_m2.csv` | wall time, peak RAM and Parquet size of each benchmark run |
| `logs/reference_log.csv` | per paper: BibTeX rows before and after deduplication, keys renamed |
| `logs/summary_statistics_m2.csv` | the numbers of the report |

- [`docs/m2_references.md`](docs/m2_references.md): `\bibitem`, `.bib` and `.bbl` to BibTeX rows,
  deduplication, `\cite` renames, and why some references come from a `.bbl`.
- [`docs/m2_bib_core_validation.md`](docs/m2_bib_core_validation.md): the faster `.bib` reader and its check
  against the first official run.
- [`docs/m2_dedup_validation.md`](docs/m2_dedup_validation.md): validation, statistics and benchmark.
- `src/audit_m2_warnings.py` and `src/diagnose_m2_warnings.py --data-dir DATA_DIR` group the `WARN` rows and
  collect the evidence of each case, without changing anything.
- [`docs/m2_handtyped_refs.md`](docs/m2_handtyped_refs.md): an experiment apart from the pipeline that reads
  the reference lists 81 publications type by hand (it does not change the tables).

## 4. Milestone 3: reference matching

`src/m3/` matches each BibTeX entry of Milestone 2 with the reference (arXiv ID) of the same publication
crawled in Milestone 1. For every entry the model ranks the references of its publication and keeps the 5
best; the metric is MRR@5. No outside API is called and no pretrained model is used.

### 4.1. Run order

`M2_TABLES` is the `tables/` folder of `pipeline_m2.py`, `M1_DATA_DIR` one or more Milestone 1 data
folders, `WORK` the folder where every Milestone 3 file is written. `openpyxl` (optional) writes the
labelling sheet as `.xlsx` instead of CSV.

```bash
# 1. Clean the data, build the candidate pairs
python src/m3/m3_data.py --tables M2_TABLES --data-dir M1_DATA_DIR [M1_DATA_DIR ...] --out WORK
python src/m3/candidates.py --work WORK

# 2. Labels: choose the manual publications, fill in the sheet of each member, then read it back
python src/m3/select_manual.py --work WORK --data-dir M1_DATA_DIR [M1_DATA_DIR ...]
python src/m3/label_sheet.py export --work WORK --picks WORK/manual_pick.csv --labeler NAME --range RANGE
python src/m3/label_sheet.py import --work WORK --sheet WORK/label_sheet_NAME.xlsx --labeler NAME
python src/m3/auto_label.py --work WORK
python src/m3/merge_labels.py --work WORK --suspects WORK/suspect_auto_labels.csv

# 3. Split: each range gives 1 manual + 1 automatic publication to test, and 1 + 1 to valid
python src/m3/split.py --labels WORK/labels.csv --seed 11 --per-range \
    --stats WORK/split_rankable.csv --out WORK/splits.json

# 4. Features, model (cross-validation on train), predictions, MRR@5 on valid
python src/m3/features.py --work WORK
python src/m3/feature_report.py --work WORK --part train
python src/m3/modeling/train.py --work WORK
python src/m3/modeling/predict.py --work WORK
python src/m3/modeling/evaluate.py --work WORK

# 5. Analysis, and the test set (only once the features and the model are fixed)
python src/m3/modeling/ablation.py --work WORK
python src/m3/modeling/ablation.py --work WORK --combos
python src/m3/modeling/errors.py --work WORK
python src/m3/modeling/evaluate.py --work WORK --part test

# 6. The Hugging Face tables and their checks
python src/m3/export_hf.py --out HF_DIR --m1-data-dir M1_DATA_DIR [M1_DATA_DIR ...] \
    --m2-tables M2_TABLES --predictions WORK/predictions.parquet
python src/m3/validate_m3.py --dir HF_DIR
```

`python src/m3/pipeline_m3.py --tables M2_TABLES --data-dir M1_DATA_DIR [...] --work WORK` runs steps 1, 3
and 4 in one command (without `feature_report.py`); the labels of step 2 must be in `WORK` by then
(`--from STEP` starts later).

The analysis with figures is in two notebooks that read `WORK`:
[`src/m3/notebooks/m3_features_model.ipynb`](src/m3/notebooks/m3_features_model.ipynb) (features and models)
and [`src/m3/context/notebooks/m3_context_model.ipynb`](src/m3/context/notebooks/m3_context_model.ipynb)
(an experiment that matches from the citation context only).

### 4.2. Labels

A **label is a matched (entry, reference) pair**. `labels.csv` has one row per decided entry: `arxiv_id`,
`citation_key`, `label_ref_arxiv_id` (empty when the entry has no reference), `is_match`, `source`
(`manual` / `auto`), `labeler`, `note`, `range`. Only the `is_match = true` rows are used for training and
for MRR@5; the others stay for the `predictions` table.

| | Publications | Labels |
| --- | --- | --- |
| manual (5 per member) | 25 | 1,011 |
| automatic (500 per member, rules R1 same arXiv ID, R2 same DOI, R3 same title, R4 close title) | 2,500 | 62,601 |

Measured on the manual labels of the 4 ranges never used to tune them, the rules have precision 0.999 and
recall 0.987. The labellers saw the hints of the exact rules, so this may be slightly optimistic.

### 4.3. Features

31 features per (entry, candidate) pair; 26 remain after dropping redundant ones, and the final model uses 17.

| Group | Final features | Idea |
| --- | --- | --- |
| link | `id_match`, `doi_match`, `entry_has_id`, `entry_has_doi` | near-certain evidence, when the entry writes an identifier |
| title | `title_jacc3`, `title_tfidf`, `entry_title_missing` | the strongest signal; robust to spelling, rare words weigh more |
| author | `first_author_match`, `author_jacc`, `author_overlap`, `entry_authors_missing`, `entry_authors_group` | separates papers with close titles |
| year | `year_gap`, `year_missing` | the right paper is usually 0–1 year apart |
| venue | `venue_sim` | secondary signal |
| context | `title_gap_best`, `author_rank` | ranking needs a comparison with the other candidates of the entry |

### 4.4. Results

The model is LightGBM `lambdarank` trained with the link features of half of the entries masked
(`lgbm_m50`). It is chosen by 5-fold cross-validation by publication on train, because every scorer reaches
1.000 on valid.

| MRR@5 | Hard entries, no link (CV on train, 3,119 entries) | Test (346 entries) |
| --- | --- | --- |
| rules baseline | 0.8670 | 0.9986 |
| title baseline | 0.8670 | 0.9908 |
| **LightGBM (chosen)** | **0.9849** | **1.0000** |

"Hard" means the right pair does not have an identical title; "no link" hides every arXiv ID and DOI. The
test score is close to 1 for every scorer, since most labels come from the rules; `docs/m3_model.md`
explains why.

## 5. Running on Google Colab

The statements ask for the benchmarks on a Colab CPU-only runtime. The commands above run unchanged in
Colab cells (prefix them with `!`):

```python
# Runtime -> Change runtime type -> CPU
from google.colab import drive, userdata
import os
drive.mount("/content/drive")
os.environ["S2_API_KEY"] = userdata.get("S2_API_KEY")   # optional, stored in Colab Secrets
!git clone https://github.com/mituleefam/group11-arxiv-project.git /content/group11-arxiv-project
%cd /content/group11-arxiv-project
!pip install -q -r src/requirements.txt
```

- Keep `DATA_DIR` under `/content`, not on Drive: Drive is very slow with the many small files of a corpus.
- A runtime can stop at any time and `/content` is lost with it. Back the folder up to Drive and restore it
  on a new runtime:

  ```bash
  python src/snapshot.py save    --data-dir /content/data --backup-dir /content/drive/MyDrive/<folder>
  python src/snapshot.py restore --data-dir /content/data --backup-dir /content/drive/MyDrive/<folder>
  ```

  Each `save` writes only what changed since the previous one. For Milestone 1, `chunked_crawl.py`
  (section 2.4) does this by itself after every step.
- Before closing the runtime, `drive.flush_and_unmount()` makes sure every backup has reached Drive.

## 6. Documentation and report data

| Document | Content |
| --- | --- |
| [`m1_crawler.md`](docs/m1_crawler.md) | the crawler's design, the techniques used and the reasons behind them |
| [`m1_logs_validation.md`](docs/m1_logs_validation.md) | output layout, log columns, rate limits, validation, statistics, benchmark |
| [`m2_references.md`](docs/m2_references.md) | references: `\bibitem`, `.bib`, `.bbl`, deduplication, `\cite` renames |
| [`m2_bib_core_validation.md`](docs/m2_bib_core_validation.md) | the faster `.bib` reader and its validation |
| [`m2_dedup_validation.md`](docs/m2_dedup_validation.md) | Milestone 2 validation, statistics and benchmark |
| [`m2_handtyped_refs.md`](docs/m2_handtyped_refs.md) | experiment: reference lists typed by hand |
| [`m3_data_candidates.md`](docs/m3_data_candidates.md) | loading and cleaning the data, the m×n candidate pairs, the split |
| [`m3_labeling.md`](docs/m3_labeling.md) | label format, manual labelling, the automatic rules R1–R4 and their quality |
| [`m3_features.md`](docs/m3_features.md) | the 31 features with their justification, the analysis, the selection 31 → 26 → 17 |
| [`m3_model.md`](docs/m3_model.md) | models compared, choice by cross-validation, results, error analysis, limitations |
| [`m3_hf_export.md`](docs/m3_hf_export.md) | the Hugging Face dataset: export, checks, publishing |
| [`m3_context.md`](docs/m3_context.md) | experiment: matching from the citation context only |

The Jupyter Book reads small aggregated tables (counts, sizes, statuses, timings; no LaTeX text) from the
book repository's `data/m1/` and `data/m2/`. The crawled data, the tables and the logs never go into this
repository.

```bash
python src/export_report_data.py R1=DIR_1 R2=DIR_2 R3=DIR_3 R4=DIR_4 R5=DIR_5 --one-machine \
    --assigned-ids R1=ids_1.txt R2=ids_2.txt R3=ids_3.txt R4=ids_4.txt R5=ids_5.txt --out <book>/data/m1
python src/export_report_data_m2.py R1=DIR_1 R2=DIR_2 R3=DIR_3 R4=DIR_4 R5=DIR_5 \
    --merged MERGED --out <book>/data/m2
```
