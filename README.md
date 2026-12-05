<!--
  BEFORE PUBLISHING, CONFIRM THESE 3 THINGS (search for "CONFIRM" in this file):
  1. The command used to run the project (section "Installation & Usage").
  2. The import paths and the name of the function that queries the APIs (section "Usage Example").
  3. The file names inside services/ (section "Important Files").
  You can delete all the "CONFIRM" comments after checking.
-->

<p align="center">
  <img src="assets/logo.png" alt="Bibliographic Reference Verifier logo: a .bib file with a magnifying glass" width="300">
</p>

<h1 align="center">Bibliographic Reference Verifier</h1>

<p align="center">
  <b>Check every reference in your <code>.bib</code> file against real academic databases,<br>and get back a corrected file, without losing a single original detail.</b>
</p>

<p align="center">
  <img alt="Python 3.10+" src="https://img.shields.io/badge/python-3.10%2B-4B1D6B?logo=python&logoColor=white">
  <img alt="Format BibTeX" src="https://img.shields.io/badge/format-BibTeX-4B1D6B">
  <img alt="Data from Crossref and OpenAlex" src="https://img.shields.io/badge/data-Crossref%20%7C%20OpenAlex-7A0C2E">
  <img alt="17 tests passing" src="https://img.shields.io/badge/tests-17%20passing-4B1D6B">
  <img alt="MIT license" src="https://img.shields.io/badge/license-MIT-7A0C2E">
  <img alt="Status: in development" src="https://img.shields.io/badge/status-in%20development-7A0C2E">
</p>

<p align="center">
  <a href="#-what-is-this">What is this</a> ·
  <a href="#-see-it-in-action">Example</a> ·
  <a href="#-features">Features</a> ·
  <a href="#-how-it-works">How it works</a> ·
  <a href="#-installation--usage">Install & Use</a> ·
  <a href="#-usage-example">Usage Example</a> ·
  <a href="#-important-files">Files</a> ·
  <a href="#-team">Team</a>
</p>

---

## 📚 What is this?

Reference lists are full of small mistakes that nobody notices: a wrong year, a missing DOI, authors in the wrong order, a journal name written three different ways. Sometimes the problem is bigger: the paper you cited was **retracted**, or it was published in a **predatory journal**. Checking this by hand, one reference at a time, takes hours.

**Bibliographic Reference Verifier** does this for you. It reads your `.bib` file, looks up each reference in **Crossref** and **OpenAlex**, compares the data, and writes a **new `.bib` file** with the fixes and with notes about everything it found. It only changes something when it has strong evidence, your original file is never touched, and every change is documented so you can review it in seconds.

## ✨ See it in action

**Before** (a reference with the wrong year and missing details):

```bibtex
@article{silva2020,
  author  = {Silva, João and Souza, Maria},
  title   = {Deep Learning for Bibliographic Verification},
  journal = {Journal of Information Science},
  year    = {2015},
  doi     = {10.1000/abc.123}
}
```

**After** (verified against Crossref):

```bibtex
@article{silva2020,
  author    = {Silva, João and Souza, Maria},
  title     = {Deep Learning for Bibliographic Verification},
  journal   = {Journal of Information Science},
  year      = {2020},
  doi       = {10.1000/abc.123},
  volume    = {12},
  number    = {3},
  pages     = {100--120},
  publisher = {Example Press},
  x-original-year           = {2015},
  x-verification-status     = {corrected},
  x-verification-confidence = {0.97},
  x-verification-source     = {crossref},
  x-verification-date       = {2026-12-05},
  x-verification-issues     = {year_mismatch}
}
```

**What happened?**

- The **year** was wrong, so it was corrected to `2020`. The old value is saved in `x-original-year`.
- The empty fields (**volume, number, pages, publisher**) were filled in.
- The **title and authors** were left exactly as you wrote them.
- The `x-verification-*` fields say what was checked, how sure we are (`0.97` = 97%), and where the data came from.

> The example is simplified, but the output format is real.

## 🧰 Features

- 📖 **Reads `.bib` files** and turns each entry into a Python dictionary.
- 🔎 **Searches Crossref and OpenAlex** for every reference.
- ✅ **Compares** title, authors (including their order), year, DOI, journal or conference, volume, number and pages.
- 🔗 **Detects a DOI that points to a different paper**, a common and hard-to-see error.
- 🧩 **Finds missing fields** for each entry type (for example, an `article` without a journal).
- 🚫 **Flags retracted papers** and journals or publishers found in blacklists.
- 🛡️ **Never overwrites without strong evidence.** Your original values are always kept.
- 🏷️ **Documents every decision** in custom `x-` fields inside the new `.bib`.
- 📊 **Generates a JSON report** with the details of each reference.

## 🧭 How it works

<p align="center">
  <img src="assets/how-it-works.svg" alt="Diagram: a .bib file goes through BibTeX Processing, Academic APIs, Verification and BibTeX Writer, and becomes a new enriched .bib file" width="100%">
</p>

The four modules pass information to each other in a fixed format, so each person on the team could work on one part without breaking the others:

1. `records`: the references, already read from the file.
2. `api_results`: what Crossref and OpenAlex found for each reference.
3. `approved_updates`: the changes that were checked and approved.

## 🚀 Installation & Usage

**You need:** Python 3.10 or newer and an internet connection (to query Crossref and OpenAlex).

**1. Download the project**

```bash
git clone https://github.com/aga-yoon111/bibliographic-reference-verifier.git
cd bibliographic-reference-verifier
```

**2. Install the dependencies**

```bash
pip install -r requirements.txt
```

**3. Run it**

```bash
python main.py
```

<!-- CONFIRM: if main.py receives the .bib path as an argument or has a fixed input path, describe it here. -->

Put your `.bib` file in the folder the program reads from, and the new file appears in `output/`.

**4. Check that everything works (optional)**

```bash
pip install pytest
pytest tests/
```

If you see `17 passed`, the verification module is working on your machine.

## 💡 Usage Example

This is the complete flow in code, from the original file to the enriched one:

```python
from parser.bibtex_parser import load_bibtex_file                  # 1
from enrichment.metadata_enricher import verify_and_enrich         # 3
from enrichment.bibtex_writer import write_enriched_bibtex         # 4
from verification.publication_checker import load_default_lists
from verification.verifier import save_results_json

# 1. Read the .bib file
library, records = load_bibtex_file("references.bib")

# 2. Ask Crossref and OpenAlex about each reference
api_results = search_references(records)

# 3. Verify everything and decide what can be changed
approved_updates, results = verify_and_enrich(
    records, api_results, lists=load_default_lists()
)

# 4. Save a report and write the new .bib file
save_results_json(results, "output/verification_report.json")
write_enriched_bibtex(library, approved_updates, "output/references_enriched.bib", "references.bib")
```

<!-- CONFIRM: the import paths above and the real name of the function that queries the APIs (replace search_references). -->

**What each step does**

| Step | Function | What it does | What you get |
| :-: | --- | --- | --- |
| 1 | `load_bibtex_file(path)` | Reads the `.bib` file and organizes the entries. | `library` (the parsed file) and `records` (a list of references). |
| 2 | *Academic APIs module* | Looks up each reference in Crossref and OpenAlex. | `api_results`, organized by reference key. |
| 3 | `verify_and_enrich(records, api_results)` | Compares your data with the databases and decides what is safe to change. | `approved_updates` and `results` (full details for each reference). |
| 4 | `write_enriched_bibtex(...)` | Applies the approved updates and writes the new file, keeping the original data. | A new enriched `.bib` file. |

`approved_updates` is organized by the key of each reference:

```python
approved_updates = {
    "silva2020": {
        "year": "2020",
        "volume": "12",
        "x-original-year": "2015",
        "x-verification-status": "corrected",
    }
}
```

### How the verification decides

The module is careful on purpose: a wrong "fix" is worse than a missing one.

| Situation | What happens |
| --- | --- |
| A field is empty and we are at least **90%** sure | The field is filled in. |
| A field has a different value and we are at least **95%** sure | It is corrected (year, volume, number, pages), and the old value is saved in `x-original-<field>`. |
| The DOI is invalid or points to another paper | The DOI is replaced and flagged for review. |
| The title or the authors look different | **Nothing is changed.** The suggestion goes into `x-suggested-<field>`. |
| No reliable match was found | Only the status fields are added. |

<details>
<summary><b>See all the custom <code>x-</code> fields</b></summary>

<br>

| Field | Meaning |
| --- | --- |
| `x-verification-status` | `verified`, `corrected`, `needs_review`, `corrected_needs_review` or `not_found` |
| `x-verification-confidence` | How sure we are, from 0 to 1 |
| `x-verification-source` | Where the data came from (`crossref` or `openalex`) |
| `x-verification-date` | Date of the verification |
| `x-verification-issues` | Problems found, such as `year_mismatch` or `doi_missing` |
| `x-original-<field>` | The original value of a field that was corrected |
| `x-suggested-<field>` | A value that needs a human to decide |
| `x-retracted` | `true` if the paper was retracted |
| `x-venue-status` | `blacklisted` or `whitelisted` |

</details>

## 📂 Important Files

### BibTeX Processing (reads and writes `.bib` files)

| File | What it does |
| --- | --- |
| `parser/bibtex_parser.py` | Contains `load_bibtex_file(file_path)`. Reads a `.bib` file, extracts the entries and converts them into Python dictionaries, keeping the original information. |
| `enrichment/bibtex_writer.py` | Contains `write_enriched_bibtex(library, approved_updates, output_path, input_path)`. Applies the approved updates and generates the new `.bib` file. |

### Academic APIs (finds the real data)

<!-- CONFIRM: file names inside services/ -->

| File | What it does |
| --- | --- |
| `services/crossref.py` | Queries Crossref by DOI, or by title, author and year. |
| `services/openalex.py` | Queries OpenAlex and returns the results in the same standard format. |

### Verification and Enrichment (decides what is right)

| File | What it does |
| --- | --- |
| `verification/verifier.py` | The main file. Picks the best match for each reference, calculates the confidence and classifies it as verified, needs review or not found. |
| `verification/candidate_adapter.py` | Translates the Crossref and OpenAlex answers into one standard format. |
| `verification/metadata_checker.py` | Compares title, year, journal, volume, number and pages, and finds missing fields. |
| `verification/author_checker.py` | Checks if the authors match, how many there are and if they are in the right order. |
| `verification/doi_checker.py` | Checks the DOI format and if it points to the right paper. |
| `verification/publication_checker.py` | Detects retractions and checks blacklists, whitelists and rankings. |
| `verification/utils.py` | Helper functions: text cleaning, similarity, DOI and author name parsing. |
| `enrichment/metadata_enricher.py` | Turns the verification results into `approved_updates`, following the safety rules above. |
| `data/lists/` | Text files with predatory journals, predatory publishers and trusted journals. The team can edit them without touching the code. |

### Everything else

| File | What it does |
| --- | --- |
| `main.py` | Runs the whole flow. |
| `tests/` | Automatic tests. They protect the rules from being broken by future changes. |
| `output/` | Where the new `.bib` file and the reports are saved. |
| `teste_de_leitura.py` | Quick manual test of the `.bib` reader. |

## 🔭 Roadmap

- [x] Read and write BibTeX files
- [x] Verification and enrichment with safety rules
- [x] Crossref and OpenAlex integration
- [ ] Verification report for the user
- [ ] More databases: Semantic Scholar, DBLP and arXiv
- [ ] Web interface with Flask

## 👥 Team

Project by **Sebastian Lovers** 💜

| Person | Role | Module |
| --- | --- | --- |
| **Ágata** | Backend and BibTeX | Reading, parsing and writing `.bib` files |
| **Aryane** | APIs and academic databases | Queries to Crossref and OpenAlex |
| **Isa Pietra** | Verification algorithms | Comparison, checks and enrichment |
| **Otávio** | Tests, reports and interface | Validation, reports and documentation |

Everyone took part in the architecture decisions, code review and integration.

## 📄 License

Distributed under the MIT License. See the `LICENSE` file for details.
