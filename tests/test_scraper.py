import json
from datetime import datetime, timedelta

import pandas as pd
import pytest

import scraper


def fixture_html():
    return open("tests/fixtures/books_page.html", encoding="utf-8").read()


def test_parse_price():
    assert scraper.parse_price("?51.77") == 51.77
    assert scraper.parse_price("no price") is None


def test_normalize_query():
    assert scraper.normalize_query("  A   Light  ") == "a light"


def test_parse_books_html_extracts_cards():
    items = scraper.parse_books_html(fixture_html(), page=1, base_url="https://books.toscrape.com")
    assert len(items) == 2
    assert items[0].title == "A Light in the Attic"
    assert items[0].price == 51.77
    assert items[0].availability == "In stock"
    assert items[0].rating == "Three"
    assert items[0].url == "https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html"


def test_is_valid_response_html():
    assert scraper.is_valid_response_html(fixture_html()) is True
    assert scraper.is_valid_response_html("<html>blocked</html>") is False


def test_filter_prices_for_minmax_removes_outlier():
    prices = [10.0] * 10 + [500.0]
    filtered, meta = scraper.filter_prices_for_minmax(prices)
    assert 500.0 not in filtered
    assert meta["filter_applied"] == 1.0
    assert meta["used_fallback"] == 0.0


def test_filter_prices_for_minmax_fallback_when_too_small():
    prices = [1.0, 100.0, 1000.0]
    filtered, meta = scraper.filter_prices_for_minmax(prices)
    assert filtered == prices
    assert meta["used_fallback"] == 1.0


def test_items_to_dataframe():
    items = scraper.parse_books_html(fixture_html(), page=1, base_url="https://books.toscrape.com")
    df = scraper.items_to_dataframe(items)
    assert list(df.columns) == ["Title", "Price", "Availability", "Rating", "Page", "URL"]
    assert isinstance(df, pd.DataFrame)


def test_cache_store_skips_expired(tmp_path):
    path = tmp_path / "cache.json"
    expired = (datetime.now() - timedelta(days=scraper.CACHE_TTL_DAYS)).isoformat()
    path.write_text(json.dumps({"page:1": {"cached_at": expired, "items": []}}), encoding="utf-8")
    cache = scraper.CacheStore(str(path)).load()
    assert "page:1" not in cache


def test_detection_logger_writes_event(tmp_path):
    path = tmp_path / "detection_log.txt"
    logger = scraper.DetectionLogger(str(path))
    logger.log("suspicious_status", "HTTP status 403", page=2, url="https://example.test/page")
    text = path.read_text(encoding="utf-8")
    assert "event=suspicious_status" in text
    assert "HTTP status 403" in text
    assert "page=2" in text


def test_suspicious_status_logged(tmp_path):
    log_path = tmp_path / "detection_log.txt"
    detection_logger = scraper.DetectionLogger(str(log_path))

    class FakeResponse:
        status_code = 403
        text = "blocked"
        def raise_for_status(self):
            raise RuntimeError("HTTP 403")

    class FakeSession:
        def get(self, url, timeout=30):
            return FakeResponse()

    config = scraper.ScraperConfig(base_url="https://books.toscrape.com")
    client = scraper.BooksClient.__new__(scraper.BooksClient)
    client.config = config
    client.session = FakeSession()
    client.detection_logger = detection_logger
    with pytest.raises(RuntimeError, match="HTTP 403"):
        client.fetch_page(1)
    assert "event=suspicious_status" in log_path.read_text(encoding="utf-8")


def test_clean_run_does_not_create_detection_log(tmp_path, monkeypatch):
    class FakeClient:
        def __init__(self, config, detection_logger):
            self.config = config
            self.detection_logger = detection_logger
        def page_url(self, page):
            return "https://books.toscrape.com/"
        def fetch_page(self, page):
            return fixture_html()
        def close(self):
            pass

    monkeypatch.setattr(scraper, "BooksClient", FakeClient)
    monkeypatch.setattr(scraper.time, "sleep", lambda seconds: None)
    out = tmp_path / "Output"
    args = scraper.build_parser().parse_args(["--batch", "2", "--start", "0", "--max-pages", "1", "--output-folder", str(out)])
    scraper.run(args)
    assert not (out / scraper.DETECTION_LOG_FILENAME).exists()
