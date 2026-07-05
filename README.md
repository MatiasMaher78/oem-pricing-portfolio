# Portfolio Scraping Engine - Books to Scrape Demo

This repository is a public, self-contained portfolio version of a resilient scraping pipeline. It targets [Books to Scrape](https://books.toscrape.com), a public sandbox explicitly built for practicing web scraping, and extracts catalogue prices and metadata into structured outputs.

The goal is to demonstrate architecture and engineering decisions rather than target a production website. The code is intentionally generic: endpoints, runtime outputs, cache files, and local environment values are separated from the implementation.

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
