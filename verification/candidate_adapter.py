"""
Converte o que vem das APIs (módulo da Aryane) para um formato único,
o "candidato padrão", que todos os verificadores usam:

    {
        "source":       "crossref" | "openalex" | ...,
        "title":        str,
        "title_variants": [str, ...],   # ex.: título e título + subtítulo
        "authors":      [{"given": str, "family": str}, ...],
        "year":         int | None,
        "doi":          "10.xxxx/yyyy" | None,
        "venue":        str | None,     # journal ou booktitle
        "volume":       str | None,
        "number":       str | None,
        "pages":        "123--130" | None,
        "publisher":    str | None,
        "issn":         [str, ...],
        "type":         str | None,
        "is_retracted": bool | None,
        "url":          str | None,
        "_normalized":  True,
    }

Se a Aryane já devolver nesse formato, ótimo. Se devolver o JSON bruto
do Crossref ou do OpenAlex, este módulo converte sozinho.
"""

from .utils import normalize_doi, normalize_pages, parse_name, parse_year, split_bibtex_authors

KNOWN_SOURCES = {"crossref", "openalex", "semantic_scholar", "semanticscholar", "dblp", "arxiv"}


def _first(value):
    if isinstance(value, list):
        return value[0] if value else None
    return value


def _str_or_none(value):
    if value is None or value == "":
        return None
    return str(value)


# ---------------------------------------------------------------------------
# Crossref
# ---------------------------------------------------------------------------

def _crossref_year(raw):
    for key in ("issued", "published-print", "published-online", "published", "created"):
        parts = (raw.get(key) or {}).get("date-parts") or []
        if parts and parts[0] and parts[0][0]:
            return int(parts[0][0])
    return None


def _crossref_retracted(raw):
    for key in ("updated-by", "update-to"):
        for item in raw.get(key) or []:
            if "retract" in str(item.get("type", "")).lower():
                # 'updated-by' = este artigo foi retratado;
                # 'update-to'  = este registro É a nota de retratação
                return True
    title = str(_first(raw.get("title")) or "")
    return True if title.lower().startswith("retracted") else None


def _from_crossref(raw):
    title = _first(raw.get("title")) or ""
    subtitle = _first(raw.get("subtitle"))
    variants = [title] + ([f"{title}: {subtitle}"] if subtitle else [])
    return {
        "source": "crossref",
        "title": title,
        "title_variants": variants,
        "authors": [parse_name(a) for a in raw.get("author") or []],
        "year": _crossref_year(raw),
        "doi": normalize_doi(raw.get("DOI")),
        "venue": _first(raw.get("container-title")),
        "volume": _str_or_none(raw.get("volume")),
        "number": _str_or_none(raw.get("issue")),
        "pages": normalize_pages(raw.get("page")),
        "publisher": raw.get("publisher"),
        "issn": list(raw.get("ISSN") or []),
        "type": raw.get("type"),
        "is_retracted": _crossref_retracted(raw),
        "url": raw.get("URL"),
        "_normalized": True,
    }


# ---------------------------------------------------------------------------
# OpenAlex
# ---------------------------------------------------------------------------

def _from_openalex(raw):
    title = raw.get("title") or raw.get("display_name") or ""
    authors = []
    for authorship in raw.get("authorships") or []:
        name = (authorship.get("author") or {}).get("display_name") or authorship.get("raw_author_name")
        if name:
            authors.append(parse_name(name))
    location = raw.get("primary_location") or {}
    source = location.get("source") or {}
    biblio = raw.get("biblio") or {}
    first, last = biblio.get("first_page"), biblio.get("last_page")
    pages = f"{first}--{last}" if first and last and first != last else first
    return {
        "source": "openalex",
        "title": title,
        "title_variants": [title],
        "authors": authors,
        "year": parse_year(raw.get("publication_year")),
        "doi": normalize_doi(raw.get("doi")),
        "venue": source.get("display_name"),
        "volume": _str_or_none(biblio.get("volume")),
        "number": _str_or_none(biblio.get("issue")),
        "pages": normalize_pages(pages),
        "publisher": source.get("host_organization_name"),
        "issn": list(source.get("issn") or []),
        "type": raw.get("type"),
        "is_retracted": raw.get("is_retracted"),
        "url": raw.get("id"),
        "_normalized": True,
    }


# ---------------------------------------------------------------------------
# Formato padrão (ou parecido)
# ---------------------------------------------------------------------------

def _authors_from_any(value):
    if not value:
        return []
    if isinstance(value, str):
        return split_bibtex_authors(value)
    return [parse_name(a) for a in value]


def _from_standard(raw, source):
    title = raw.get("title") or ""
    if isinstance(title, list):
        title = _first(title) or ""
    venue = (raw.get("venue") or raw.get("journal") or raw.get("booktitle")
             or raw.get("container_title"))
    return {
        "source": source or raw.get("source") or "unknown",
        "title": title,
        "title_variants": raw.get("title_variants") or [title],
        "authors": _authors_from_any(raw.get("authors") or raw.get("author")),
        "year": parse_year(raw.get("year")),
        "doi": normalize_doi(raw.get("doi")),
        "venue": _first(venue),
        "volume": _str_or_none(raw.get("volume")),
        "number": _str_or_none(raw.get("number") or raw.get("issue")),
        "pages": normalize_pages(raw.get("pages") or raw.get("page")),
        "publisher": raw.get("publisher"),
        "issn": list(raw.get("issn") or []),
        "type": raw.get("type"),
        "is_retracted": raw.get("is_retracted"),
        "url": raw.get("url"),
        "_normalized": True,
    }


def normalize_candidate(raw, source=None):
    """Converte um resultado de API para o candidato padrão (ou None)."""
    if not isinstance(raw, dict):
        return None
    if raw.get("_normalized"):
        return raw
    src = (source or raw.get("source") or "").lower()
    if src == "crossref" or ("DOI" in raw and isinstance(raw.get("title"), list)):
        return _from_crossref(raw)
    if src == "openalex" or "authorships" in raw or str(raw.get("id", "")).startswith("https://openalex.org"):
        return _from_openalex(raw)
    return _from_standard(raw, src or None)


def collect_candidates(api_result):
    """
    Aceita o resultado da Aryane para UMA referência em qualquer destes formatos
    e devolve uma lista de candidatos padrão:

      - lista de resultados:                 [ {...}, {...} ]
      - dicionário por fonte:                {"crossref": [...], "openalex": [...]}
      - resposta bruta do Crossref:          {"message": {"items": [...]}}
      - envelope:                            {"results": [...]} / {"items": [...]}
      - um único resultado:                  {...}
    """
    if not api_result:
        return []

    if isinstance(api_result, list):
        found = [normalize_candidate(item) for item in api_result]
        return [c for c in found if c]

    if isinstance(api_result, dict):
        if "message" in api_result and isinstance(api_result["message"], dict):
            message = api_result["message"]
            items = message.get("items")
            return collect_candidates(
                [dict(i, source="crossref") for i in items] if items is not None
                else [dict(message, source="crossref")])

        for envelope in ("results", "items", "candidates"):
            if isinstance(api_result.get(envelope), list):
                return collect_candidates(api_result[envelope])

        if {k.lower() for k in api_result} & KNOWN_SOURCES:
            out = []
            for source, items in api_result.items():
                if items is None:
                    continue
                if isinstance(items, dict):
                    items = items.get("message", {}).get("items", [items["message"]]) \
                        if isinstance(items.get("message"), dict) else [items]
                for item in items:
                    cand = normalize_candidate(item, source)
                    if cand:
                        out.append(cand)
            return out

        cand = normalize_candidate(api_result)
        return [cand] if cand else []

    return []
