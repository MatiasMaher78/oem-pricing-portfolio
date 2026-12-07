# Automotive OEM Pricing ETL

[English](README.md) · [Español](README.es.md)

[Full portfolio case](https://matiasmaher78.github.io/automation/scripts/2026/01/23/precios-oem.html)

## Implemented workflow and documented architecture

I designed, implemented and maintained the original Python OEM pricing ETL, bringing outsourced weekly execution in-house. I owned requirements, extraction, data quality rules, recovery and operational documentation, and documented its architecture with SQL, PostgreSQL, Apache Airflow, dbt and Azure Data Lake Gen2.

My Pricing batches processed **250–300 products per week**.

### Pipeline and technical decisions

I processed CSV/XLSX/XLS batches, preserved part IDs and OEM references, normalized queries and retrieved listings over HTTP with curl_cffi. I moved from browser automation to HTTP to reduce execution overhead. I parsed HTML with BeautifulSoup, filtered titles for relevance and applied P5/P95 percentiles before calculating the documented market-price range excluding VAT.

```text
Airflow → CSV/XLSX/XLS batch → Python/Pandas + curl_cffi
→ ADLS Gen2: responses and observations → PostgreSQL load
→ dbt-postgres: SQL, relevance, P5/P95 and tests
→ Python: XLSX/CSV → commercial team → review and ERP publication
```

`Units` means valid matching listings, not stock or sales. I retained unmatched products for review without assigning an automatic price. The commercial team calculated margins, obtained management approval and loaded prices into the ERP.

I added persistent TTL caching, controlled retries, an availability check, checkpoints, logs, a CLI and automated tests. I retained CSV output as a fallback for XLSX export failures. These decisions supported recovery of long batches and recurring delivery.

### Results and continuity

The original system processed **250–300 products per week in approximately five hours per batch**. I removed the execution dependency on a contractor whose unavailability could delay delivery by **one or two days**. I handed over the pipeline in **October 2026**, operational, documented and tested; the handover account records its continued use as a weekly internal service. These figures belong to the original Python system.

### Orchestration, storage and transformation

I documented the following responsibilities to separate acquisition, persistence, SQL transformation and delivery. The verified implementation and historical results belong to the original Python ETL; the SQL/cloud components describe the documented architecture.

| Component | Responsibility in the pipeline |
|---|---|
| Apache Airflow | Coordinate the weekly batch, extraction, loading, dbt models, checks and export; recover failed tasks. |
| Azure Data Lake Gen2 | Preserve inputs, responses, observations and reports versioned by batch. |
| Python loader and PostgreSQL | Load observations transactionally from ADLS; PostgreSQL executes SQL transformations. |
| dbt Core with `dbt-postgres` | Model staging and aggregates by OEM context, apply specified relevance and P5/P95 rules, and run uniqueness, relationship and range tests. |
| Python exporter | Generate XLSX/CSV from approved results for commercial review. |

In the documented architecture, stable batch keys and idempotent loading support recovery without duplicate results. Observations are aggregated by OEM context and mapped to input parts without multiplying counts. Airflow coordinates PostgreSQL loading, dbt models and tests, and export. Retained ADLS snapshots support reproduction of a run rather than treating current prices as historical observations.

**Stack:** Python · SQL · Pandas · curl_cffi · PostgreSQL · Apache Airflow · dbt · dbt-postgres · Azure Data Lake Gen2 · pytest. I retained BeautifulSoup for parsing and XLSX/CSV for delivery.

### Public evidence

The [sanitized core on GitHub](https://github.com/MatiasMaher78/oem-pricing-portfolio) uses Books to Scrape. It retains extraction, parsing, percentiles, caching and fixture-based tests; it excludes real OEM input, relevance, `Units`, checkpoints, the availability check and CSV fallback from the private system.

![Enterprise workflow — not runnable infrastructure included in the demo.](assets/architecture/pricing-pipeline-en.svg)

## Public demo and runnable scope

This repository runs only the sanitized HTTP core against Books to Scrape. Its install commands do not install or deploy SQL/PostgreSQL, Apache Airflow, dbt, dbt-postgres or ADLS services. The enterprise pipeline above is context, not runnable infrastructure included in this demo.

## Demo vs production

| Included in this demo | Production only (not included) |
| --- | --- |
| curl_cffi HTTP client with a browser-like profile | Batch input from CSV/XLSX/XLS files of OEM references |
| HTML parsing with BeautifulSoup | Title relevance filtering against each OEM query |
| P5/P95 min/max filtering with fallback | Matching-listing count per part (Units) |
| TTL cache, retries with fixed backoff, jittered delay between pages | Incremental checkpoints for long batches |
| Detection log for anomalies | Automated availability check before each batch |
| pytest suite on local HTML fixtures | CSV fallback when XLSX export fails |

## What It Does

The scraper visits catalogue pages, parses book cards, extracts title, price, availability, rating, source page, and item URL, then writes:

- `Output/books_output.xlsx` with row-level catalogue data
- `Output/summary.json` with min/max price summary after robust filtering
- `Output/cache.json` with TTL-based page cache
- `Output/detection_log.txt` only when anomalous events occur

## Why This Design

### curl_cffi HTTP Client

The project uses `curl_cffi` with a browser-like request profile to keep the runtime lightweight while preserving realistic HTTP behavior. This is faster and simpler than driving a full browser for pages where the HTML is already server-rendered.

### BeautifulSoup Parsing

Books to Scrape returns straightforward HTML product cards. BeautifulSoup keeps selectors readable and makes tests easy to write against local fixture HTML.

### P5/P95 Price Filtering

The `filter_prices_for_minmax()` helper uses percentiles P5/P95 to reduce the effect of extreme values when reporting a min/max range. If filtering leaves too little data, it falls back to the original sample instead of over-pruning small batches.

This is useful for catalogue-style scraping where occasional anomalous prices can distort summary statistics.

### Cache With TTL

A JSON cache avoids repeated page downloads during development and scheduled runs. Each cache entry has `cached_at`; stale entries expire after `CACHE_TTL_DAYS`.

### Retry, Backoff, and Jitter

The scraper uses fixed retry backoff (`2`, `5`, `10` seconds by default) and random jitter between page requests. This models responsible rate limiting for repeatable scraping workflows.

### Detection Log

`Output/detection_log.txt` is separate from normal output. It records only unusual conditions:

- suspicious HTTP status codes (`403`, `429`, `503`)
- invalid HTML signatures
- exhausted retries
- configuration errors such as a URL missing a host

Clean runs do not create noise.

## Project Structure

```text
.
|-- scraper.py
|-- tests/
|   |-- fixtures/
|   |   `-- books_page.html
|   `-- test_scraper.py
|-- .env.example
|-- requirements.txt
|-- requirements-dev.txt
|-- pyproject.toml
|-- LICENSE
`-- README.md
```

Runtime folders such as `Output/` are ignored by Git.

## Setup

```bash
python -m venv .venv

# Windows
.\.venv\Scripts\Activate.ps1

# macOS/Linux
source .venv/bin/activate

python -m pip install -r requirements.txt
python -m pip install -r requirements-dev.txt
```

Optional environment file:

```bash
cp .env.example .env
```

`.env.example` defaults to the public sandbox:

```text
TARGET_BASE_URL=https://books.toscrape.com
CACHE_TTL_DAYS=7
```

## Usage

```bash
python scraper.py --batch 40 --start 0 --delay 0.2 --timeout 30 --max-pages 3
```

Useful options:

| Option | Purpose |
| --- | --- |
| `--batch` | Number of catalogue items to output |
| `--start` | Zero-based item offset |
| `--delay` | Base delay between page requests; actual sleep uses jitter |
| `--timeout` | HTTP timeout in seconds |
| `--max-pages` | Maximum catalogue pages to scan |
| `--output-folder` | Runtime output directory |
| `--verbose` | Reserved for more detailed local diagnostics |

## Testing

Tests use local HTML fixtures and do not require internet access:

```bash
python -m pytest -q
```

The test suite covers:

- HTML parsing for the Books to Scrape card structure
- price extraction
- P5/P95 filtering and fallback behavior
- query normalization
- cache TTL behavior
- detection logging for suspicious status and invalid HTML
- clean run behavior without detection-log noise

## Smoke Test

A real smoke test can be run manually against the public sandbox:

```bash
python scraper.py --batch 5 --start 0 --delay 0.2 --timeout 30 --max-pages 1
```

Expected behavior: the command writes `Output/books_output.xlsx`, creates/updates `Output/cache.json`, prints a summary, and only creates `Output/detection_log.txt` if an anomaly is encountered.

## License

MIT
