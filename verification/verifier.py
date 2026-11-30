"""
Ponto de entrada da verificação.

    results = verify_all(records, api_results)

- records: o que o parser da Ágata devolve (lista de referências).
- api_results: o que a Aryane devolve, organizado pela chave da referência:
      {"silva2020": [candidato, candidato, ...], ...}
  ou  {"silva2020": {"crossref": [...], "openalex": [...]}, ...}
  (ver candidate_adapter.collect_candidates para todos os formatos aceitos)

Retorna {chave: resultado_da_verificacao}. Esse resultado vai para
enrichment.metadata_enricher.build_approved_updates() e para o relatório do Otávio.
"""

import json

from .author_checker import check_authors
from .candidate_adapter import collect_candidates
from .doi_checker import check_doi, check_doi_target
from .metadata_checker import (INVALID, MATCH, MINOR, MISMATCH, MISSING_ORIGINAL, check_simple_field,
                               check_title, check_venue, check_year, find_missing_fields)
from .publication_checker import check_ranking, check_retraction, check_venue_lists
from .utils import as_plain_record, normalize_doi

VERIFIED = "verified"
NEEDS_REVIEW = "needs_review"
NOT_FOUND = "not_found"

VERIFIED_MIN_CONFIDENCE = 0.90
REVIEW_MIN_CONFIDENCE = 0.70

WEIGHTS = {"title": 0.60, "author": 0.25, "year": 0.15}


# ---------------------------------------------------------------------------
# Pontuação de um candidato
# ---------------------------------------------------------------------------

def score_candidate(fields, candidate):
    """Confiança (0 a 1) de que o candidato é a mesma publicação da referência."""
    title = check_title(fields.get("title"), candidate)
    authors = check_authors(fields.get("author"), candidate.get("authors"))
    year = check_year(fields.get("year"), candidate)

    parts = {"title": title, "author": authors, "year": year}
    usable = {k: r for k, r in parts.items() if r["status"] not in (MISSING_ORIGINAL, "missing_candidate")}
    if "title" not in usable:
        confidence = 0.0
    else:
        total = sum(WEIGHTS[k] for k in usable)
        confidence = sum(WEIGHTS[k] * r["score"] for k, r in usable.items()) / total

    # DOI idêntico + título parecido = praticamente certeza
    orig_doi, cand_doi = normalize_doi(fields.get("doi")), normalize_doi(candidate.get("doi"))
    if orig_doi and orig_doi == cand_doi and title["score"] >= 0.80:
        confidence = max(confidence, 0.97)

    return round(confidence, 4), parts


def select_best_candidate(fields, candidates):
    scored = []
    for cand in candidates:
        confidence, parts = score_candidate(fields, cand)
        scored.append((confidence, cand, parts))
    scored.sort(key=lambda item: item[0], reverse=True)
    return scored


# ---------------------------------------------------------------------------
# Verificação de uma referência
# ---------------------------------------------------------------------------

def _issues_from(checks, doi_target, missing, retraction, venue_quality):
    issues = []
    title = checks.get("title", {})
    if title.get("status") == MISMATCH:
        issues.append("title_mismatch")
    elif title.get("status") == MINOR:
        issues.append("title_minor_difference")

    author = checks.get("author", {})
    issues.extend(author.get("issues", []))

    year = checks.get("year", {})
    if year.get("status") == MISMATCH:
        issues.append("year_mismatch")
    elif year.get("status") == MINOR:
        issues.append("year_off_by_one")

    doi = checks.get("doi", {})
    if doi.get("status") == INVALID:
        issues.append("doi_invalid")
    elif doi.get("status") == MISSING_ORIGINAL and doi.get("suggested"):
        issues.append("doi_missing")
    elif doi.get("status") == MISMATCH:
        issues.append("doi_mismatch")
    if doi_target and doi_target["status"] == MISMATCH:
        issues.append("doi_points_to_different_work")

    for field in ("venue", "volume", "number", "pages"):
        if checks.get(field, {}).get("status") == MISMATCH:
            issues.append(f"{field}_mismatch")

    issues.extend(f"missing_required:{f}" for f in missing["required_missing"])
    if retraction.get("retracted"):
        issues.append("retracted")
    issues.extend(venue_quality.get("reasons", []))
    return issues


def verify_record(record, api_result, lists=None, ranking=None):
    key, entry_type, fields = as_plain_record(record)
    candidates = collect_candidates(api_result)
    missing = find_missing_fields(entry_type, fields)

    base = {
        "key": key,
        "entry_type": entry_type,
        "original_fields": fields,
        "missing_fields": missing,
        "candidates_found": len(candidates),
    }

    if not candidates:
        issues = ["no_candidates"] + [f"missing_required:{f}" for f in missing["required_missing"]]
        return dict(base, status=NOT_FOUND, confidence=0.0, source=None, best_candidate=None,
                    checks={}, doi_target=None, retraction={"retracted": None, "sources": []},
                    venue_quality={"status": "unknown", "reasons": []}, ranking=None, issues=issues)

    ranked = select_best_candidate(fields, candidates)
    confidence, best, checks = ranked[0]

    checks = dict(checks)
    checks["doi"] = check_doi(fields.get("doi"), best)
    checks["venue"] = check_venue(fields, best)
    for field in ("volume", "number", "pages"):
        checks[field] = check_simple_field(field, fields.get(field), best.get(field))

    doi_target = check_doi_target(fields, candidates)
    retraction = check_retraction(best, candidates)
    venue_quality = check_venue_lists(best.get("venue") or fields.get("journal") or fields.get("booktitle"),
                                      best.get("issn"), best.get("publisher"), lists)
    rank = check_ranking(best.get("issn"), ranking)

    issues = _issues_from(checks, doi_target, missing, retraction, venue_quality)

    blocking = {"title_mismatch", "author_mismatch", "doi_points_to_different_work", "doi_mismatch"}
    if confidence >= VERIFIED_MIN_CONFIDENCE and not (blocking & set(issues)):
        status = VERIFIED
    elif confidence >= REVIEW_MIN_CONFIDENCE:
        status = NEEDS_REVIEW
    else:
        status = NOT_FOUND
        issues.insert(0, "no_reliable_match")

    # retratação ou periódico predatório sempre pedem revisão humana
    if status == VERIFIED and (retraction.get("retracted") or venue_quality["status"] == "blacklisted"):
        status = NEEDS_REVIEW

    return dict(
        base,
        status=status,
        confidence=confidence,
        source=best.get("source"),
        best_candidate=best if status != NOT_FOUND else None,
        alternatives=[{"source": c.get("source"), "title": c.get("title"), "doi": c.get("doi"),
                       "confidence": conf} for conf, c, _ in ranked[1:4]],
        checks=checks if status != NOT_FOUND else {},
        doi_target=doi_target,
        retraction=retraction,
        venue_quality=venue_quality,
        ranking=rank,
        issues=issues,
    )


def verify_all(records, api_results, lists=None, ranking=None):
    """
    records: lista de referências do parser.
    api_results: dict {chave: resultado da API} ou lista na MESMA ordem de records.
    """
    results = {}
    for index, record in enumerate(records):
        key = as_plain_record(record)[0]
        if isinstance(api_results, dict):
            api_result = api_results.get(key)
        else:
            api_result = api_results[index] if index < len(api_results) else None
        results[key] = verify_record(record, api_result, lists=lists, ranking=ranking)
    return results


# ---------------------------------------------------------------------------
# Saídas para o relatório (Otávio)
# ---------------------------------------------------------------------------

def summarize(results):
    summary = {VERIFIED: 0, NEEDS_REVIEW: 0, NOT_FOUND: 0, "total": len(results), "issues": {}}
    for result in results.values():
        summary[result["status"]] = summary.get(result["status"], 0) + 1
        for issue in result["issues"]:
            name = issue.split(":")[0]
            summary["issues"][name] = summary["issues"].get(name, 0) + 1
    return summary


def save_results_json(results, path):
    with open(path, "w", encoding="utf-8") as handle:
        json.dump({"summary": summarize(results), "results": results},
                  handle, ensure_ascii=False, indent=2, default=str)
