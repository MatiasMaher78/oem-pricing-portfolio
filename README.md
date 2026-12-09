# Automotive OEM Pricing ETL

[English](README.md) · [Español](README.es.md) · [Portfolio](https://matiasmaher78.github.io/automation/scripts/2026/01/23/precios-oem.html)

I designed, implemented and maintained the original Python OEM pricing ETL, bringing outsourced weekly execution in-house. I owned requirements, extraction, data quality rules, recovery and operational documentation.

The original system processed **250–300 products per week in approximately five hours per batch**. I removed the execution dependency on a contractor whose unavailability could delay delivery by **one or two days**. I handed over the pipeline in **October 2026**, operational, documented and tested; I confirmed in my handover documentation that it remained in weekly use as an internal service. These figures belong to the original Python system.

## Workflow I built

![Automotive OEM Pricing ETL](assets/architecture/pricing-original-en.svg)

**Stack:** Python · Pandas · curl_cffi · BeautifulSoup · HTTP Web Scraping · ETL · pytest · CLI · XLSX/CSV.

## Public demo and runnable scope

In this demo I publish the HTTP core against Books to Scrape: extraction, parsing, percentiles, caching and fixture-based tests. I kept business OEM data, enterprise relevance rules and private artifacts out of the demo.

## Demo vs production

| Included in this demo | Production only (not included) |
| --- | --- |
| curl_cffi HTTP client with a browser-like profile | Batch input from CSV/XLSX/XLS files of OEM references |
| HTML parsing with BeautifulSoup | Title relevance filtering against each OEM query |
| P5/P95 min/max filtering with fallback | Matching-listing count per part (Units) |
| TTL cache, retries with fixed backoff, jittered delay between pages | Incremental checkpoints for long batches |
| Detection log for anomalies | Automated availability check before each batch |
| pytest suite on local HTML fixtures | CSV fallback when XLSX export fails |

## What it does

The scraper visits catalog pages, parses book cards, extracts title, price, availability, rating, source page, and item URL, then writes:

- `Output/books_output.xlsx` with row-level catalog data
- `Output/summary.json` with min/max price summary after robust filtering
- `Output/cache.json` with TTL-based page cache
- `Output/detection_log.txt` only when anomalous events occur

## Why this design

### curl_cffi HTTP Client

The project uses `curl_cffi` with a browser-like request profile to keep the runtime lightweight while preserving realistic HTTP behavior. This is faster and simpler than driving a full browser for pages where the HTML is already server-rendered.

### BeautifulSoup Parsing

Books to Scrape returns straightforward HTML product cards. BeautifulSoup keeps selectors readable and makes tests easy to write against local fixture HTML.

### P5/P95 Price Filtering

The `filter_prices_for_minmax()` helper uses percentiles P5/P95 to reduce the effect of extreme values when reporting a min/max range. If filtering leaves too little data, it falls back to the original sample instead of over-pruning small batches.

This is useful for catalog-style scraping where occasional anomalous prices can distort summary statistics.

### Cache with ttl

A JSON cache avoids repeated page downloads during development and scheduled runs. Each cache entry has `cached_at`; stale entries expire after `CACHE_TTL_DAYS`.

### Retry, backoff, and jitter

The scraper uses fixed retry backoff (`2`, `5`, `10` seconds by default) and random jitter between page requests. This models responsible rate limiting for repeatable scraping workflows.

### Detection log

`Output/detection_log.txt` is separate from normal output. It records only unusual conditions:

- suspicious HTTP status codes (`403`, `429`, `503`)
- invalid HTML signatures
- exhausted retries
- configuration errors such as a URL missing a host

Clean runs do not create noise.

## Project structure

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
|-- assets/architecture/
|-- README.es.md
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
| `--batch` | Number of catalog items to output |
| `--start` | Zero-based item offset |
| `--delay` | Base delay between page requests; actual sleep uses jitter |
| `--timeout` | HTTP timeout in seconds |
| `--max-pages` | Maximum catalog pages to scan |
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

## Smoke test

A real smoke test can be run manually against the public sandbox:

```bash
python scraper.py --batch 5 --start 0 --delay 0.2 --timeout 30 --max-pages 1
```

Expected behavior: the command writes `Output/books_output.xlsx`, creates/updates `Output/cache.json`, prints a summary, and only creates `Output/detection_log.txt` if an anomaly is encountered.

## License

MIT
