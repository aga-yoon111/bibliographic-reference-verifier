
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import time
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")
log = logging.getLogger("services")

# Email address for the Crossref API
MAILTO = os.environ.get("BIB_MAILTO", "")

USER_AGENT = f"bibliographic-reference-verifier/0.1 (mailto:{MAILTO or 'not-set'})"

TIMEOUT = 20
MAX_RETRIES = 4

CACHE_DIR = Path(os.environ.get("BIB_CACHE_DIR", str(Path(__file__).resolve().parent.parent / "data/cache")))

# Disable caching if BIB_NO_CACHE is set to a nonempty value
USE_CACHE = os.environ.get("BIB_NO_CACHE", "") == ""

_session: requests.Session | None = None


class ServiceError(Exception):
    """An online lookup failed, rather than returning no matching records."""


def _get_session() -> requests.Session:
    # Create the session once so it can be reused
    global _session

    if _session is None:
        _session = requests.Session()
        _session.headers.update({"User-Agent": USER_AGENT})

    return _session

# Requests and caching
def _cache_path(url: str, params: dict | None) -> Path:
    # Use a hash so each query has its own cache file
    raw = url + "?" + json.dumps(params or {}, sort_keys=True)
    return CACHE_DIR / (hashlib.sha1(raw.encode()).hexdigest() + ".json")


def http_get_json(
    url: str,
    params: dict | None = None,
    headers: dict | None = None
) -> dict | None:
    """Return JSON, return None for a missing record, or raise ServiceError on failure."""

    cache_file = _cache_path(url, params)

    # First check whether this query has already been cached
    if USE_CACHE and cache_file.exists():
        try:
            return json.loads(cache_file.read_text(encoding="utf-8"))
        except Exception:
            # If the cache file is invalid, make the request normally
            pass

    last_error = "The provider did not respond"
    for attempt in range(MAX_RETRIES):
        try:
            resp = _get_session().get(
                url,
                params=params,
                headers=headers,
                timeout=TIMEOUT
            )

        except requests.RequestException as err:
            log.warning("Connection error: %s", err)
            last_error = "The connection failed or timed out"

            # Wait briefly before retrying
            if attempt + 1 < MAX_RETRIES:
                time.sleep(2 ** attempt)
            continue

        if resp.status_code == 404:
            # The record was not found
            _save_cache(cache_file, None)
            return None

        if resp.status_code == 429 or resp.status_code >= 500:
            last_error = f"HTTP {resp.status_code} after retries"
            try:
                wait = float(resp.headers.get("Retry-After", 2 ** attempt))
            except (TypeError, ValueError):
                wait = 2 ** attempt

            log.warning(
                "HTTP %s error, retrying in %.0fs",
                resp.status_code,
                wait
            )

            if attempt + 1 < MAX_RETRIES:
                time.sleep(max(0, min(wait, 30)))
            continue

        if resp.status_code != 200:
            log.error("HTTP %s error at %s", resp.status_code, url)
            raise ServiceError(f"HTTP {resp.status_code}")

        try:
            data = resp.json()
        except ValueError:
            log.error("The response was not valid JSON")
            raise ServiceError("The provider returned invalid JSON") from None

        _save_cache(cache_file, data)
        return data

    log.error("Could not fetch %s after %d attempts",
              url, MAX_RETRIES)

    raise ServiceError(last_error)


def _save_cache(path: Path, data: Any) -> None:
    # Save the response to avoid querying the API again
    if not USE_CACHE:
        return

    try:
        path.parent.mkdir(parents=True, exist_ok=True)

        path.write_text(
            json.dumps(data, ensure_ascii=False),
            encoding="utf-8"
        )

    except OSError:
        # Continue normally if the cache cannot be saved
        pass



# Cleaning data from BibTeX

def clean_title(title: str | None) -> str:
    """Remove braces and extra whitespace from the title."""

    if not title:
        return ""

    title = re.sub(r"[{}]", "", title)

    return re.sub(r"\s+", " ", title).strip()


# Regex for finding a DOI even when it is part of a URL
_DOI_RE = re.compile(r"10\.\d{4,9}/[^\s\"<>]+", re.IGNORECASE)


def clean_doi(value: str | None) -> str | None:
    """Try to extract just the DOI."""

    if not value:
        return None

    match = _DOI_RE.search(value.strip())

    if not match:
        return None

    # Remove any trailing punctuation
    return match.group(0).rstrip(".,;)").lower()


def get_doi_from_fields(fields: dict) -> str | None:
    # Try the DOI field first, then the URL field
    return clean_doi(fields.get("doi")) or clean_doi(fields.get("url"))


def first_author_family(author_field: str | None) -> str | None:
    """Get the first author's family name."""

    if not author_field:
        return None

    # BibTeX authors are usually separated by "and"
    first = re.split(r"\s+and\s+", author_field.strip(), maxsplit=1)[0]

    first = clean_title(first)

    if "," in first:
        return first.split(",")[0].strip() or None

    parts = first.split()

    return parts[-1] if parts else None


def to_int_year(value: Any) -> int | None:
    # Look for a year between 1500 and 2099
    match = re.search(r"\b(1[5-9]\d\d|20\d\d)\b", str(value or ""))

    if match:
        return int(match.group(1))

    return None


# Required candidate format

def empty_candidate(source: str, query_type: str) -> dict:
    """Create an empty candidate to keep the format consistent."""

    return {
        "source": source,             # crossref or openalex
        "query_type": query_type,     # doi or title
        "api_score": None,
        "doi": None,
        "title": None,
        "authors": [],                # List of authors
        "year": None,
        "container_title": None,      # Journal, book, or proceedings
        "volume": None,
        "issue": None,
        "pages": None,
        "publisher": None,
        "issn": [],
        "type": None,
        "url": None,
        "language": None,
        "is_retracted": None,         # Can be true, false, or unknown
        "raw": None,                  # Original API response
    }
