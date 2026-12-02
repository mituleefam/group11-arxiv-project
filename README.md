# arXiv Project (Group 11)

Milestone 1 is the crawler described from here to section 7. Milestone 2, which
parses the crawled corpus into tables, is in [section 8](#8-milestone-2-parsing-and-standardization).
Milestone 3, which matches the BibTeX entries with the crawled references, is in
[section 10](#10-milestone-3-reference-matching).

## Milestone 1: the crawler


Crawls the arXiv papers of an assigned ID range: every version's LaTeX source
(`.tex`, `.bib` and `.bbl` only, figures removed), the paper metadata, and the reference
metadata from Semantic Scholar.

```
src/
├── main.py          pipeline entry point: discovery -> metadata -> (download || references)
├── discovery.py     resolve the assigned IDs and their versions with the arXiv API
├── metadata.py      metadata of every version
├── downloader.py    download the source of every version
├── extractor.py     detect the source format
├── checkpoint.py    per-version state for resuming
├── references.py    references from the Semantic Scholar Graph API 
├── rate_limiter.py  shared arXiv limiters: API 3 s apart on one connection, downloads in bursts
├── chunked_crawl.py whole ranges in steps on Colab, every step saved to Drive (group benchmark)
├── snapshot.py      incremental .tar.gz backups of a data folder, and their restore
├── assigned_ids.py  every ID of an assigned range, for validate.py --assigned-ids
├── common.py        data layout, status codes, manifest, CSV logs
├── m3/              Milestone 3: reference matching (see section 10)
├── notebooks/       Colab notebooks: the M1 crawl (trial and group run) and the M2 run
├── tests/           offline tests, one folder per milestone: m1/, m2/, m3/
└── requirements.txt
environment.yml      conda environment (installs src/requirements.txt)
book/                source of the Jupyter Book report (see section 9)
```

**Report (Jupyter Book):** <https://mituleefam.github.io/group11-arxiv-project-jupyter-book/>.
Its source is in [`book/`](book/), and [section 9](#9-report-jupyter-book) explains how to build it.

## 1. Setting up the environment

Python 3.11 is used (3.10+ works). Choose **one** of the two ways.

### Option A — conda

```bash
conda env create -f environment.yml
conda activate arxiv
```

### Option B — pip (`requirements.txt`)

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r src/requirements.txt
```

On Google Colab only the install line is needed:

```python
!git clone https://github.com/mituleefam/group11-arxiv-project.git
%cd group11-arxiv-project
!pip install -r src/requirements.txt
```

### Semantic Scholar API key (optional)

Without a key the references stage spaces its requests 3 s apart and often
receives HTTP 429; with a key it uses 1 request per second. **Never commit the
key.** Put it in an environment variable named `S2_API_KEY`:

```bash
export S2_API_KEY=...                         # Linux / macOS
set S2_API_KEY=...                            # Windows cmd
```

```python
# Colab: store it as a secret named S2_API_KEY, then
import os
from google.colab import userdata
os.environ["S2_API_KEY"] = userdata.get("S2_API_KEY")
```

## 2. Running the whole pipeline (`main.py`)

Run from the repository root. The stages run in this order:

1. **discovery**: which IDs of the range exist and how many versions each has;
2. **metadata**: `metadata.json` for every paper;
3. **download** and **references**, at the same time (they call different
   servers, each with its own rate limit).

```bash
# the four columns of the registration sheet: start_month start_id end_month end_id
python src/main.py --range <start_month> <start_id> <end_month> <end_id> --data-dir data

# For example:
python src/main.py --range 2026-04 05535 2026-04 10534 --data-dir data

# the same range written as two IDs
python src/main.py --start 2604.05535 --end 2604.10534 --data-dir data

# trial run on the first 10 IDs
python src/main.py --start 2604.05535 --end 2604.10534 --data-dir data --limit 10

# only some stages
python src/main.py --start 2604.05535 --end 2604.10534 --data-dir data --stages discovery,metadata
```

| Argument                                        | Default                                                | Meaning                                                                                                                           |
| ----------------------------------------------- | ------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------- |
| `--range START_MONTH START_ID END_MONTH END_ID` | —                                                      | The range as in the registration sheet, e.g. `2026-04 05535 2026-04 10534`. May span several months.                              |
| `--start ID` / `--end ID`                       | —                                                      | The same range as two IDs (`2604.05535` or `2026-04:05535`). Use either `--range` or `--start`/`--end`.                           |
| `--data-dir DIR`                                | `data`                                                 | Root folder of the corpus, working files and logs. Keep it outside the repository (e.g. on Google Drive); `data/` is git-ignored. |
| `--stages LIST`                                 | all                                                    | Comma-separated subset of `discovery,metadata,download,references`.                                                               |
| `--limit N`                                     | none                                                   | Trial run: only the first N IDs of the range.                                                                                     |
| `--batch-size N`                                | `100`                                                  | arXiv IDs per API call in discovery and metadata.                                                                                 |
| `--user-agent TEXT`                             | `NMKHDL-arxiv-crawler/1.0 (university course project)` | User-Agent header sent to arXiv.                                                                                                  |

**Interruptions.** Re-running the same command is safe and continues where it
stopped: finished IDs, versions and papers are skipped and never overwritten;
failed ones are tried again. `main.py` exits only when every selected stage has
finished, so after `[download] finished` it may still be waiting for the
references stage.

**The group's ranges on Colab (benchmark).** The Colab notebook
`src/notebooks/m1_crawl_group_colab.ipynb` (the official run; `src/notebooks/m1_crawl_trial_colab.ipynb`
runs the same steps on a short trial range, in a separate Drive folder) runs
`python src/chunked_crawl.py plan.json`: the ranges are crawled one after the
other, on the runtime's own disk (Google Drive is too slow for the crawler's
many small files), in steps of 1000 papers, each step under `benchmark.py`.
After every step `snapshot.py` saves what changed as one `.tar.gz` on Drive; on
a new runtime the same command restores the folders and goes on with the step
that was cut off. Failures of a step (a file arXiv cannot serve yet, a failed
batch) are left to a sweep of the whole range at the end. See the docstring of
`chunked_crawl.py` for the steps and exit codes.

## 3. Running a single stage

The discovery stage must have run once (it writes `work/paper_manifest.jsonl`,
which the other stages read).

| Stage           | Command                                                                                     |
| --------------- | ------------------------------------------------------------------------------------------- |
| Discovery       | `python src/main.py --start 2604.05535 --end 2604.10534 --data-dir data --stages discovery` |
| Metadata        | `python src/main.py --start 2604.05535 --end 2604.10534 --data-dir data --stages metadata`  |
| Source download | `python src/downloader.py --data-dir data`                                                  |
| References      | `python src/references.py --data-dir data`                                                  |

`downloader.py` options:

| Argument            | Meaning                                                                    |
| ------------------- | -------------------------------------------------------------------------- |
| `--data-dir DIR`    | Same folder as `main.py --data-dir`.                                       |
| `--ids ID [ID ...]` | Only these papers (they must be in the manifest), e.g. `--ids 2604.05700`. |
| `--limit N`         | Only the first N papers.                                                   |

`references.py` options:

| Argument            | Meaning                                                                                |
| ------------------- | -------------------------------------------------------------------------------------- |
| `--data-dir DIR`    | Same folder as `main.py --data-dir`.                                                   |
| `--ids ID [ID ...]` | Only these papers (no manifest needed).                                                |
| `--limit N`         | Only the first N papers.                                                               |
| `--retry STATUSES`  | Crawl again papers that ended with these final statuses, e.g. `not_found,unavailable`. |
| `--no-arxiv-dates`  | Skip the arXiv calls that fill `ref_submission_date` (filled on a later run).          |

## 4. Output

```
<data-dir>/
├── work/
│   ├── paper_manifest.jsonl     one record per ID: status and version list
│   ├── ref_arxiv_dates.json     cache of arXiv submission dates of cited papers
│   └── downloads/               temporary .part files while downloading (normally empty)
├── corpus/<yymm-id>/            e.g. corpus/2604-05535/
│   ├── metadata.json            title, authors, submission/revised dates, venue, per-version metadata
│   ├── versions.json            download state of every version
│   ├── v1/, v2/, ...            .tex/.bib/.bbl files with the archive's own sub-folders
│   ├── references_all.json      every reference returned by Semantic Scholar
│   └── references.json          references with an arXiv ID
└── logs/                        CSV logs, see below
```

## 5. Log tables

All logs are CSV files in `<data-dir>/logs/`, appended row by row (nothing is
lost if a run stops). Times are UTC ISO 8601, durations in seconds, sizes in bytes.

### `run_log.csv` — one row per stage and run

| Column                      | Meaning                                                                                   |
| --------------------------- | ----------------------------------------------------------------------------------------- |
| `run_id`                    | Start time of the run (groups the stages of one command).                                 |
| `stage`                     | `discovery`, `metadata`, `download` or `references`.                                      |
| `started_at`, `finished_at` | Wall-clock start and end of the stage.                                                    |
| `seconds`                   | Duration of the stage.                                                                    |
| `items`                     | IDs resolved (discovery), metadata files written (metadata) or papers given to the stage. |
| `note`                      | Warning or error, e.g. papers left incomplete.                                            |

### `arxiv_api_log.csv` — one row per arXiv API call

| Column                  | Meaning                                                                    |
| ----------------------- | -------------------------------------------------------------------------- |
| `time`                  | When the call finished.                                                    |
| `stage`                 | `discovery`, `metadata` or `ref_dates` (submission dates of cited papers). |
| `first_id`, `last_id`   | First and last ID of the batch.                                            |
| `requested`, `returned` | IDs asked and entries received.                                            |
| `attempts`              | HTTP attempts (retries included).                                          |
| `seconds`               | Duration of the call, waits included.                                      |
| `error`                 | Empty on success.                                                          |

### `download_log.csv` — one row per processed version

| Column                                                 | Meaning                                                                                                             |
| ------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------- |
| `time`                                                 | When the version was finished.                                                                                      |
| `arxiv_id`, `version`                                  | e.g. `2604.05535`, `v1`.                                                                                            |
| `status`                                               | `success`, `pdf_only`, `no_tex`, `not_found` (HTTP 404) or `failed` (retried on the next run).                      |
| `source_format`                                        | Detected format: `tar.gz`, `tar`, `gzip-tex`, `plain-tex`, `pdf`, `docx`, `postscript`, `zip`...                    |
| `http_status`                                          | Last HTTP status received.                                                                                          |
| `attempts`                                             | HTTP requests made (retries and resumed downloads included).                                                        |
| `download_seconds`, `extract_seconds`, `total_seconds` | Time spent downloading, extracting, and in total.                                                                   |
| `downloaded_bytes`                                     | Size of the file received from arXiv (compressed).                                                                  |
| `original_bytes`                                       | Total **uncompressed** size of every file in the source.                                                            |
| `image_bytes`                                          | Part of `original_bytes` that are figure files.                                                                     |
| `kept_bytes`                                           | Total size of the kept `.tex`/`.bib`/`.bbl` files (uncompressed, same basis as `original_bytes`).                          |
| `kept_files`, `tex_files`, `bib_files`                 | Number of kept files, of which `.tex` and `.bib`.                                                                   |
| `skipped_files`                                        | `.tex`/`.bib` members not written (unsafe path, link, name refused by the file system); details in `versions.json`. |
| `error`                                                | Empty on success. HTTP errors name the route of the answer, e.g. `HTTP 500 via WARP`.                               |
| `route`                                                | Route of the last answer: `Colab`, `WARP`, `AWS` or a masked proxy.                                                 |
| `first_error`                                          | First error of the download when it differs from `error` (e.g. why a body was cut off before a retry succeeded).   |

Size reduction from removing figures: `1 - kept_bytes / original_bytes`.

### `references_log.csv` — one row per paper and attempt

| Column | Meaning |
|---|---|
| `time` | When the paper was finished. |
| `arxiv_id` | Citing paper. |
| `status` | `success`, `empty` (no reference listed), `unavailable` (references exist but are not shared), `not_found` (not indexed) or `api_error` (retried on the next run). |
| `s2_paper_id` | Semantic Scholar ID of the paper. |
| `s2_reference_count` | Number of references Semantic Scholar reports. |
| `n_references` | References actually received. |
| `n_with_arxiv_id`, `n_unique_arxiv_id` | References with an arXiv ID, and distinct arXiv IDs. |
| `n_complete`, `n_incomplete`, `n_unresolved` | References by metadata quality (see `references.py`). |
| `pages` | Pages of the `/references` endpoint read (0 when the references came in a `/paper/batch` call). |
| `attempts` | HTTP attempts (for `batch`, those of the call shared by its papers). |
| `seconds` | Time spent on the paper (for `batch`, the call's time divided among its papers). |
| `error` | Empty on success. |
| `method` | `lookup` (nothing more to fetch: `not_found`, `empty`, or the lookup failed), `batch` (references of many papers in one `/paper/batch` call) or `per_paper` (`/paper/{id}/references`, page by page). |

## 6. Rate limits

- **arXiv API** (discovery, metadata, reference dates): at most one request
  every 3 seconds and one connection at a time, as the
  [API Terms of Use](https://info.arxiv.org/help/api/tou.html) ask, enforced
  by `rate_limiter.ARXIV`. IDs that an answer leaves out are asked about once
  more before they are recorded as `not_found` (the API sometimes answers a
  valid feed with entries missing).
- **arXiv source download** (`export.arxiv.org/src/`): the pace the
  [bulk data page](https://info.arxiv.org/help/bulk_data.html#harvest) suggests
  for harvesting `export.arxiv.org`, "bursts at 4 requests per second with a
  1 second sleep, per burst". `rate_limiter.ARXIV_EXPORT` starts at most 4
  requests 0.25 s apart, then none for 1 s (2 per second on average), with up
  to 8 downloads open at once (a source file often takes several seconds to
  arrive; `ARXIV_CONNECTIONS` changes it, at most 10), and `downloader.py` works
  on 2 papers more than that. The API calls count in this pace too, and every
  HTTP 429 pauses all arXiv requests (5 s, doubled at each new refusal, up to 2
  minutes; every normal answer halves the next pause, and after a pause one
  request goes first and the others wait for its answer), except one for a
  source file that already failed: such a
  file has a problem of its own (arXiv can fail to serve one source for
  hours), so its refusals pause nothing, and after two failures (one, if it
  failed in an earlier pass) it is put aside for a later pass; papers that
  failed before are downloaded last. With WARP or proxies on, a refusal that would pause every
  request pauses only the route it came through while another route is free:
  only that route pauses (15 s, doubled at each new refusal, up to 5 minutes),
  and the other routes go on at the same shared pace. Sources are fetched from
  `export.arxiv.org`, never from `arxiv.org`.
- **Semantic Scholar:** 1 request per second with an API key, one every 3.1 s
  without (100 requests per 5 minutes). The references of many papers come in
  one `/paper/batch` call, at most 8 000 references per call (the endpoint
  returns at most 9 999 and silently leaves papers short above that, so a
  paper is kept only when its whole `referenceCount` came back); the others
  are read page by page from `/paper/{id}/references`. 5 000 papers take about
  40 calls instead of one per paper. HTTP 429 is retried after 2 s (or the
  server's `Retry-After`), up to 12 times; 5xx and network errors after 5, 10,
  20, 40 and 80 s.

## 7. Data Validation, Statistics, and Benchmarking (Role 4)

Role 4 **audits and measures** the Milestone 1 crawler. These scripts do not modify or repair paper source files or silently change the outcomes of arXiv/Semantic Scholar requests. Run them from the repository root. **Keep raw data, logs, API keys, Google Drive credentials, and `.env` files out of GitHub.**

### 7.1. Role 4 source files and responsibilities

| File                         | Function                                                                                                                                                                              | Writes to the data directory?                                                            | Requires network/API key?                             |
| ---------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------- | ----------------------------------------------------- |
| `src/validate.py`            | Audit manifest, official IDs, metadata, every version's source files, `kept_files`, reference documents, incomplete arXiv dates, and leftover temporary files.                        | Yes: `logs/validation_report.csv` (unless `--output` overrides). Does not repair corpus. | No                                                    |
| `src/corpus_statistics.py`   | Compute paper/version coverage, source sizes, collection and metadata success rates, reference counts with explicit denominators, Discovery time logged, and optional timing metrics. | Yes: `logs/summary_statistics.csv`.                                                      | No                                                    |
| `src/benchmark.py`           | Launch and monitor a command; sample process-tree RAM, remote data-directory size, local disk use, end-to-end invocation wall time and progress/heartbeat.                            | Yes: `performance_*` logs.                                                               | Only if the child command uses an API                 |
| `src/benchmark_runs.py`      | Summarize multiple benchmark invocations and detect heartbeat files with no finished summary. Distinguish new runs from resumed/incomplete runs.                                      | Yes: `benchmark_runs_overview.csv` and `.json`.                                          | No                                                    |
| `src/per_paper_benchmark.py` | Run an independent **fresh full-pipeline** experiment for each selected paper and report its observed elapsed wall time.                                                              | Yes: dedicated corpus folders, `paper_timings.csv` and `per_paper_summary.json`.         | **Yes**, when actually running arXiv/Semantic Scholar |
| `src/tests/m1/test_crawl_validation.py`          | Offline regression tests for the tools and input/output validation contracts.                                                                                                         | Temporary test directories only.                                                         | No                                                    |

**Other owners:** `main.py`, Discovery, Metadata, Download/Extraction/Checkpoint and Semantic Scholar crawling remain owned by their respective members. A Validation warning does not automatically mean Role 4 caused the error.

### 7.2. Clone and install

Requirements: Python 3.11 or a Python version supported by the current group's dependencies, Git, and access to the shared repository. Do not assume an old Colab runtime will have the same versions as your laptop.

```bash
# Clone once. Replace the URL if the team renames its repository.
git clone https://github.com/mituleefam/group11-arxiv-project.git
cd group11-arxiv-project

# Create an isolated environment (Windows PowerShell: .venv\\Scripts\\Activate.ps1)
python -m venv .venv
# macOS/Linux only:
source .venv/bin/activate

python -m pip install -r src/requirements.txt
python -m pip check
python -m unittest discover -s src/tests/m1 -p 'test_crawl_validation.py' -v
```

On Windows PowerShell, replace the `source ...` line with `.\.venv\Scripts\Activate.ps1`. `psutil` is required by the benchmark tools; keep it in `src/requirements.txt`. If `pip check` reports a Colab dependency conflict, resolve the pinned versions with the group and rerun tests. Do not ignore dependency warnings during the official performance measurement.

**Existing clone:** Before pulling, save/commit your uncommitted work on your own branch. Then run `git fetch origin`, update your local `main` with `git switch main` and `git pull --ff-only origin main`, and return to your feature branch as needed. Do not overwrite other members' uncommitted files.

### 7.3. Data layout and Semantic Scholar compatibility

Point all Role 4 tools to the exact same **DATA_DIR** used by the crawler:

```text
DATA_DIR/
├── work/
│   ├── paper_manifest.jsonl
│   ├── ref_arxiv_dates.jsonl       # new Member 3 append-only cache
│   └── ref_arxiv_dates.json        # optional legacy cache; still readable by Member 3
├── corpus/
│   └── <yymm-id>/
│       ├── metadata.json
│       ├── versions.json
│       ├── v1/, v2/, ...           # retained .tex/.bib trees
│       ├── references_all.json    # complete S2 reference list and arxiv_dates_complete flag
│       └── references.json        # only cited papers carrying an arXiv ID
└── logs/
    ├── run_log.csv
    ├── download_log.csv
    ├── references_log.csv
    └── ...
```

Member 3's revised `references.py` saves the same two reference JSON structures as before. Reference metadata uses `ref_arxiv_id`, `ref_title`, `ref_authors`, `ref_submission_date`, `ref_s2_id`, and `metadata_status` (`complete` / `incomplete` / `unresolved`), plus supplementary fields. `arxiv_dates_complete` is a **separate boolean**: `success` for S2 references does **not** imply the cited arXiv submission dates have been filled. Role 4 compares both the keys **and the values** of `references.json` against `references_all.json`, and its strict full-pipeline completion metric requires `arxiv_dates_complete=true`.

Reference statuses must be distinguished: `success` (nonempty references), `empty` (genuine zero), `unavailable`, `not_found`, and `api_error` (API failure; Member 3 deliberately does not write a finished JSON). A missing reference JSON after HTTP 429 is **unknown**, not zero. When using `--no-arxiv-dates` in Member 3, the arXiv date requirement remains outstanding; do **not** treat such an experiment as a completed full-pipeline per-paper benchmark.

An API key is not needed for Role 4's **offline** commands. When a real pipeline needs Semantic Scholar, ask the group to supply `S2_API_KEY` via environment variables or Colab Secrets, **never in code/README/commit**. Member 3 manages rate limiting, retries and the pending-date worker.

### 7.4. Validate the existing corpus (no HTTP calls)

First inspect a small sample without overwriting the full validation report:

```bash
python src/validate.py --data-dir DATA_DIR \
  --max-papers 20 --progress-every 5 \
  --output validation_smoke_20.csv
```

Then, **after all crawler processes stop**, validate the full dataset:

```bash
python src/validate.py --data-dir DATA_DIR \
  --expected-count 5000 --finished --progress-every 100
```

`5000` is an illustrative **per-member range size**, not a hard-coded requirement. Checking a count cannot establish that the IDs match the official assignment. For that, list every ID of the range in `official_ids.txt` and instead run:

```bash
python src/assigned_ids.py --start 2605.12338 --end 2605.17337 --out official_ids.txt
python src/validate.py --data-dir DATA_DIR \
  --assigned-ids official_ids.txt --finished --progress-every 100
```

A range over several months needs the last ID of every month but the last one, which the assignment does not give. `assigned_ids.py` then takes it from arXiv's metadata on Kaggle (`--download`, or `--snapshot FILE` for a copy on disk), not from the crawl itself, so an ID that discovery left out is reported as `assigned_id_missing`.

Report: `DATA_DIR/logs/validation_report.csv`, columns `arxiv_id,version,check_name,status,error_message`.

| Check status | Interpretation                                                                                                                                                                            |
| ------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `PASS`       | The particular check passed. **Not** a guarantee every requirement is met.                                                                                                                |
| `WARN`       | Requires an explanation or manual review, e.g. pending cited arXiv dates or a verified 404 exception.                                                                                     |
| `PENDING`    | Missing or incomplete work, e.g. S2 HTTP 429 caused a missing references document.                                                                                                        |
| `FAIL`       | Structural/content validation failure (missing recorded files, mismatched byte counts/source hash, inconsistent reference values). A zero-byte file alone is not automatically a failure. |

**Zero-byte `.tex`/`.bib` policy:** A source file with size 0 bytes may legitimately exist in the original arXiv archive. Validation distinguishes the following:

- `WARN` (`zero_byte_source`): the file exists, but no archive-time SHA-256 is available to verify that the original file was also empty. This is **not** automatically a failed download.
- `PASS` (`zero_byte_source`): Member 2 recorded the SHA-256 from the **original archive at extraction time**, and it matches the empty file now stored.
- `FAIL`: the archive-time hash conflicts with the saved file, a file named in `kept_files` is missing, or the sum of saved file sizes disagrees with `kept_bytes`. Missing files are **not** equivalent to zero-byte files.

Member 2 owns archive-side verification and any source repair; Role 4 detects discrepancies and re-runs validation. `WARN` items must remain documented until verified; they should not be silently turned into `PASS`. The operational source handling metric may count structurally valid zero-byte files with warnings, but must not label them **source integrity verified**.

The Statistics output includes:

- `source_versions_with_zero_byte_files`: source versions with one or more zero-byte `.tex`/`.bib` files.
- `source_versions_with_unverified_zero_byte_files`: those lacking sufficient archive-time hash evidence.
- `source_versions_with_zero_byte_hash_mismatch`: those with a contradictory archive-time hash (not counted as valid source completion).

Use `--strict` only for an audit gate: it returns a nonzero exit code if any `PENDING` or `FAIL` exists. Do **not** relabel 404 or missing references just to force a green result. `--verified-404 reviewed.csv` requires genuine prior manual verification and does not recover the source. `--verify-hashes` is meaningful only when Member 2 has recorded archive-time SHA-256 hashes; hashing an already-written file alone is not provenance verification.

### 7.5. Corpus statistics (no HTTP calls)

```bash
python src/corpus_statistics.py --data-dir DATA_DIR
# Stronger when an independently verified ID file is available:
python src/corpus_statistics.py --data-dir DATA_DIR --assigned-ids official_ids.txt
```

Output: `DATA_DIR/logs/summary_statistics.csv` (`metric,value,unit,description`). Important distinctions:

- `papers_pipeline_core_complete`: completed source/metadata/S2 reference collection; cited arXiv dates may still be pending.
- `papers_pipeline_complete_strict`: also requires `arxiv_dates_complete=true` (Member 3's new schema).
- `reference_collection_success_rate_found`: papers with `success` or true `empty` references / discovered papers.
- `reference_metadata_complete_rate`: complete **S2 metadata per reference**, not the proportion of papers with citation dates.
- `mean_references_per_references_document`: conditional average over valid `success` or `empty` documents, **including genuine empty documents as zero**. Papers with HTTP 429 are not silently counted as zero.
- `discovery_total_logged_stage_seconds`: time reported in completed stage logs; interruptions may leave missing measurements.

If Member 3 changes source/reference fields, re-run validation and examine the output schema before reporting final statistics. Do not sum CSV retry rows as if each row were a different paper.

### 7.6. Benchmark and how to interpret it

**Test the instrumentation without using the network:**

```bash
python src/benchmark.py --data-dir /tmp/role4_smoke \
  --interval 1 --disk-interval 5 --heartbeat-seconds 3 \
  -- python -c "import time; time.sleep(4)"
python src/benchmark_runs.py --logs-dir /tmp/role4_smoke/logs
```

The four-second sleep proves that the wrapper can record observations; it **is not a crawler benchmark**. On Windows, replace `/tmp/role4_smoke` with a writable Windows path.

**Final experiment: run on Google Colab, CPU-only** (Runtime → Change runtime type → Hardware accelerator: None). Mount the data location. The crawler must execute within an agreed arXiv/S2 request schedule:

```bash
python src/benchmark.py --data-dir DATA_DIR \
  --interval 2 --disk-interval 300 --heartbeat-seconds 60 \
  -- python src/main.py \
  --start START_ID --end END_ID --data-dir DATA_DIR
```

Keep `START_ID`, `END_ID` and `DATA_DIR` consistent, and use a **fresh directory** to report a fresh end-to-end crawl. A run with `--limit` or without the references stage is only a partial test. If the Colab runtime stops, restart the crawler with the **same** data directory for checkpoint/resume, but record it as a **separate benchmark invocation**. Keep all invocation summaries and their run IDs. Then:

```bash
python src/benchmark_runs.py --logs-dir DATA_DIR/logs
```

Benchmark outputs (under `DATA_DIR/logs`): `performance_samples_<run_id>.csv`, `performance_progress_<run_id>.json`, `performance_summary_<run_id>.json`, and `benchmark_runs_overview.csv/.json`. Progress files from crashed invocations are **partial evidence**, not finished benchmarks.

Report **invocation** wall time separately from the total project duration. Sampled RAM mean/peak and disk measurements have sampling and remote-Google-Drive I/O limitations; the local Colab disk-used metric is not necessarily the bytes created by the crawler. Do not call the sum of overlapping runs or resumed runs a single fresh full-pipeline wall time.

### 7.7. Fresh end-to-end timing of individual sample papers

When APIs are operational and the team has approved the requests:

```bash
python src/per_paper_benchmark.py \
  --output-root FRESH_SAMPLE_DIR \
  --ids PAPER_ID_1 PAPER_ID_2 \
  --interval 5 --disk-interval 300
```

The command runs an independent, fresh _entire pipeline_ per paper. It writes `paper_timings.csv` and `per_paper_summary.json`. `complete` requires valid source, Semantic Scholar data **and** completed cited arXiv dates. An S2 result without completed arXiv dates is marked incomplete, not successful.

This is **not** the observed per-paper latency inside a concurrent 25,000-paper crawl. With a measured sample CSV, optionally add its distribution to the statistics:

```bash
python src/corpus_statistics.py --data-dir DATA_DIR \
  --paper-timings FRESH_SAMPLE_DIR/paper_timings.csv \
  --benchmark-summary DATA_DIR/logs/performance_summary_SELECTED_RUN_ID.json
```

Choose only a benchmark summary matching the experiment being described; do not divide a resumed wall time by all assigned IDs. If the report needs true per-paper latency during bulk parallel crawling, Member 1–3 must coordinate event/timestamp instrumentation within `main.py` and the crawling stages; Role 4 can define the measurement and check its logs.

### 7.8. Team workflow, hand-off and Milestone 1 report

1. **Coder:** fetch latest approved code, run offline unit tests and a small end-to-end smoke test, and preserve the Git commit SHA.
2. **Crawler operator:** run on one authorized Colab CPU instance using the official assigned ID ranges; keep source checkpoints and log each interrupted/resumed invocation.
3. **Role 4:** validate the stored corpus only after it is quiescent, compute statistics, and consolidate benchmark summaries. Never invent missing reference data, change `not_found` to `pdf_only`, or change file content to silence Validation.
4. **Other owners:** Member 2 resolves source integrity/missing-file problems; Member 3 resolves S2 HTTP 429 and incomplete `ref_submission_date` acquisition; Member 1 supplies the official ID mapping and coordinates timing if required.
5. **Report owner:** generate tables/figures **during Jupyter Book build** in the separate report repository, showing denominators, sample sizes, environment, Git commit, run IDs, interruptions, unresolved exceptions and distinct wall/RAM/disk measures.

**Delivery:** commit source code and documented commands to this repository, and publish the separate Jupyter Book report. Keep the crawled dataset and large logs off the source GitHub repository. The README explains how to reproduce the code; it is not a claim that all source 404 / S2 429 cases were fixed.

### 7.9. Exporting the report data (`export_report_data.py`)

The Jupyter Book is built by GitHub Actions, which cannot read the members' data folders. After every member has
finished crawling and has run `validate.py --finished` on their own folder (the statistics are recomputed by the export), run once
(for example on Colab with Google Drive mounted):

```bash
python src/export_report_data.py \
  m1=DATA_DIR_M1 m2=DATA_DIR_M2 m3=DATA_DIR_M3 m4=DATA_DIR_M4 m5=DATA_DIR_M5 \
  --out PATH_TO_BOOK_REPO/data/m1
```

It writes small aggregated tables (counts, sizes, statuses, timings, RAM/disk samples; no LaTeX text and no
reference titles) that the book's notebooks read at build time. It sends no request and changes nothing in the
data folders. Commit the resulting `data/m1/` folder to the book repository, and copy it to `book/data/m1/`
here as well (see section 9).

## 8. Milestone 2: parsing and standardization

`src/pipeline_m2.py` turns the Milestone 1 corpus into three Parquet tables:

| Table | One row per |
| --- | --- |
| `tables/elements/` | distinct element of a paper across its versions: `element_id`, `arxiv_id`, `kind`, `content` |
| `tables/hierarchy/` | node-parent edge of a version: `arxiv_id`, `version`, `element_id`, `parent_id` |
| `tables/bibtex/` | reference after deduplication: `arxiv_id`, `citation_key`, `entry_type`, `title`, `authors`, `year`, `doi`, `journal`, `url` |

```
src/
├── pipeline_m2.py        runs every step on every paper, writes the tables
├── m2_contract.py        what the pipeline calls in each module
├── gatherer.py           the compilation path of a version and its text as one document
├── latex_scan.py         comments, verbatim text and brace groups, as TeX reads them
├── cleaner.py            removes formatting commands
├── normalizer.py         inline math as $...$, display math as \begin{equation}...\end{equation}
├── sentence_splitter.py  sentences, without cutting at i.e., Fig. 1, URLs or decimals
├── leaf_extractor.py     sentences, formulas and figures of a paragraph
├── hierarchy.py          the tree of a version
├── dedup_elements.py     unique node per occurrence within version; reuse across versions
├── reference_parser/     \bibitem, .bib and .bbl to BibTeX rows, deduplication, \cite renames
├── fetch_bbl.py          adds the .bbl files missing from a corpus crawled earlier
├── validate_m2.py        checks the JSON files, the trees and the Parquet schemas
├── benchmark_m2.py       measures a whole run (wall time, peak RAM, output size)
├── group_benchmark_m2.py aggregates 5 M2 member ranges; invoked by group_benchmark.py --m2
├── tests/m2/test_full_fixes.py  regression tests for M2 bug-fix cases
├── statistics_m2.py      the numbers of the report
├── export_report_data_m2.py  the small tables of the Jupyter Book's Milestone 2 part
└── notebooks/m2_benchmark_colab.ipynb   all the steps below on Google Colab, CPU-only
```

### 8.1. Environment

The environment of [section 1](#1-setting-up-the-environment) is enough: `pyarrow` writes the tables and
`psutil` measures the benchmark. Keep the data folder on a local disk (on Colab
`/content`, not Google Drive, which is slow with many small files). `DATA_DIR` below is the
folder given to `main.py --data-dir`. Run every command from the repository root.

### 8.2. Run order

Run these in order, once for each `DATA_DIR`:

```bash
# 1. Check the code (offline, a few seconds)
python src/tests/m2/test_bbl.py
python src/tests/m2/test_gather_hierarchy.py
python src/tests/m2/test_clean_split.py
python src/tests/m2/test_references.py
python src/tests/m2/test_validate_stats.py
python src/tests/m2/test_full_fixes.py

# 2. Add the missing .bbl files. Only for a corpus crawled before .bbl files were kept.
#    Run it before step 3, so the parse reads them. The first command sends no request.
python src/fetch_bbl.py --data-dir DATA_DIR --dry-run
python src/fetch_bbl.py --data-dir DATA_DIR

# 3. Trial on 5 papers
python src/pipeline_m2.py --data-dir DATA_DIR --test --workers 2 --force
python src/validate_m2.py --data-dir DATA_DIR --limit 5 --require-parquet

# 4. Parse the whole corpus under the benchmark. benchmark_m2.py starts pipeline_m2.py itself.
#    On Colab, set Runtime -> Change runtime type -> CPU first.
python src/benchmark_m2.py --data-dir DATA_DIR --workers 2 --force --environment google_colab --cpu-only-declared

# 5. Check the output
python src/validate_m2.py --data-dir DATA_DIR --require-parquet

# 6. The numbers of the report. reference_stats.py gives the BibTeX counts before deduplication.
python src/reference_parser/reference_stats.py --data-dir DATA_DIR
python src/statistics_m2.py --data-dir DATA_DIR --counterfactual-parquet
```

To parse without measuring anything, step 4 becomes `python src/pipeline_m2.py --data-dir DATA_DIR`.

`fetch_bbl.py` is not part of the benchmark: it downloads, while the benchmark measures the parser.
`src/notebooks/m2_benchmark_colab.ipynb` runs all these steps on Colab for one data folder. It saves the `.bbl`
files to Drive as it goes, so a new runtime does not download them again.

### 8.3. The group's five ranges

Run section 8.2 for each range's folder, then join the tables that each run left in its folder:

```bash
python src/pipeline_m2.py --data-dir DIR_1 DIR_2 DIR_3 DIR_4 DIR_5 --export-only --out TABLES_DIR
```

Each folder keeps its own benchmark, validation and statistics. Run all five ranges on
Colab CPU-only, with the raw corpus copied to local `/content` (not parsed on Drive).
**Force a complete reparse after applying the M2 full fixes:** old `parsed/`/tables
no longer meet the one-parent-per-node invariant.

Measure the separate `--export-only` aggregation stage as well:

```bash
python src/benchmark.py --data-dir /content/export_workspace \
  --output-dir /content/export_logs --interval 0.5 -- \
  python src/pipeline_m2.py --data-dir DIR_1 DIR_2 DIR_3 DIR_4 DIR_5 \
  --export-only --out TABLES_DIR
```

`/content/export_workspace` is a scratch directory for benchmark disk sampling;
`TABLES_DIR` is the final merged Parquet output. Preserve the generated
`performance_summary_*.json` as `EXPORT_SUMMARY` (and check its `command`
includes `--export-only` and `return_code == 0`). Then aggregate:

```bash
python src/group_benchmark.py --m2 \
  A=DIR_1 B=DIR_2 C=DIR_3 D=DIR_4 E=DIR_5 \
  --expected-per-member 5000 --tables-dir TABLES_DIR \
  --export-summary EXPORT_SUMMARY --out GROUP_REPORT
```

Change `--expected-per-member` if Moodle assigns a different count. The group
aggregation recomputes dedup rates from summed counts, adds sequential wall
times **including export**, uses the highest sampled RAM, and measures final
bytes only from the **merged** tables. It exits nonzero when coverage,
benchmark, output or validation is incomplete. Do not sum member percentages
or summed RAM peaks.

### 8.4. Why some references come from a `.bbl`

A submission can hold a `.bbl` file instead of its `.bib` files, and then that `.bbl` is the only source
of its references. As the instructor answered, these references must not be lost, so `extractor.py`
keeps `.bbl` files next to `.tex` and `.bib`, and `gatherer.py` reads one only when the document has no
`.bib` for its `\bibliography`. A corpus crawled earlier gets them from `fetch_bbl.py`, which downloads
only the versions with citations and no source of references, and never replaces a file.
A version whose source has no `.bbl` stays without references and is counted, see below.

### 8.5. Resuming

- `pipeline_m2.py` skips papers already parsed by the same code. A change in any Milestone 2 module
  parses everything again; `--keep` skips them anyway, `--force` parses them all.
- `fetch_bbl.py` goes on where it stopped and tries failed downloads again. A version whose source had no
  `.bbl` is asked again only with `--retry-no-bbl`.
- A run cut off by Colab is not a complete benchmark: its numbers are not an end-to-end wall time.

### 8.6. Output

| Path in `DATA_DIR` | Content |
| --- | --- |
| `corpus/<yymm-id>/parsed/` | `elements.json`, `hierarchy.json`, `bibtex.json`, `cite_rename_map.json`, `gathering.json` (per version: root, files, `.bbl` read, problems) |
| `tables/` | the three Parquet tables and `tables.json` (row counts and sizes) |
| `logs/parse_log.csv`, `logs/parse_manifest.jsonl` | one row per paper and run; the state used for resuming |
| `logs/bbl_log.csv` | one row per version asked by `fetch_bbl.py`: `added`, `no_bbl`, `not_found` or `failed` |
| `logs/validation_report_m2.csv` | every check of `validate_m2.py`: `PASS`, `WARN` or `FAIL` |
| `logs/performance_log_m2.csv` | wall time, peak RAM (sampled) and Parquet size of each benchmark run |
| `logs/reference_log.csv` | per paper: BibTeX rows before and after deduplication, keys renamed, fields found |
| `logs/summary_statistics_m2.csv` | `metric,value,unit,scope,source,note`, read by the report |

In `summary_statistics_m2.csv`, `versions_references_from_bbl` counts the versions whose references came
from a `.bbl`, and `versions_references_in_missing_bbl` those that name a `.bib` or `.bbl` that is not
in the folder. Keep data, tables and logs out of this repository: the report reads only the aggregated numbers.

See `docs/m2_references.md` for the reference steps, `docs/m2_dedup_validation.md` for validation,
statistics and benchmark.

An experiment run apart from the pipeline, `src/handtyped_refs.py`, reads the reference lists that 81
publications type by hand (no `.bib`, `.bbl` or `\bibitem`): 1,886 entries, 196 of their 218 Semantic Scholar
references with an arXiv id matched. It does not change the Milestone 2 tables; see `docs/m2_handtyped_refs.md`.

### 8.7. Looking into the WARN rows

After `validate_m2.py`, two read-only tools help decide whether a `WARN` is a source problem, a parser
problem or only a validator heuristic. Neither changes the corpus, the tables or the validation statuses.

```bash
python src/audit_m2_warnings.py --data-dir DATA_DIR      # logs/warning_triage_m2.csv, warning_summary_m2.json
python src/diagnose_m2_warnings.py --data-dir DATA_DIR   # logs/warning_evidence_m2.csv, warning_evidence_summary_m2.json
python src/diagnose_m2_warnings.py --data-dir DATA_DIR --paper-ids 2604.07041 2604.08146
```

`audit_m2_warnings.py` groups the rows of `validation_report_m2.csv`; `diagnose_m2_warnings.py` reads the
version folders, `parsed/` and the `.bib`/`.bbl` files and records the evidence of each case
(for example `content_present_but_no_hierarchy_edges` for an empty tree whose source has text).
A confirmed parser defect gets a regression test and a new `--force` run; zero `FAIL` alone does not
prove that every citation was matched.

### 8.8. The report data (`export_report_data_m2.py`)

The book is built by GitHub Actions, which cannot read the results on Google Drive, and the parsed text must
not be published before Milestone 3. After the notebook's sections 8–11, `export_report_data_m2.py` reads the
result folder (`RESULT_DRIVE`, one `<range>_m2.tar.gz` per range and `_merged/`) without extracting it and writes
small aggregated tables (counts, sizes, statuses, timings; no LaTeX text, no reference titles) into the book:

```bash
python src/export_report_data_m2.py --results /content/drive/MyDrive/g11_m2_benchmark \
    --out <book repository>/data/m2
```

A range can also be given as `NAME=PATH` (a `.tar.gz` or a range's data folder) with `--merged _MERGED_DIR`.
Commit the book's `data/m2/`; see its `README.md` for the files.

## 9. Report (Jupyter Book)

The milestone reports form one Jupyter Book, published at
**<https://mituleefam.github.io/group11-arxiv-project-jupyter-book/>**.

The book is built and published from its own repository,
[group11-arxiv-project-jupyter-book](https://github.com/mituleefam/group11-arxiv-project-jupyter-book),
by a GitHub Actions workflow. [`book/`](book/) holds a copy of all its source files, so the report can be
rebuilt from this repository alone:

```
book/
├── myst.yml                  book configuration and table of contents (Jupyter Book 2 / MyST)
├── index.md                  home page
├── notebooks/                chapters: 01 and 07 are Markdown, 02–06 are notebooks
│   └── report_utils.py       shared helpers: read data/m1/, format numbers, draw plotly figures
├── data/m1/                  aggregated Milestone 1 tables written by src/export_report_data.py
└── requirements.txt          packages for building the book
```

Every figure and table is computed from `book/data/m1/` while the book compiles. The notebooks do not read
the raw corpus, so no crawled data is needed to build the book.

### 9.1. Building the book locally

The book needs Python 3.11+ (pandas 3 requires it; GitHub Actions uses 3.12) and Node.js 18+; it offers to install Node.js if it is missing.

```bash
cd book
python -m venv .venv_book
source .venv_book/bin/activate          # Windows: .venv_book\Scripts\activate
pip install -r requirements.txt
jupyter book start --execute            # live preview at http://localhost:3000
jupyter book build --html --execute     # static site in book/_build/html
```

Activate the environment before building. Otherwise `jupyter` is not on the PATH and `--execute` fails with
*Could not load Jupyter session manager*.

### 9.2. Updating the book

1. Edit the chapters in the book repository, or regenerate `data/m1/` with `src/export_report_data.py`
   (section 7.9), then push to its `main` branch. The workflow rebuilds the book and republishes it.
2. Copy the changed files into `book/` here, leaving out `.git/`, `.github/`, `.venv_book/` and `_build/`,
   so that both copies stay the same.

## 10. Milestone 3: reference matching

`src/m3/` matches each BibTeX entry of Milestone 2 with the reference (arXiv ID) of the same publication crawled in
Milestone 1. For every entry the model ranks the references of its publication and keeps the 5 best; the metric is
MRR@5. The details are in `docs/`:

| Document | Content |
| --- | --- |
| [`m3_data_candidates.md`](docs/m3_data_candidates.md) | loading and cleaning the data, the m×n candidate pairs, the split |
| [`m3_labeling.md`](docs/m3_labeling.md) | label format, manual labelling, the automatic rules R1–R4 and their quality |
| [`m3_features.md`](docs/m3_features.md) | the 31 features with their justification, the analysis, the selection 31 → 26 → 17 |
| [`m3_model.md`](docs/m3_model.md) | models compared, choice by cross-validation, results, error analysis, limitations |
| [`m3_hf_export.md`](docs/m3_hf_export.md) | the Hugging Face dataset: export, checks, publishing |
| [`m3_context.md`](docs/m3_context.md) | experiment: matching from the citation context only, with the Milestone 2 hierarchy |

```
src/m3/
├── m3_data.py, text_clean.py, candidates.py   cleaned entries and references, candidate pairs
├── select_manual.py, label_sheet.py           publications to label by hand, the labelling sheet
├── auto_label.py, merge_labels.py             automatic rules, one checked labels.csv for the group
├── split.py, snapshot_diff.py                 train / valid / test by publication, comparing two data versions
├── features.py, feature_report.py             the features of every pair, the report of each feature
├── modeling/                                  train, ablation, evaluate, predict, errors
├── context/                                   the citation-context experiment
├── notebooks/m3_features_model.ipynb          feature and model analysis with figures
├── export_hf.py, validate_m3.py               the six published tables and their checks
└── pipeline_m3.py                             runs the steps in order
```

### 10.1. Environment

The environment of [section 1](#1-setting-up-the-environment) is enough. `openpyxl` is optional (the labelling sheet
as `.xlsx` instead of CSV), and the notebooks need Jupyter. No outside API is called and no pretrained model is used.

### 10.2. Run order

From the repository root. `M2_TABLES` is the `tables/` folder of `pipeline_m2.py`, `M1_DATA_DIR` one or more
Milestone 1 data folders, `WORK` the folder where every Milestone 3 file is written.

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

# 3. Split: each member's range gives 1 manual + 1 automatic publication to test, and 1 + 1 to valid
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

# 6. The Hugging Face tables (see docs/m3_hf_export.md), and the offline tests
python src/m3/export_hf.py --out HF_DIR --m1-data-dir M1_DATA_DIR [M1_DATA_DIR ...] \
    --m2-tables M2_TABLES --predictions WORK/predictions.parquet
python src/m3/validate_m3.py --dir HF_DIR
python src/tests/m3/test_features.py        # one script per step in src/tests/m3/
```

`pipeline_m3.py --tables M2_TABLES --data-dir M1_DATA_DIR [...] --work WORK` runs steps 1, 3 and 4 in one command (without
`feature_report.py`), with the same split; the labels of step 2 must be in `WORK` by then (`--from STEP` starts later).

### 10.3. Labels

A **label is a matched (entry, reference) pair**. `labels.csv` has one row per decided entry: `arxiv_id`,
`citation_key`, `label_ref_arxiv_id` (empty when the entry has no reference), `is_match`, `source` (`manual` / `auto`),
`labeler`, `note`, `range`. Only the `is_match = true` rows are used for training and for MRR@5; the others stay for
the `predictions` table.

| | Publications | Labels |
| --- | --- | --- |
| manual (5 per member) | 25 | 1,011 |
| automatic (500 per member, rules R1 same arXiv ID, R2 same DOI, R3 same title, R4 close title) | 2,500 | 62,601 |

Measured on the manual labels of the 4 ranges never used to tune them, the rules have precision 0.999 and recall 0.987.
The labellers saw the hints of the exact rules, so this may be slightly optimistic.

### 10.4. Features

31 features per (entry, candidate) pair; 26 remain after dropping redundant ones, and the final model uses 17.

| Group | Final features | Idea |
| --- | --- | --- |
| link | `id_match`, `doi_match`, `entry_has_id`, `entry_has_doi` | near-certain evidence, when the entry writes an identifier |
| title | `title_jacc3`, `title_tfidf`, `entry_title_missing` | the strongest signal; robust to spelling, rare words weigh more |
| author | `first_author_match`, `author_jacc`, `author_overlap`, `entry_authors_missing`, `entry_authors_group` | separates papers with close titles |
| year | `year_gap`, `year_missing` | the right paper is usually 0–1 year apart |
| venue | `venue_sim` | secondary signal |
| context | `title_gap_best`, `author_rank` | ranking needs a comparison with the other candidates of the entry |

### 10.5. Results

The model is LightGBM `lambdarank` trained with the link features of half of the entries masked (`lgbm_m50`). It is
chosen by 5-fold cross-validation by publication on train, because every scorer reaches 1.000 on valid.

| MRR@5 | Hard entries, no link (CV on train, 3,119 entries) | Test (346 entries) |
| --- | --- | --- |
| rules baseline | 0.8670 | 0.9986 |
| title baseline | 0.8670 | 0.9908 |
| **LightGBM (chosen)** | **0.9849** | **1.0000** |

"Hard" means the right pair does not have an identical title; "no link" hides every arXiv ID and DOI. The test score is
close to 1 for every scorer, since most labels come from the rules; `docs/m3_model.md` explains why.
