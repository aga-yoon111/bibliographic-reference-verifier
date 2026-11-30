# Verification and Enrichment Module

Responsible for comparing each BibTeX reference with the records returned by the academic APIs, deciding what is correct, what can be fixed and what needs human review.

### Features

- Normalizes API results (Crossref, OpenAlex or a standard dict) into one candidate format.
- Picks the best candidate for each reference (title 60%, authors 25%, year 15%; identical DOI boosts confidence).
- Checks title, authors (presence, count and order), year, DOI, venue, volume, number and pages.
- Detects DOIs that point to a different publication.
- Lists missing required/recommended fields by entry type.
- Flags retractions and venues found in blacklists/whitelists (`data/lists/`).
- Builds `approved_updates` for the BibTeX writer, only changing fields when the evidence is strong enough.

### Main Functions

#### verify_and_enrich(records, api_results, lists=None, ranking=None, policy=None)

Input:

- `records`: references from the parser.
- `api_results`: API results organized by reference key, e.g. `{"silva2020": {"crossref": [...], "openalex": [...]}}` or `{"silva2020": [...]}`.

Output:

- `approved_updates`: `{key: {field: new_value, "x-...": ...}}`, ready for `write_enriched_bibtex()`.
- `verification_results`: full details for each reference (used by the report).

#### Update policy

| Situation | Action |
| --- | --- |
| Empty field, confidence ≥ 0.90 | Filled |
| Existing field differs, confidence ≥ 0.95 (year, volume, number, pages; DOI only if invalid or pointing to another work) | Corrected; old value kept in `x-original-<field>` |
| Title, authors or uncertain values differ | Not changed; suggestion in `x-suggested-<field>` |
| No reliable match | Only `x-verification-*` status fields |

#### Custom `x-` fields

`x-verification-status` (verified, corrected, needs_review, corrected_needs_review, not_found), `x-verification-confidence`, `x-verification-source`, `x-verification-date`, `x-verification-issues`, `x-original-*`, `x-suggested-*`, `x-retracted`, `x-retraction-source`, `x-venue-status`, `x-venue-rank`.

### Usage in main.py

```python
from enrichment.metadata_enricher import verify_and_enrich
from verification.publication_checker import load_default_lists
from verification.verifier import save_results_json

approved_updates, verification_results = verify_and_enrich(
    records, api_results, lists=load_default_lists()
)
save_results_json(verification_results, "output/verification_report.json")
write_enriched_bibtex(library, approved_updates, output_path, input_path)
```

### Tests

```bash
python -m pytest tests/test_verification.py
```
