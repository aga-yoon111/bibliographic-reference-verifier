# Bibliographic Reference Verifier

Tool that reads a BibTeX file, checks each reference against academic databases (Crossref and OpenAlex), and generates a new, enriched .bib file while preserving the original.

## Modules

| Module | Responsible | Status |
| --- | --- | --- |
| BibTeX Processing | Ágata | ✅ Done |
| Academic APIs | Aryane | ✅ Done |
| Verification and Enrichment | Isa Pietra | ✅ Done |
| Tests, Reports and Interface | Otávio | 🚧 In progress |

## How It Works


.bib file
   │
   ▼
BibTeX Processing ──► records
   │
   ▼
Academic APIs ──► api_results
   │
   ▼
Verification and Enrichment ──► approved_updates
   │
   ▼
BibTeX Processing ──► new enriched .bib file


## Project Structure


bibliographic-reference-verifier/
├── main.py
├── requirements.txt
├── README.md
├── data/
│   └── lists/          # blacklists and whitelists
├── parser/             # BibTeX reading
├── services/           # Crossref and OpenAlex queries
├── verification/       # metadata verification
├── enrichment/         # BibTeX writing and enrichment
├── tests/
└── output/


## Installation

bash
git clone https://github.com/aga-yoon111/bibliographic-reference-verifier.git
cd bibliographic-reference-verifier
pip install -r requirements.txt


## Usage

bash
python main.py


---

# BibTeX Processing Module

Responsible for reading, processing and writing BibTeX bibliographic references.

### Features

- Reads .bib files.
- Extracts bibliographic entries.
- Converts entries into Python dictionaries.
- Preserves original bibliographic information.
- Applies approved metadata updates.
- Generates a new enriched BibTeX file.

### Main Functions

#### load_bibtex_file(file_path)

*Input:*
- Path to a .bib file.

*Output:*
- Parsed BibTeX library.
- List of organized bibliographic records.

#### write_enriched_bibtex(library, approved_updates, output_path, input_path)

*Input:*
- library: original parsed library.
- approved_updates: approved metadata updates.
- output_path: output file path.
- input_path: original input file path.

*Output:*
- A new enriched BibTeX file.

---

# Academic APIs Module

Responsible for connecting the system to academic databases, retrieving bibliographic metadata and providing possible publication matches for the verification module.

### Features

- Connects to the Crossref API.
- Searches publications by DOI.
- Searches publications by title, author and year.
- Retrieves bibliographic metadata from academic records.
- Connects to the OpenAlex API.
- Searches for publications using complementary academic data.
- Organizes API results into a standardized format.
- Provides possible publication matches for the verification module.

### Main Functions

#### query_by_doi(doi)

*Input:*
- DOI of the publication.

*Output:*
- Bibliographic metadata retrieved from Crossref.
- A dictionary containing the publication information, or None if no record is found.

#### query_by_title(title, authors=None, year=None, rows=5)

*Input:*
- title: publication title.
- authors: optional list of author names.
- year: optional publication year.
- rows: maximum number of results to retrieve.

*Output:*
- A list of possible publication matches retrieved from Crossref.

#### OpenAlex Queries

The OpenAlex module provides complementary searches for academic publications and retrieves metadata from matching records.

*Input:*
- DOI or available publication information, such as title, authors and year.

*Output:*
- A list of possible publication records containing available bibliographic metadata.

### Standardized API Results

The results from Crossref and OpenAlex are organized by reference key, allowing the verification module to process the information from both databases.

Example:

```python
api_results = {
    "silva2020": {
        "crossref": [...],
        "openalex": [...]
    }
}
```

### Output

The module returns possible publication records containing available information such as:

- Title
- Authors
- Publication year
- DOI
- Journal or publication venue
- Volume
- Issue
- Pages

The retrieved records are passed to the Verification and Enrichment Module, which compares them with the original references and determines whether corrections or further review are necessary.

### Important Considerations

- Crossref and OpenAlex are the initial academic data sources.
- API results are candidates for verification and are not automatically considered correct.
- Metadata availability depends on the records provided by each database.
- Additional academic databases may be integrated in future versions.


# Verification and Enrichment Module

Responsible for comparing each reference with the records returned by the academic APIs, deciding what is correct, what can be fixed and what needs human review.

### Features

- Normalizes API results (Crossref, OpenAlex or a standard dictionary) into one format.
- Selects the best match for each reference (title 60%, authors 25%, year 15%).
- Checks title, authors (presence, count and order), year, DOI, venue, volume, number and pages.
- Detects DOIs that point to a different publication.
- Lists missing required and recommended fields by entry type.
- Flags retracted papers and venues found in blacklists or whitelists.
- Builds approved_updates, changing fields only when the evidence is strong enough.

### Main Functions

#### verify_and_enrich(records, api_results, lists=None, ranking=None, policy=None)

*Input:*
- records: references from the BibTeX Processing Module.
- api_results: API results organized by reference key.

python
api_results = {
    "silva2020": {
        "crossref": [...],
        "openalex": [...]
    }
}


*Output:*
- approved_updates: changes ready for write_enriched_bibtex().
- verification_results: full details of each reference, used in the report.

python
approved_updates = {
    "silva2020": {
        "doi": "10.1000/xyz123",
        "x-verification-status": "corrected",
        "x-verification-confidence": "0.97"
    }
}


### Update Policy

| Situation | Action |
| --- | --- |
| Empty field, confidence ≥ 0.90 | Filled in |
| Existing field differs, confidence ≥ 0.95 | Corrected; old value kept in x-original-<field> |
| Title or authors differ | Not changed; suggestion saved in x-suggested-<field> |
| No reliable match | Only x-verification-* fields are added |

Fields that can be corrected automatically: year, volume, number, pages. The doi is only replaced when the original is invalid or points to another publication.

### Custom x- Fields

| Field | Meaning |
| --- | --- |
| x-verification-status | verified, corrected, needs_review, corrected_needs_review or not_found |
| x-verification-confidence | Match confidence, from 0 to 1 |
| x-verification-source | Database used (crossref, openalex) |
| x-verification-date | Verification date |
| x-verification-issues | Problems found |
| x-original-<field> | Original value of a corrected field |
| x-suggested-<field> | Suggested value that needs human review |
| x-retracted | true if the paper was retracted |
| x-venue-status | blacklisted or whitelisted |

### Example in main.py

python
from enrichment.metadata_enricher import verify_and_enrich
from verification.publication_checker import load_default_lists
from verification.verifier import save_results_json

approved_updates, verification_results = verify_and_enrich(
    records, api_results, lists=load_default_lists()
)

save_results_json(verification_results, "output/verification_report.json")
write_enriched_bibtex(library, approved_updates, output_path, input_path)


### Tests

bash
python -m pytest tests/test_verification.py
