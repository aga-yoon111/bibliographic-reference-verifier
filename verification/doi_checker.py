"""
DOI Verification.

1. check_doi(): compares the reference DOI with the candidate's DOI.
2. check_doi_target(): verifies whether the original DOI points to the correct article.
"""

from .author_checker import check_authors
from .metadata_checker import (INVALID, MATCH, MISMATCH, MISSING_CANDIDATE, MISSING_ORIGINAL,
                               check_title, make_result)
from .utils import is_valid_doi, normalize_doi

DOI_TARGET_MIN_TITLE = 0.70


def check_doi(original, candidate):
    """Compares the reference DOI with the candidate's DOI."""
    orig = normalize_doi(original)
    cand = normalize_doi(candidate.get("doi"))
    if orig and not is_valid_doi(orig):
        return make_result("doi", INVALID, 0.0, original, cand)
    if not orig:
        return make_result("doi", MISSING_ORIGINAL, 0.0, original, cand)
    if not cand:
        return make_result("doi", MISSING_CANDIDATE, 0.0, original, None)
    if orig == cand:
        return make_result("doi", MATCH, 1.0, original, cand)
    return make_result("doi", MISMATCH, 0.0, original, cand)


def find_candidate_by_doi(doi, candidates):
    target = normalize_doi(doi)
    if not target:
        return None
    return next((c for c in candidates if normalize_doi(c.get("doi")) == target), None)


def check_doi_target(fields, candidates):
    """
    Returns:
      - status 'match' -> the DOI leads to a record with the same title/authors
      - status 'mismatch' -> the DOI exists, but leads to ANOTHER publication
      - status 'missing_candidate' -> no API returned the record for this DOI
      - None -> the reference has no DOI
    """
    doi = fields.get("doi")
    if not normalize_doi(doi):
        return None
    record = find_candidate_by_doi(doi, candidates)
    if record is None:
        return make_result("doi_target", MISSING_CANDIDATE, 0.0, doi, None,
                           note="DOI not found in the queried databases.")
    title = check_title(fields.get("title"), record)
    authors = check_authors(fields.get("author"), record.get("authors"))
    score = title["score"] if authors["status"] == MISSING_ORIGINAL else 0.75 * title["score"] + 0.25 * authors["score"]
    status = MATCH if title["score"] >= DOI_TARGET_MIN_TITLE else MISMATCH
    return make_result("doi_target", status, score, doi, record.get("title"),
                       target_source=record.get("source"))
