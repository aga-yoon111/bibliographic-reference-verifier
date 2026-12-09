from copy import deepcopy
from contextlib import redirect_stdout
import hashlib
from io import StringIO
import json
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from enrichment.bibtex_writer import BibtexWriteError
from parser.bibtex_parser import load_bibtex_file
from pipeline import compare_records, process_bibtex
from services.common import ServiceError
from tests.fixtures import SECOND_BIB, SINGLE_BIB, mock_catalogues


class TestPipeline(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.source = self.root / "input.bib"
        self.source.write_bytes(SINGLE_BIB + SECOND_BIB)
        self.output = self.root / "nested" / "processed.bib"

    def test_full_processing_preserves_input_and_reports_actual_changes(self):
        with mock_catalogues() as (crossref, openalex):
            result = process_bibtex(self.source, self.output)
        _, records = load_bibtex_file(self.output)
        fields = records[0]["fields"]
        self.assertEqual(self.source.read_bytes(), SINGLE_BIB + SECOND_BIB)
        self.assertEqual([record["key"] for record in records], ["example", "unconfirmed"])
        self.assertEqual(fields["year"], "2020")
        self.assertEqual(fields["x-original-year"], "2015")
        self.assertEqual(fields["note"], "Keep this original note")
        self.assertIn({"field": "year", "before": "2015", "after": "2020"},
                      result["changes"]["example"]["fields"])
        self.assertEqual(result["changes"]["unconfirmed"]["fields"], [])
        best = result["results"]["example"]["best_candidate"]
        self.assertEqual(best["year"], 2020)
        self.assertEqual(best["authors"][0]["family"], "Smith")
        self.assertEqual(best["doi"], "10.1000/example")
        self.assertEqual(best["pages"], "100--120")
        report = json.loads(Path(result["report_path"]).read_text())
        self.assertEqual(report["changes"], result["changes"])
        self.assertEqual(report["summary"]["total"], 2)
        self.assertEqual(report["warnings"], [])
        self.assertEqual(report["integrity"]["output_sha256"], hashlib.sha256(self.output.read_bytes()).hexdigest())
        self.assertEqual(crossref.call_count, 3)
        self.assertEqual(openalex.call_count, 3)

    def test_openalex_only_retains_its_metadata(self):
        with mock_catalogues() as (crossref, _):
            crossref.return_value = None
            crossref.side_effect = None
            result = process_bibtex(self.source, self.output)
        best = result["results"]["example"]["best_candidate"]
        self.assertEqual(best["source"], "openalex")
        self.assertEqual(best["year"], 2020)
        self.assertEqual(len(best["authors"]), 2)
        self.assertEqual(best["pages"], "100--120")

    def test_lookup_failures_are_reported_without_discarding_other_provider(self):
        with mock_catalogues() as (crossref, _):
            crossref.side_effect = ServiceError("HTTP 503 after retries")
            result = process_bibtex(self.source, self.output)
        self.assertEqual(result["results"]["example"]["source"], "openalex")
        self.assertEqual(len(result["warnings"]), 3)
        self.assertEqual(len(result["results"]["example"]["retrieval_warnings"]), 2)

    def test_all_provider_failures_are_distinct_from_empty_searches(self):
        with mock_catalogues() as (crossref, openalex):
            crossref.side_effect = ServiceError("HTTP 401")
            openalex.side_effect = ServiceError("Connection failed")
            result = process_bibtex(self.source, self.output)
        self.assertEqual(result["summary"]["not_found"], 2)
        self.assertEqual(len(result["warnings"]), 6)
        self.assertEqual(result["changes"]["example"]["fields"], [])

    def test_original_cannot_be_output_and_no_requests_are_made(self):
        with mock_catalogues() as (crossref, openalex):
            with self.assertRaises(ValueError):
                process_bibtex(self.source, self.source)
            crossref.assert_not_called()
            openalex.assert_not_called()

    def test_changed_input_is_detected_before_publishing_output(self):
        with mock_catalogues() as (crossref, _):
            def change_source(*args):
                self.source.write_bytes(SINGLE_BIB)
                return None
            crossref.side_effect = change_source
            with self.assertRaisesRegex(ValueError, "original file changed"):
                process_bibtex(self.source, self.output)
        self.assertFalse(self.output.exists())
        self.assertFalse(list(self.output.parent.glob("*.processing.bib")))

    def test_comparison_ignores_order_and_separates_annotations(self):
        before = [{"key": "a", "entry_type": "article", "fields": {"title": "Same", "year": "2020"}}]
        after = deepcopy(before)
        after[0]["fields"] = {"year": "2020", "title": "Same", "x-verification-status": "verified"}
        changes = compare_records(before, after)
        self.assertEqual(changes["a"]["fields"], [])
        self.assertEqual(changes["a"]["annotations"][0]["field"], "x-verification-status")
        with self.assertRaises(BibtexWriteError):
            compare_records(before, [])

    def test_terminal_entry_point_still_processes_a_supplied_file(self):
        script = Path(__file__).resolve().parent.parent / "main.py"
        with mock_catalogues(), \
             patch("sys.argv", [str(script), str(self.source), "-o", str(self.output)]), \
             redirect_stdout(StringIO()) as printed:
            runpy.run_path(str(script), run_name="__main__")
        self.assertTrue(self.output.is_file())
        self.assertTrue(self.output.with_suffix(".json").is_file())
        self.assertIn("BibTeX:", printed.getvalue())
        self.assertIn("Summary:", printed.getvalue())

    def test_existing_uppercase_fields_are_updated_without_duplicates(self):
        self.source.write_bytes(SINGLE_BIB.replace(b"year =", b"YEAR ="))
        with mock_catalogues():
            result = process_bibtex(self.source, self.output)
        _, records = load_bibtex_file(self.output)
        year_fields = {key: value for key, value in records[0]["fields"].items() if key.lower() == "year"}
        self.assertEqual(year_fields, {"YEAR": "2020"})
        self.assertIn({"field": "year", "before": "2015", "after": "2020"},
                      result["changes"]["example"]["fields"])


if __name__ == "__main__":
    unittest.main()
