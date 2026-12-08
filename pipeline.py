"""Shared bibliography processing for the terminal and web interface."""

import hashlib
from pathlib import Path

from enrichment.bibtex_writer import BibtexWriteError, write_enriched_bibtex
from enrichment.metadata_enricher import verify_and_enrich
from parser.bibtex_parser import load_bibtex_file
from services import crossref, openalex
from services.common import ServiceError, get_doi_from_fields
from verification.publication_checker import load_default_lists
from verification.utils import as_plain_record
from verification.verifier import save_results_json, summarize

PROJECT_DIR = Path(__file__).resolve().parent


def compare_records(original_records, processed_records):
    """Compare parsed values, ignoring serialization and field ordering."""
    processed = {as_plain_record(record)[0]: as_plain_record(record)
                 for record in processed_records}
    original_keys = {as_plain_record(record)[0] for record in original_records}
    if len(original_records) != len(processed_records) or original_keys != set(processed):
        raise BibtexWriteError("The generated file did not preserve all citation keys.")

    changes = {}
    for record in original_records:
        key, entry_type, before = as_plain_record(record)
        _, output_type, after = processed[key]
        if entry_type != output_type:
            raise BibtexWriteError(f"The entry type changed for {key}.")
        fields, annotations = [], []
        for field in sorted(before.keys() | after.keys()):
            if before.get(field) == after.get(field):
                continue
            change = {"field": field, "before": before.get(field), "after": after.get(field)}
            (annotations if field.startswith("x-") else fields).append(change)
        changes[key] = {"fields": fields, "annotations": annotations}
    return changes


def process_bibtex(input_path: str | Path, output_path: str | Path | None = None) -> dict:
    """Check references, write a separate file, and report its actual changes."""
    input_path = Path(input_path)
    output_path = (Path(output_path) if output_path is not None
                   else Path("output") / f"{input_path.stem}-processed.bib")
    if input_path.resolve() == output_path.resolve():
        raise ValueError("The original file cannot be overwritten.")
    if output_path.suffix.lower() != ".bib":
        raise ValueError("The output file must have the .bib extension.")

    original_hash = hashlib.sha256(input_path.read_bytes()).hexdigest()
    library, records = load_bibtex_file(input_path)
    api_results, warnings = {}, []
    for record in records:
        key, _, fields = as_plain_record(record)
        doi = get_doi_from_fields(fields)
        api_results[key] = {}
        for source, service in (("crossref", crossref), ("openalex", openalex)):
            candidates = []
            if doi:
                try:
                    candidate = service.query_by_doi(doi)
                    if candidate:
                        candidates.append(candidate["raw"])
                except ServiceError as error:
                    warnings.append({"key": key, "source": source,
                                     "query_type": "doi", "message": str(error)})

            # Search independently because the supplied DOI may identify another work.
            if fields.get("title"):
                try:
                    candidates.extend(candidate["raw"] for candidate in service.query_by_title(
                        fields["title"], authors=fields.get("author"), year=fields.get("year")
                    ))
                except ServiceError as error:
                    warnings.append({"key": key, "source": source,
                                     "query_type": "title", "message": str(error)})
            api_results[key][source] = candidates

    approved_updates, results = verify_and_enrich(
        records, api_results, lists=load_default_lists(PROJECT_DIR / "data" / "lists")
    )
    for key, result in results.items():
        result["suggestions"] = [
            {"field": field.removeprefix("x-suggested-"), "value": value}
            for field, value in approved_updates.get(key, {}).items()
            if field.startswith("x-suggested-")
        ]
        result["retrieval_warnings"] = [warning for warning in warnings if warning["key"] == key]

    # Validate a staged output before publishing it as the downloadable file.
    staging_path = output_path.with_name(f".{output_path.stem}.processing.bib")
    try:
        write_enriched_bibtex(library, approved_updates, staging_path, input_path)
        _, processed_records = load_bibtex_file(staging_path)
        changes = compare_records(records, processed_records)
        if hashlib.sha256(input_path.read_bytes()).hexdigest() != original_hash:
            raise ValueError("The original file changed during processing. Please upload it again.")
        output_hash = hashlib.sha256(staging_path.read_bytes()).hexdigest()
        staging_path.replace(output_path)
    finally:
        staging_path.unlink(missing_ok=True)

    report_path = output_path.with_suffix(".json")
    integrity = {"input_sha256": original_hash, "output_sha256": output_hash}
    save_results_json(results, report_path, changes=changes, warnings=warnings, integrity=integrity)
    return {"output_path": str(output_path), "report_path": str(report_path),
            "summary": summarize(results), "results": results, "changes": changes,
            "warnings": warnings, "integrity": integrity}
