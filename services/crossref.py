from __future__ import annotations

from urllib.parse import quote

from services.common import (MAILTO, clean_doi, clean_title, empty_candidate,
                             first_author_family, http_get_json, to_int_year)

BASE = "https://api.crossref.org/works"


def _params(extra: dict | None = None) -> dict:
    p = dict(extra or {})

    # Email address for the API
    if MAILTO:
        p["mailto"] = MAILTO

    return p


def _first(lst):
    if isinstance(lst, list) and lst:
        return lst[0]
    return None


def _year(item: dict) -> int | None:
    # The year may appear in different fields
    for k in ("issued", "published-print", "published-online", "published"):
        parts = (item.get(k) or {}).get("date-parts") or [[None]]
        if parts and parts[0] and parts[0][0]:
            return int(parts[0][0])
    return None


def _retracted(item: dict) -> bool | None:
    # Check for retraction notices
    for upd in item.get("updated-by") or []:
        update_type = str(upd.get("type", "")).lower()
        if update_type in {"retraction", "withdrawal", "removal"}:
            return True

    # No notice does not confirm that the publication has not been retracted
    return None


def normalize(item: dict, query_type: str) -> dict:
    """Organize the data returned by Crossref."""

    c = empty_candidate("crossref", query_type)
    c["raw"] = item

    c["api_score"] = item.get("score")
    c["doi"] = clean_doi(item.get("DOI"))
    c["title"] = clean_title(_first(item.get("title")))
    c["year"] = _year(item)
    c["container_title"] = _first(item.get("container-title"))
    c["volume"] = item.get("volume")

    c["issue"] = item.get("issue") or (item.get("journal-issue") or {}).get("issue")
    c["pages"] = item.get("page")
    c["publisher"] = item.get("publisher")
    c["issn"] = item.get("ISSN") or []
    c["type"] = item.get("type")
    c["url"] = item.get("URL")
    c["language"] = item.get("language")
    c["is_retracted"] = _retracted(item)

    # Add authors in the project's format
    for a in item.get("author") or []:
        given, family = a.get("given"), a.get("family")

        c["authors"].append({
            "given": given,
            "family": family,
            "name": a.get("name") or " ".join(x for x in (given, family) if x) or None,
            "orcid": a.get("ORCID"),
        })

    return c


def query_by_doi(doi: str) -> dict | None:
    """Look up a reference by DOI."""

    doi = clean_doi(doi)
    if not doi:
        return None

    # Keep the DOI slashes in the URL
    data = http_get_json(f"{BASE}/{quote(doi, safe='/')}", _params())

    if not data or "message" not in data:
        return None

    return normalize(data["message"], "doi")


def query_by_title(title: str, authors: str | None = None,
                   year: int | str | None = None, rows: int = 5) -> list[dict]:
    """Search by title and use the author to help improve the results."""

    title = clean_title(title)
    if not title:
        return []

    params = {"query.bibliographic": title, "rows": rows}

    # Get the first author's family name
    family = first_author_family(authors)
    if family:
        params["query.author"] = family

    data = http_get_json(BASE, _params(params))
    items = ((data or {}).get("message") or {}).get("items") or []

    return [normalize(i, "title") for i in items]
