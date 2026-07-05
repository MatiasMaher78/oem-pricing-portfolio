import argparse
import json
import os
import random
import re
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from urllib.parse import urljoin, urlparse

import pandas as pd
from bs4 import BeautifulSoup

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

DEFAULT_BASE_URL = os.environ.get("TARGET_BASE_URL", "https://books.toscrape.com").rstrip("/")
DEFAULT_BATCH = 100
DEFAULT_BACKOFF = [2, 5, 10]
CACHE_TTL_DAYS = int(os.environ.get("CACHE_TTL_DAYS", "7"))
DETECTION_LOG_FILENAME = "detection_log.txt"
SUSPICIOUS_STATUS_CODES = {403, 429, 503}


def _validate_url_has_host(url: str, *, name: str = "TARGET_BASE_URL") -> None:
    if not urlparse(url).netloc:
        raise ValueError(f"{name} is misconfigured: missing host")


@dataclass
class BookItem:
    title: str
    price: float
    availability: str
    rating: str
    page: int
    url: str


@dataclass
class ScraperConfig:
    base_url: str = DEFAULT_BASE_URL
    timeout: int = 30
    delay: float = 0.2
    max_pages: int = 3
    retry_delays: Tuple[int, ...] = tuple(DEFAULT_BACKOFF)
    cache_path: Optional[str] = None
    detection_log_path: Optional[str] = None
    verbose: bool = False


class DetectionLogger:
    def __init__(self, path: Optional[str] = None):
        self.path = path
        self.events_written = 0

    def log(self, event_type: str, detail: str, *, page: Optional[int] = None, url: str = "") -> None:
        if not self.path:
            return
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().isoformat(timespec="seconds")
        page_text = "" if page is None else str(page)
        clean_detail = " ".join(str(detail).split())
        line = f"{timestamp}\tpage={page_text}\turl={url}\tevent={event_type}\tdetail={clean_detail}\n"
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(line)
        self.events_written += 1


def normalize_query(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "").strip()).lower()


def parse_price(text: str) -> Optional[float]:
    match = re.search(r"([0-9]+(?:\.[0-9]{2})?)", text.replace(",", ""))
    if not match:
        return None
    return float(match.group(1))


def filter_prices_for_minmax(prices: List[float]) -> Tuple[List[float], Dict[str, Optional[float]]]:
    original_prices = list(prices)
    original_count = len(original_prices)
    original_min = min(original_prices) if original_prices else None
    original_max = max(original_prices) if original_prices else None
    meta: Dict[str, Optional[float]] = {
        "original_count": float(original_count),
        "filtered_count": float(original_count),
        "original_min": original_min,
        "original_max": original_max,
        "filtered_min": original_min,
        "filtered_max": original_max,
        "p5": None,
        "p95": None,
        "lower_bound": None,
        "upper_bound": None,
        "used_fallback": 0.0,
        "filter_applied": 0.0,
    }
    if original_count < 2:
        return original_prices, meta
    series = pd.Series(original_prices, dtype="float64")
    p5 = float(series.quantile(0.05))
    p95 = float(series.quantile(0.95))
    filtered_prices = [p for p in original_prices if p5 <= p <= p95]
    meta.update({
        "filtered_count": float(len(filtered_prices)),
        "filtered_min": min(filtered_prices) if filtered_prices else None,
        "filtered_max": max(filtered_prices) if filtered_prices else None,
        "p5": p5,
        "p95": p95,
        "lower_bound": p5,
        "upper_bound": p95,
        "filter_applied": 1.0,
    })
    if len(filtered_prices) < 2:
        meta["used_fallback"] = 1.0
        return original_prices, meta
    return filtered_prices, meta


def is_valid_response_html(html: str) -> bool:
    return bool(html and "product_pod" in html and "price_color" in html)


def parse_books_html(html: str, *, page: int, base_url: str) -> List[BookItem]:
    soup = BeautifulSoup(html, "lxml")
    items: List[BookItem] = []
    for card in soup.select("article.product_pod"):
        title_link = card.select_one("h3 a")
        price_node = card.select_one("p.price_color")
        availability_node = card.select_one("p.instock.availability")
        rating_node = card.select_one("p.star-rating")
        if not title_link or not price_node:
            continue
        price = parse_price(price_node.get_text(" ", strip=True))
        if price is None:
            continue
        rating_classes = rating_node.get("class", []) if rating_node else []
        rating = next((cls for cls in rating_classes if cls != "star-rating"), "")
        href = title_link.get("href", "")
        items.append(BookItem(
            title=title_link.get("title") or title_link.get_text(" ", strip=True),
            price=price,
            availability=availability_node.get_text(" ", strip=True) if availability_node else "",
            rating=rating,
            page=page,
            url=urljoin(base_url + "/", href),
        ))
    return items


class CacheStore:
    def __init__(self, path: Optional[str]):
        self.path = path

    def load(self) -> Dict[str, dict]:
        if not self.path or not os.path.exists(self.path):
            return {}
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
        except Exception:
            return {}
        now = datetime.now()
        out: Dict[str, dict] = {}
        for key, value in raw.items():
            try:
                cached_at = value.get("cached_at")
                if cached_at:
                    age = now - datetime.fromisoformat(cached_at)
                    if age.days >= CACHE_TTL_DAYS:
                        continue
                out[key] = value
            except Exception:
                continue
        return out

    def save(self, cache: Dict[str, dict]) -> None:
        if not self.path:
            return
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as fh:
            json.dump(cache, fh, indent=2, ensure_ascii=False)


class BooksClient:
    def __init__(self, config: ScraperConfig, detection_logger: DetectionLogger):
        from curl_cffi import requests as cffi_requests
        _validate_url_has_host(config.base_url)
        self.config = config
        self.session = cffi_requests.Session(impersonate="chrome124")
        self.detection_logger = detection_logger

    def page_url(self, page: int) -> str:
        if page <= 1:
            return self.config.base_url + "/"
        return f"{self.config.base_url}/catalogue/page-{page}.html"

    def fetch_page(self, page: int) -> str:
        url = self.page_url(page)
        response = self.session.get(url, timeout=self.config.timeout)
        if getattr(response, "status_code", None) in SUSPICIOUS_STATUS_CODES:
            self.detection_logger.log("suspicious_status", f"HTTP status {response.status_code}", page=page, url=url)
        response.raise_for_status()
        return response.text

    def close(self) -> None:
        self.session.close()


class BooksScraper:
    def __init__(self, config: ScraperConfig):
        self.config = config
        self.detection_logger = DetectionLogger(config.detection_log_path)
        self.cache_store = CacheStore(config.cache_path)
        self.cache = self.cache_store.load()
        self.client = BooksClient(config, self.detection_logger)

    def close(self) -> None:
        self.cache_store.save(self.cache)
        self.client.close()

    def get_page_items(self, page: int) -> List[BookItem]:
        cache_key = f"page:{page}"
        cached = self.cache.get(cache_key)
        if cached:
            return [BookItem(**item) for item in cached.get("items", [])]
        url = self.client.page_url(page)
        for attempt, delay in enumerate([0, *self.config.retry_delays], start=1):
            if delay:
                time.sleep(delay)
            try:
                html = self.client.fetch_page(page)
                if not is_valid_response_html(html):
                    self.detection_logger.log("invalid_html", f"attempt={attempt} html_length={len(html)}", page=page, url=url)
                    raise ValueError("HTML did not match expected catalogue signatures")
                items = parse_books_html(html, page=page, base_url=self.config.base_url)
                self.cache[cache_key] = {"cached_at": datetime.now().isoformat(), "items": [item.__dict__ for item in items]}
                return items
            except Exception as exc:
                if "URL rejected" in str(exc) or "missing host" in str(exc):
                    self.detection_logger.log("config_error", str(exc), page=page, url=url)
                if attempt > len(self.config.retry_delays):
                    self.detection_logger.log("retries_exhausted", str(exc), page=page, url=url)
                    raise
        return []

    def scrape(self, *, start: int, batch: int) -> List[BookItem]:
        needed = start + batch
        all_items: List[BookItem] = []
        for page in range(1, self.config.max_pages + 1):
            page_items = self.get_page_items(page)
            if not page_items:
                break
            all_items.extend(page_items)
            if len(all_items) >= needed:
                break
            if self.config.delay > 0:
                time.sleep(random.uniform(self.config.delay, self.config.delay * 2))
        return all_items[start:start + batch]


def items_to_dataframe(items: List[BookItem]) -> pd.DataFrame:
    return pd.DataFrame([{
        "Title": item.title,
        "Price": item.price,
        "Availability": item.availability,
        "Rating": item.rating,
        "Page": item.page,
        "URL": item.url,
    } for item in items])


def run(args: argparse.Namespace) -> int:
    output_dir = Path(args.output_folder)
    output_dir.mkdir(parents=True, exist_ok=True)
    config = ScraperConfig(
        base_url=args.base_url.rstrip("/"), timeout=args.timeout, delay=args.delay, max_pages=args.max_pages,
        cache_path=str(output_dir / "cache.json"), detection_log_path=str(output_dir / DETECTION_LOG_FILENAME), verbose=args.verbose,
    )
    scraper = BooksScraper(config)
    try:
        items = scraper.scrape(start=args.start, batch=args.batch)
    finally:
        scraper.close()
    df = items_to_dataframe(items)
    output_path = output_dir / "books_output.xlsx"
    df.to_excel(output_path, index=False)
    prices = [item.price for item in items]
    filtered, meta = filter_prices_for_minmax(prices)
    summary = {
        "items": len(items), "filtered_prices": len(filtered),
        "min_price": min(filtered) if filtered else None, "max_price": max(filtered) if filtered else None,
        "filter_meta": meta, "output": str(output_path),
    }
    with open(output_dir / "summary.json", "w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2)
    if scraper.detection_logger.events_written:
        print(f"[NOTICE] {scraper.detection_logger.events_written} detection events logged. Review {output_dir / DETECTION_LOG_FILENAME}")
    print(json.dumps(summary, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Responsible catalogue scraper demo for Books to Scrape")
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    parser.add_argument("--output-folder", default="Output")
    parser.add_argument("--batch", type=int, default=DEFAULT_BATCH)
    parser.add_argument("--start", type=int, default=0)
    parser.add_argument("--delay", type=float, default=0.2)
    parser.add_argument("--timeout", type=int, default=30)
    parser.add_argument("--max-pages", type=int, default=3)
    parser.add_argument("--move-to-done", action="store_true", help="Accepted for workflow compatibility; no input files are moved in this demo")
    parser.add_argument("--verbose", action="store_true")
    return parser


if __name__ == "__main__":
    raise SystemExit(run(build_parser().parse_args()))
