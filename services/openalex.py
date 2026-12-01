
from __future__ import annotations

import os
from urllib.parse import quote

from services.common import (clean_doi, clean_title, empty_candidate,
                             http_get_json, log)

BASE = "https://api.openalex.org/works"


def _headers() -> dict:
    # pega a chave do ambiente
    key = os.environ.get("OPENALEX_API_KEY", "")

    if not key:
        log.warning("OPENALEX_API_KEY não definida: o OpenAlex pode recusar consultas.")
        return {}

    # vai no header, para nao fica aparecendo na url
    return {"Authorization": f"Bearer {key}"}


def _split_name(display_name: str | None) -> tuple[str | None, str | None]:
    """Tenta separar o nome e o sobrenome."""

    if not display_name:
        return None, None

 
    parts = display_name.split()

    if len(parts) == 1:
        return None, parts[0]

    return " ".join(parts[:-1]), parts[-1]


def _pages(biblio: dict) -> str | None:
    fp = biblio.get("first_page")
    lp = biblio.get("last_page")

    if fp and lp:
        return f"{fp}-{lp}"

    return fp or None


def normalize(item: dict, query_type: str, rank: int | None = None) -> dict:
    """Organiza os dados do OpenAlex no formato do projeto."""

    c = empty_candidate("openalex", query_type)
    c["raw"] = item

    c["api_score"] = item.get("relevance_score")
    c["doi"] = clean_doi(item.get("doi"))
    c["title"] = clean_title(item.get("title") or item.get("display_name"))
    c["year"] = item.get("publication_year")

    # pegando os dados da revista ou do local de publicacao
    loc = item.get("primary_location") or {}
    src = loc.get("source") or {}

    c["container_title"] = src.get("display_name")
    c["publisher"] = src.get("host_organization_name")
    c["issn"] = src.get("issn") or ([src["issn_l"]] if src.get("issn_l") else [])

    biblio = item.get("biblio") or {}
    c["volume"] = biblio.get("volume")
    c["issue"] = biblio.get("issue")
    c["pages"] = _pages(biblio)

    c["type"] = item.get("type")
    c["url"] = loc.get("landing_page_url") or item.get("doi") or item.get("id")
    c["language"] = item.get("language")
    c["is_retracted"] = item.get("is_retracted")

    # autores
    for a in item.get("authorships") or []:
        author = a.get("author") or {}
        name = author.get("display_name")

        given, family = _split_name(name)

        c["authors"].append({
            "given": given,
            "family": family,
            "name": name,
            "orcid": author.get("orcid"),
        })

    return c


def query_by_doi(doi: str) -> dict | None:
    """Busca uma referencia pelo DOI."""

    doi = clean_doi(doi)

    if not doi:
        return None

    # consulta usando o doi
    data = http_get_json(
        f"{BASE}/doi:{quote(doi, safe='/')}",
        None,
        _headers()
    )

    if not data or "id" not in data:
        return None

    return normalize(data, "doi")


def query_by_title(title: str, authors: str | None = None,
                   year: int | str | None = None, rows: int = 5) -> list[dict]:
    """Busca pelo titulo no OpenAlex."""

    title = clean_title(title)

    if not title:
        return []

    # a busca por titulo ja retorna resultados relevantes
    # autor e ano ficam para a comparacao depois
    params = {
        "filter": f"title.search:{title.replace(',', ' ')}",
        "per-page": rows
    }

    data = http_get_json(BASE, params, _headers())
    items = (data or {}).get("results") or []

    return [normalize(i, "title") for i in items]
