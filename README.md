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
  <img alt="Offline tests" src="https://img.shields.io/badge/tests-offline-4B1D6B">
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
- The `x-verification-*` fields record the checks, matching score, and evidence source. The score is a heuristic, not a measured probability of correctness.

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

**You need:** Git, Python 3.10 or newer, a web browser, and an internet connection (to query Crossref and OpenAlex). Node.js is only needed if you change the frontend source.

Run the commands below in a terminal. Use `python3` instead of `python` if that is how Python 3 is installed on your machine; on Windows, you can use `py` to create the environment.

### 1. Download the project

```bash
git clone https://github.com/aga-yoon111/bibliographic-reference-verifier.git
cd bibliographic-reference-verifier
```

### 2. Create an environment and install the dependencies

On Linux/macOS or inside WSL:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

On Windows PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

If PowerShell blocks activation, use `.\.venv\Scripts\python.exe` instead of `python` in subsequent commands. Activation is a convenience; it is not required when using that executable directly.

### 3. Configure the academic sources

Copy `.env.example` to `.env` in the repository root (`cp .env.example .env` on Linux/macOS/WSL, or `Copy-Item .env.example .env` in PowerShell). If `.env` already exists, edit it rather than replacing it. Open it in a text editor and fill in `BIB_MAILTO` and, if available, `OPENALEX_API_KEY`. Both the CLI and web app load this file. Credentials stay on the server and are never sent to the browser. Keep `BIB_COOKIE_SECURE=false` for local HTTP.

### 4. Run the web interface

With the environment active, run from the repository root on Linux/macOS/WSL:

```bash
python -m gunicorn 'app:create_app()'
```

The same server runs the backend and serves the frontend; no separate frontend process or Node.js setup is needed. Stop it with **Ctrl+C**.

Open **http://localhost:8000** and leave the terminal running while you use the app. Gunicorn reads `gunicorn.conf.py` automatically when started from the repository root. On native Windows, or for local development on any platform, use Flask's development server instead:

```bash
python -m flask --app 'app:create_app()' run --no-reload --port 8000
```

This uses the same **http://localhost:8000** address. Run one server at a time. Automatic reload is disabled because a process owns the background queue. After code or `.env` changes, stop the server with **Ctrl+C** and run the command again. An interrupted analysis must be uploaded again. In a new terminal, return to the repository root and activate the environment again before starting.

### Review and save a file

1. Choose your `.bib` file and click **Check file**.
2. Wait on the analysis page; it updates automatically when the checks finish. Larger files and provider retries take longer.
3. Review the green changes, edit or accept yellow proposals, and decide whether to keep red not found references using **Maintain not found reference**.
4. Click **Download .bib** to save the current result to your computer. Download before closing the tab: manual edits are kept only in that tab.

The web app accepts files up to 5 MB and 500 references by default. One bibliography is analyzed at a time, with room for two waiting uploads. A full queue returns a clear busy message.

The editor shows one processed file. Changed lines are green, with their original text always visible directly below in a non-editable red row labeled **(original)**. Changes only to indentation, trailing whitespace, or field separator commas are ignored. Entirely new lines are green without an original row. Deleted lines appear before the next remaining line, without adding a revert control to that line. Hover over a green line for a small **−** on its left: it restores that field's original value, or removes a newly added field, without reverting other edits. Long values scroll horizontally so code rows keep a consistent height.

Each entry has a small **Reference 1**, **Reference 2**, etc. label above it, using the original upload order and citation key. These labels are display-only and are not downloaded. **Ctrl+F** (Cmd+F on macOS) opens search across the complete current file, including entries outside the visible editor area. Red entries awaiting a keep decision are skipped; maintaining them makes them searchable. Use **Enter** / **Shift+Enter** or **Next** / **Previous** to navigate, and **Esc** to close. Original comparison rows and verification details are display-only and are not searched.

`x-suggested-*` fields are yellow editable proposal lines placed directly below their respective fields. Edit their values directly, then click the compact **Accept** button on the same row. Acceptance updates the real field and removes that suggestion in one undoable action. Until accepted, a proposal stays an annotation in the download and does not change the actual citation field. The editor arranges field order when opening the file; values are preserved. The global **Undo** button reverses actions in order, including edits, accepted proposals, keep decisions, and per-line **−** reverts. Normal undo/redo shortcuts also work.

Clicking **−** on an accepted proposal restores the field's value from before acceptance and brings back the yellow proposal with the exact value you accepted, including your edits to it. Other fields are preserved. Global Undo can reverse that cancellation and restore the accepted state.

Not found references are entirely red and locked, have no original comparison rows, and are excluded from download. Click **Maintain not found reference** below an entry to include it and unlock editing. Keeping an entry does not mark it as verified. Failed online requests are shown as incomplete lookups and do not cause automatic exclusion. Every entry has a non-editable section showing its original citation key, verification status, source, confidence, and issues. The matched publication appears beside these details with its title, authors, year, venue, and DOI/source link. These details describe the automatic check; manual edits and accepted proposals do not rerun verification.

Edit the current text directly, use normal undo/redo shortcuts, and click **Download .bib** (or Ctrl/Cmd+S) to download the latest editor contents, including maintained references. Review controls and details are excluded. Manual edits and keep decisions stay in the current tab, are not saved on the server, and are downloaded without another validation or online check. Reloading or leaving the page warns about changes that have not been downloaded. The server's original and automatically processed files remain unchanged. Without JavaScript, the download excludes all not found entries that had successful lookups.

A missing match is not proof that a publication does not exist. If provider requests fail, the page shows a small incomplete-results notice; full lookup details remain in the JSON report.

### 5. Or run from the terminal

After completing steps 1–3, you can process a file without starting the web server. Replace `references.bib` with the path to your own file; quote paths that contain spaces:

```bash
python main.py references.bib
python main.py references.bib -o output/references-processed.bib
```

Without `-o`, output goes to `output/<input-stem>-processed.bib` relative to the current directory. The JSON report is written alongside it. The input is never overwritten.

### Editing the frontend

Gunicorn serves a prebuilt local JavaScript bundle, so **Node.js is not required to run or deploy the app**. Only when changing the editor or browser script, use Node.js 20+:

```bash
npm ci
npm run build
npm test
```

`static/app.js` handles upload state, polling, and downloading. `static/editor.js` configures CodeMirror. `static/review.js` tracks reference ranges through edits, compares complete lines independently of temporary BibTeX syntax errors, displays review controls, locks pending removals, and filters downloads. `static/proposals.js` reads field boundaries, places proposals below their fields, and copies accepted values without reformatting other fields. `web_document.py` supplies entry ranges, verification details, and the matched publication from the existing parser and report. Rebuild `static/app.bundle.js` after source changes and include the bundle with the Python app. It makes no CDN requests. Third-party license notices are in `static/editor-licenses.txt`.

`static/search.js` configures CodeMirror's search with a compact find panel and filters out references awaiting removal. Search reads the complete document rather than only the rendered lines.

To check actual mouse clicks, typing, and downloads in a headless browser:

```bash
npx playwright install chromium
npm run test:browser
```

On Linux, if Playwright reports missing system libraries, install them with `npx playwright install-deps chromium` (this may require administrator access).

Alternatively, set `BIB_TEST_BROWSER` to an installed Chrome/Chromium executable. The browser tests run locally using the bundled editor, without Flask or online catalogue requests. They check field editing, preserved line breaks, yellow proposal editing and acceptance, undo, matched-publication links, and exported text.

### Local troubleshooting

| What you see | What to do |
| --- | --- |
| `No module named flask` or `No module named gunicorn` | Activate `.venv` and rerun `python -m pip install -r requirements.txt` using that environment. |
| Port 8000 is already in use | Stop the previous server. For Flask, you can also choose `--port 8001` and open `http://localhost:8001`. |
| `Another server owns this analysis directory` | Stop the other server using this project before starting a new one. |
| Online lookups are incomplete | Check the connection and provider credentials in `.env`, then restart and upload again. A failed lookup does not prove a reference is missing. |
| You need the web analysis report | Find `processed.json` beside `original.bib` and `processed.bib` in `output/analyses/<analysis-id>/`. The ID is in the analysis page URL. These files describe the automatic check; download the editor contents to save manual edits. |

### Deployment

Deploy this repository as **one Python web service** on Railway or another Linux host:

1. Install `requirements.txt` and use `gunicorn 'app:create_app()'` as the start command.
2. Set `SECRET_KEY` to a stable random value, configure the academic sources, and set `BIB_COOKIE_SECURE=true` for HTTPS. Generate a secret locally with `python -c 'import secrets; print(secrets.token_hex(32))'`.
3. Set the health-check path to `/health` and expose the service's `PORT`. The Gunicorn configuration binds to that port, defaulting to 8000 locally.
4. Exercise upload, waiting status, editing, added/deleted lines, and download through the hosted URL.

Keep **one Gunicorn process**: the application owns one in-process analysis queue. Request threads serve the pages and status checks while a separate analysis thread performs the online lookups. Do not increase `workers` or run multiple instances against the same analysis directory. To scale across processes, move job coordination to an external queue first.

Uploads, results, and job status are stored under `output/analyses/<random-id>/`, outside the public static directory. Files expire 24 hours after completion or failure and are removed during later requests or startup. Only the submitting browser session can access an analysis. The original upload and generated download are fingerprinted; the output is parsed again before publishing. Uploaded text is escaped when displayed.

Unfinished jobs become failed after a restart and require resubmission. Completed analyses remain accessible after a restart only while their storage and session signing key remain available. Hosted storage may be temporary; attach a persistent volume and configure `BIB_ANALYSIS_DIR` if completed files must survive deployments. API cache storage is configured separately through `BIB_CACHE_DIR`.

Configuration:

| Variable | Default / purpose |
| --- | --- |
| `SECRET_KEY` | Stable session key for hosting; generated and stored locally if omitted |
| `OPENALEX_API_KEY` | OpenAlex credential, if required by the provider |
| `BIB_MAILTO` | Contact email for Crossref |
| `PORT` | Web port, default `8000` |
| `BIB_COOKIE_SECURE` | `false` locally; set `true` for HTTPS |
| `BIB_ANALYSIS_DIR` | Repository's `output/analyses` directory |
| `BIB_MAX_REFERENCES` | `500` references per upload |
| `BIB_MAX_PENDING` | `2` waiting analyses, plus the active analysis |
| `BIB_RETENTION_HOURS` | `24` hours after completion/failure |
| `BIB_CACHE_DIR` | Repository's `data/cache` directory |
| `BIB_NO_CACHE` | Any nonempty value disables response caching |

### Tests

```bash
python -m unittest discover -s tests -v
```

Python tests use small saved responses and temporary folders. They cover verification, the shared pipeline, actual field changes, provider failures, queueing, input/output integrity, session ownership, upload validation, and web downloads. `npm test` additionally checks changed-line previews, line insertion/deletion, undo, reference alignment, locking, maintaining entries, and filtered downloads. Passing these tests does not replace comparison against the professor's manual benchmark.

## 💡 Usage Example

This is the complete flow in code, from the original file to the enriched one:

```python
from pipeline import process_bibtex

result = process_bibtex("references.bib", "output/references-processed.bib")
print(result["summary"])
print(result["output_path"])
print(result["report_path"])
# result also contains results, changes, warnings, and integrity fingerprints.
```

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
| A field is empty and the matching score is at least **0.90** | Eligible fields are filled in. |
| A field has a different value and the matching score is at least **0.95** | Eligible fields are corrected (year, volume, number, pages), and the old value is saved in `x-original-<field>`. |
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
| `main.py` | Terminal entry point for the shared pipeline. |
| `pipeline.py` | Runs retrieval, verification, writing, integrity checks, and field comparison. |
| `app.py` | Flask upload, result, status, and download routes. |
| `jobs.py` | One background analysis worker, bounded queue, isolated files, and expiry. |
| `templates/`, `static/` | Minimal dark pages, CSS, and a locally bundled BibTeX review editor. |
| `gunicorn.conf.py` | One web process with four request threads; reads `PORT`. |
| `tests/` | Automatic tests. They protect the rules from being broken by future changes. |
| `output/` | Where the new `.bib` file and the reports are saved. |
| `read_bibtex_example.py` | Quick manual test of the `.bib` reader. |

## 👥 Team

Project by **Behring Academy**

| Person | Role | Module |
| --- | --- | --- |
| **Ágata** | Backend and BibTeX | Reading, parsing and writing `.bib` files |
| **Aryane** | APIs and academic databases | Queries to Crossref and OpenAlex |
| **Isa Pietra** | Verification algorithms | Comparison, checks and enrichment |
| **Otávio** | Tests, reports and interface | Validation, reports and documentation |

Everyone took part in the architecture decisions, code review and integration.

## 📄 License

Distributed under the MIT License. See the `LICENSE` file for details.
