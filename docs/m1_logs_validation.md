# Milestone 1: output, logs, rate limits, validation and benchmark

Reference for the crawler's output files and for reading the validation, statistics and benchmark
tools. How to run them is in the [README](../README.md#2-milestone-1-crawling); the design of the
crawler and the reasons behind it are in [`m1_crawler.md`](m1_crawler.md).

## 1. Output

```
<data-dir>/
├── work/
│   ├── paper_manifest.jsonl     one record per ID: status and version list
│   ├── ref_arxiv_dates.jsonl    cache of the arXiv submission dates of cited papers
│   ├── chunk_journal.jsonl      steps finished by chunked_crawl.py
│   └── downloads/               temporary .part files while downloading (normally empty)
├── corpus/<yymm-id>/            e.g. corpus/2604-05535/
│   ├── metadata.json            title, authors, submission/revised dates, venue, per-version metadata
│   ├── versions.json            download state of every version
│   ├── v1/, v2/, ...            .tex/.bib/.bbl files with the archive's own sub-folders
│   ├── references_all.json      every reference returned by Semantic Scholar
│   └── references.json          references with an arXiv ID
└── logs/                        CSV logs, see below
```

Reference metadata uses `ref_arxiv_id`, `ref_title`, `ref_authors`, `ref_submission_date`, `ref_s2_id`
and `metadata_status` (`complete` / `incomplete` / `unresolved`). `arxiv_dates_complete` in
`references_all.json` is a separate flag: a `success` from Semantic Scholar does not mean that the
submission dates of the cited papers are filled in yet.

## 2. Log tables

All logs are CSV files in `<data-dir>/logs/`, appended row by row (nothing is lost if a run stops).
Times are UTC ISO 8601, durations in seconds, sizes in bytes.

### `run_log.csv`: one row per stage and run

| Column | Meaning |
| --- | --- |
| `run_id` | Start time of the run (groups the stages of one command). |
| `stage` | `discovery`, `metadata`, `download` or `references`. |
| `started_at`, `finished_at` | Wall-clock start and end of the stage. |
| `seconds` | Duration of the stage. |
| `items` | IDs resolved (discovery), metadata files written (metadata) or papers given to the stage. |
| `note` | Warning or error, e.g. papers left incomplete. |

### `arxiv_api_log.csv`: one row per arXiv API call

| Column | Meaning |
| --- | --- |
| `time` | When the call finished. |
| `stage` | `discovery`, `metadata` or `ref_dates` (submission dates of cited papers). |
| `first_id`, `last_id` | First and last ID of the batch. |
| `requested`, `returned` | IDs asked and entries received. |
| `attempts` | HTTP attempts (retries included). |
| `seconds` | Duration of the call, waits included. |
| `error` | Empty on success. |

### `download_log.csv`: one row per processed version

| Column | Meaning |
| --- | --- |
| `time` | When the version was finished. |
| `arxiv_id`, `version` | e.g. `2604.05535`, `v1`. |
| `status` | `success`, `pdf_only`, `no_tex`, `not_found` (HTTP 404) or `failed` (retried on the next run). |
| `source_format` | Detected format: `tar.gz`, `tar`, `gzip-tex`, `plain-tex`, `pdf`, `docx`, `postscript`, `zip`... |
| `http_status` | Last HTTP status received. |
| `attempts` | HTTP requests made (retries and resumed downloads included). |
| `download_seconds`, `extract_seconds`, `total_seconds` | Time spent downloading, extracting, and in total. |
| `downloaded_bytes` | Size of the file received from arXiv (compressed). |
| `original_bytes` | Total **uncompressed** size of every file in the source. |
| `image_bytes` | Part of `original_bytes` that are figure files. |
| `kept_bytes` | Total size of the kept `.tex`/`.bib`/`.bbl` files (uncompressed, same basis as `original_bytes`). |
| `kept_files`, `tex_files`, `bib_files` | Number of kept files, of which `.tex` and `.bib`. |
| `skipped_files` | `.tex`/`.bib` members not written (unsafe path, link, name refused by the file system); details in `versions.json`. |
| `error` | Empty on success. HTTP errors name the route of the answer, e.g. `HTTP 500 via WARP`. |
| `route` | Route of the last answer: `Colab`, `WARP`, `AWS` or a masked proxy. |
| `first_error` | First error of the download when it differs from `error` (e.g. why a body was cut off before a retry succeeded). |

Size reduction from removing figures: `1 - kept_bytes / original_bytes`.

### `references_log.csv`: one row per paper and attempt

| Column | Meaning |
| --- | --- |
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

`pass_log.csv` (what is still missing after each retry pass) and `arxiv_throttle_log.csv` (every pause
caused by an arXiv refusal) are described in [`m1_crawler.md`](m1_crawler.md#6-reading-the-logs-to-see-which-techniques-ran).

## 3. Rate limits

- **arXiv API** (discovery, metadata, reference dates): at most one request every 3 seconds and one
  connection at a time, as the [API Terms of Use](https://info.arxiv.org/help/api/tou.html) ask, enforced
  by `rate_limiter.ARXIV`. IDs that an answer leaves out are asked about once more before they are
  recorded as `not_found` (the API sometimes answers a valid feed with entries missing).
- **arXiv source download** (`export.arxiv.org/src/`): the pace the
  [bulk data page](https://info.arxiv.org/help/bulk_data.html#harvest) suggests for harvesting
  `export.arxiv.org`, "bursts at 4 requests per second with a 1 second sleep, per burst".
  `rate_limiter.ARXIV_EXPORT` starts at most 4 requests 0.25 s apart, then none for 1 s (2 per second on
  average), with up to 8 downloads open at once (`ARXIV_CONNECTIONS` changes it, at most 10). The API
  calls count in this pace too. Every HTTP 429 pauses all arXiv requests (5 s, doubled at each new
  refusal, up to 2 minutes; every normal answer halves the next pause, and after a pause one request
  goes first and the others wait for its answer), except a refusal for a source file that already
  failed: such a file has a problem of its own, so its refusals pause nothing, and after two failures it
  is put aside for a later pass. With WARP or proxies on, a refusal pauses only the route it came
  through (15 s, doubled, up to 5 minutes) while another route is free. Sources are fetched from
  `export.arxiv.org`, never from `arxiv.org`.
- **Semantic Scholar:** 1 request per second with an API key, one every 3.1 s without. The references
  of many papers come in one `/paper/batch` call, at most 8,000 references per call (the endpoint
  returns at most 9,999 and silently leaves papers short above that, so a paper is kept only when its
  whole `referenceCount` came back); the others are read page by page from `/paper/{id}/references`.
  HTTP 429 is retried after 2 s (or the server's `Retry-After`), up to 12 times; 5xx and network errors
  after 5, 10, 20, 40 and 80 s.

## 4. Validation (`validate.py`)

`validate.py` audits the manifest, the expected IDs, the metadata, every version's source files,
`kept_files`, the reference documents, missing arXiv dates and leftover temporary files. It sends no
request and never repairs the corpus. Report: `<data-dir>/logs/validation_report.csv`, columns
`arxiv_id,version,check_name,status,error_message`.

| Status | Meaning |
| --- | --- |
| `PASS` | The check passed. **Not** a guarantee that every requirement is met. |
| `WARN` | Needs an explanation or a manual review, e.g. pending cited arXiv dates or a verified 404. |
| `PENDING` | Missing or incomplete work, e.g. a references document missing after Semantic Scholar's HTTP 429. |
| `FAIL` | Structural or content failure: missing recorded files, mismatched byte counts or source hash, inconsistent reference values. |

- `--expected-count N` checks only the number of papers. `--assigned-ids FILE` (written by
  `assigned_ids.py`) checks that every assigned ID is present. A range over several months needs the
  last ID of every month but the last, which the assignment does not give: `assigned_ids.py` then takes
  it from arXiv's metadata on Kaggle (`--download`, or `--snapshot FILE`), not from the crawl itself, so
  an ID that discovery left out is reported as `assigned_id_missing`.
- `--finished` also flags leftover `.part` and `.tmp` files; run it only after the crawler has stopped.
- `--strict` returns a nonzero exit code when any `PENDING` or `FAIL` exists.
- `--verified-404 FILE` turns only the listed, manually checked 404 versions into `WARN`.
- **Zero-byte `.tex`/`.bib` files** may exist in the original arXiv archive. A zero-byte file is
  `WARN` when no archive-time SHA-256 is available, `PASS` when the hash recorded at extraction time
  matches the empty file, and `FAIL` when the hash conflicts, a file named in `kept_files` is missing,
  or the sizes disagree with `kept_bytes`.

## 5. Statistics (`corpus_statistics.py`)

Output: `<data-dir>/logs/summary_statistics.csv` (`metric,value,unit,description`).

- `papers_pipeline_core_complete`: source, metadata and Semantic Scholar references collected; cited
  arXiv dates may still be pending. `papers_pipeline_complete_strict` also requires
  `arxiv_dates_complete=true`.
- `reference_collection_success_rate_found`: papers with `success` or a true `empty` reference list,
  over the discovered papers.
- `reference_metadata_complete_rate`: complete Semantic Scholar metadata **per reference**.
- `mean_references_per_references_document`: average over valid `success` or `empty` documents, a true
  empty list counting as zero. Papers that got HTTP 429 are not counted as zero.
- `source_versions_with_zero_byte_files`, `..._with_unverified_zero_byte_files`,
  `..._with_zero_byte_hash_mismatch`: see the zero-byte policy above.

## 6. Benchmark (`benchmark.py`, `benchmark_runs.py`, `per_paper_benchmark.py`)

`benchmark.py` launches a command and samples the RAM of its whole process tree, the data folder's
size, the disk used, the wall time and a heartbeat. Its outputs in `<data-dir>/logs/` are
`performance_samples_<run_id>.csv`, `performance_progress_<run_id>.json` and
`performance_summary_<run_id>.json`; `benchmark_runs.py` lists every run in
`benchmark_runs_overview.csv/.json` and marks the runs that have a heartbeat but no summary (cut off).

- A run with `--limit`, or without the references stage, is only a partial test.
- A run resumed after an interruption is a **separate** invocation: report its wall time apart, and
  never call the sum of resumed runs a single end-to-end wall time.
- Sampled RAM mean/peak and disk sizes have sampling limits; the Colab disk-used figure is not only the
  crawler's bytes.
- `per_paper_benchmark.py` crawls each selected paper alone, from scratch, in its own folder, and
  writes `paper_timings.csv` and `per_paper_summary.json`. This is the time of one paper processed
  alone, not its latency inside a concurrent crawl of 5,000 papers. `corpus_statistics.py
  --paper-timings` adds its distribution to the statistics.
