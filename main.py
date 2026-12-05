import argparse
from pathlib import Path

from enrichment.bibtex_writer import write_enriched_bibtex
from enrichment.metadata_enricher import verify_and_enrich
from parser.bibtex_parser import load_bibtex_file
from services import crossref, openalex
from services.common import get_doi_from_fields
from verification.publication_checker import load_default_lists
from verification.utils import as_plain_record
from verification.verifier import save_results_json, summarize


def main(input_path: str | Path, output_path: str | Path | None = None) -> dict:
    """Process a .bib file and return output/report paths and a summary."""
    input_path = Path(input_path)
    output_path = (
        Path(output_path) if output_path is not None
        else Path("output") / f"{input_path.stem}-processed.bib"
    )
    
    report_path = output_path.with_suffix(".json")
    library, records = load_bibtex_file(input_path)

    api_results = {}
    for record in records:
        key, _, fields = as_plain_record(record)
        doi = get_doi_from_fields(fields)
        api_results[key] = {}

        for source, service in (("crossref", crossref), ("openalex", openalex)):
            candidates = []
            if doi:
                candidate = service.query_by_doi(doi)
                if candidate:
                    candidates.append(candidate["raw"])

            if fields.get("title"):
                candidates.extend(candidate["raw"] for candidate in service.query_by_title(
                    fields["title"], authors=fields.get("author"), year=fields.get("year")
                ))

            api_results[key][source] = candidates

    approved_updates, results = verify_and_enrich(
        records, api_results, lists=load_default_lists()
    )
    write_enriched_bibtex(library, approved_updates, output_path, input_path)
    save_results_json(results, report_path)

    return {
        "output_path": str(output_path),
        "report_path": str(report_path),
        "summary": summarize(results),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Verify and enrich a BibTeX file.")
    parser.add_argument("input_path", type=Path, help="Input .bib file")
    parser.add_argument(
        "-o", "--output", type=Path,
        help="Output .bib file (default: output/<input-stem>-processed.bib)",
    )
    args = parser.parse_args()
    result = main(args.input_path, args.output)
    print("BibTeX:", result["output_path"])
    print("Report:", result["report_path"])
    print("Summary:", result["summary"])
