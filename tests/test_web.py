from io import BytesIO
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import Mock

from app import create_app
from parser.bibtex_parser import load_bibtex_file
from pipeline import process_bibtex
from tests.fixtures import SINGLE_BIB, SECOND_BIB, mock_catalogues


class TestWebInterface(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.catalogues = mock_catalogues()
        self.crossref, self.openalex = self.catalogues.__enter__()
        self.addCleanup(self.catalogues.__exit__, None, None, None)
        self.app = create_app({"TESTING": True, "SECRET_KEY": "test-secret",
                               "ANALYSIS_DIR": directory.name})
        self.jobs = self.app.extensions["analysis_jobs"]
        self.addCleanup(self.jobs.shutdown)
        self.client = self.app.test_client()
        self.client.get("/")
        with self.client.session_transaction() as session:
            self.token = session["csrf_token"]

    def submit(self, content=SINGLE_BIB, filename="references.bib"):
        return self.client.post("/analyses", data={"csrf_token": self.token,
                                "file": (BytesIO(content), filename)})

    def editor_document(self, page):
        data = re.search(r'<script id="document-data" type="application/json">(.*?)</script>',
                         page.get_data(as_text=True), re.DOTALL)
        self.assertIsNotNone(data)
        return json.loads(data.group(1))

    def test_upload_to_download_matches_the_displayed_changes(self):
        response = self.submit()
        self.assertEqual(response.status_code, 303)
        location = response.headers["Location"]
        self.jobs.shutdown()
        status = self.client.get(location + "/status")
        self.assertEqual(status.json["status"], "completed")
        page = self.client.get(location)
        self.assertEqual(page.status_code, 200)
        self.assertIn(b'id="bibtex-editor"', page.data)
        document = self.editor_document(page)
        self.assertEqual(document["original"], SINGLE_BIB.decode())
        self.assertIn("year = {2020}", document["processed"])
        reference = document["references"][0]
        self.assertEqual(reference["key"], "example")
        self.assertEqual(reference["status"], "verified")
        self.assertEqual(reference["source"], "crossref")
        self.assertEqual(reference["matched"]["title"], "Learning from bibliographic records")
        self.assertEqual(reference["matched"]["url"], "https://doi.org/10.1000/example")
        self.assertIsInstance(reference["confidence"], float)
        self.assertEqual(reference["original"], SINGLE_BIB.decode().strip())
        self.assertEqual(reference["from"], 0)
        self.assertTrue(document["processed"][:reference["to"]].endswith("}"))
        download = self.client.get(location + "/download")
        self.addCleanup(download.close)
        self.assertEqual(download.status_code, 200)
        self.assertIn("attachment", download.headers["Content-Disposition"])
        self.assertIn("references-processed.bib", download.headers["Content-Disposition"])
        saved = Path(self.app.config["ANALYSIS_DIR"]) / "download.bib"
        saved.write_bytes(download.data)
        self.assertEqual(download.data, document["processed"].encode())
        _, records = load_bibtex_file(saved)
        self.assertEqual(records[0]["fields"]["year"], "2020")
        self.assertEqual(records[0]["fields"]["x-original-year"], "2015")
        self.assertEqual(self.client.get("/health").json, {"status": "ok"})

    def test_other_browsers_cannot_read_or_download_an_analysis(self):
        response = self.submit()
        self.jobs.shutdown()
        other = self.app.test_client()
        for suffix in ["", "/status", "/download"]:
            self.assertEqual(other.get(response.headers["Location"] + suffix).status_code, 404)

    def test_invalid_uploads_return_a_useful_error_without_queueing(self):
        for content, filename in [(b"", "empty.bib"), (b"not a bibliography", "invalid.bib"),
                                  (b"\xff\xfe", "binary.bib"), (SINGLE_BIB, "wrong.txt"),
                                  (b"@article{broken, title={unclosed", "broken.bib"),
                                  (SINGLE_BIB + SINGLE_BIB, "duplicate.bib"),
                                  (SINGLE_BIB.replace(b"year = {2015},", b"year = {2015}, YEAR = {2020},"), "duplicate-field.bib")]:
            with self.subTest(filename=filename):
                self.assertEqual(self.submit(content, filename).status_code, 400)
        self.assertEqual(list(Path(self.app.config["ANALYSIS_DIR"]).glob("*/job.json")), [])

    def test_missing_or_invalid_csrf_token_is_rejected(self):
        for token in ["", "wrong", "á"]:
            response = self.client.post("/analyses", data={"csrf_token": token,
                                        "file": (BytesIO(SINGLE_BIB), "file.bib")})
            self.assertEqual(response.status_code, 400)

    def test_oversized_request_returns_413(self):
        self.app.config["MAX_CONTENT_LENGTH"] = 256
        self.assertEqual(self.submit().status_code, 413)

    def test_uploaded_text_is_escaped_in_results(self):
        content = SINGLE_BIB.replace(b"Learning from bibliographic records", b"<script>alert(1)</script>")
        response = self.submit(content, "<img src=x onerror=alert(1)>.bib")
        self.jobs.shutdown()
        page = self.client.get(response.headers["Location"])
        self.assertNotIn(b"<script>alert(1)</script>", page.data)
        self.assertNotIn(b"<img src=x", page.data)
        self.assertIn(b"\\u003cscript\\u003e", page.data)
        self.assertIn(b"&lt;img", page.data)
        self.assertIn("<script>alert(1)</script>", self.editor_document(page)["processed"])

    def test_modified_output_is_not_downloadable(self):
        response = self.submit()
        self.jobs.shutdown()
        folder = next(Path(self.app.config["ANALYSIS_DIR"]).glob("*/processed.bib"))
        folder.write_text("modified")
        self.assertEqual(self.client.get(response.headers["Location"] + "/download").status_code, 409)

    def test_waiting_page_and_download_before_completion(self):
        started, release = Event(), Event()
        def delayed_processor(source, output):
            started.set()
            if not release.wait(timeout=5):
                raise RuntimeError("Test did not release the processor")
            return process_bibtex(source, output)
        self.jobs.processor = delayed_processor
        self.addCleanup(release.set)
        response = self.submit()
        self.assertTrue(started.wait(timeout=2))
        location = response.headers["Location"]
        self.assertIn(b"Checking your references", self.client.get(location).data)
        self.assertEqual(self.client.get(location + "/status").json["status"], "running")
        self.assertEqual(self.client.get(location + "/download").status_code, 409)
        release.set()
        self.jobs.shutdown()

    def test_background_failure_is_shown_without_internal_details(self):
        self.jobs.processor = Mock(side_effect=RuntimeError("private implementation detail"))
        with self.assertLogs("jobs", level="ERROR"):
            response = self.submit()
            self.jobs.shutdown()
        page = self.client.get(response.headers["Location"])
        self.assertIn(b"The analysis could not be completed", page.data)
        self.assertNotIn(b"private implementation detail", page.data)
        self.assertEqual(self.client.get(response.headers["Location"] + "/download").status_code, 409)

    def test_suggestions_remain_annotations_in_the_editable_file(self):
        response = self.submit(SINGLE_BIB.replace(b"2015", b"2019"))
        self.jobs.shutdown()
        page = self.client.get(response.headers["Location"])
        self.assertIn("x-suggested-year", self.editor_document(page)["processed"])
        output = next(Path(self.app.config["ANALYSIS_DIR"]).glob("*/processed.bib"))
        _, records = load_bibtex_file(output)
        self.assertEqual(records[0]["fields"]["year"], "2019")
        self.assertEqual(records[0]["fields"]["x-suggested-year"], "2020")

    def test_provider_failures_are_visible_with_partial_results(self):
        from services.common import ServiceError
        self.crossref.side_effect = ServiceError("HTTP 401")
        response = self.submit()
        self.jobs.shutdown()
        page = self.client.get(response.headers["Location"])
        self.assertIn(b"Some online lookups failed", page.data)
        self.assertIn("openalex", self.editor_document(page)["processed"])

    def test_modified_original_is_not_loaded_into_the_editor(self):
        response = self.submit()
        self.jobs.shutdown()
        original = next(Path(self.app.config["ANALYSIS_DIR"]).glob("*/original.bib"))
        original.write_text("changed")
        self.assertEqual(self.client.get(response.headers["Location"]).status_code, 409)

    def test_not_found_reference_is_visible_for_review_but_excluded_from_download(self):
        response = self.submit(SINGLE_BIB + b"\n" + SECOND_BIB)
        self.jobs.shutdown()
        location = response.headers["Location"]
        document = self.editor_document(self.client.get(location))
        self.assertIn("@article{unconfirmed", document["processed"])
        self.assertEqual(document["references"][1]["status"], "not_found")
        self.assertEqual(document["references"][1]["warnings"], [])
        download = self.client.get(location + "/download")
        self.addCleanup(download.close)
        self.assertIn(b"@article{example", download.data)
        self.assertNotIn(b"@article{unconfirmed", download.data)
        output = next(Path(self.app.config["ANALYSIS_DIR"]).glob("*/processed.bib"))
        self.assertIn("@article{unconfirmed", output.read_text())

    def test_total_provider_failure_does_not_remove_a_reference(self):
        from services.common import ServiceError
        self.crossref.side_effect = ServiceError("Offline")
        self.openalex.side_effect = ServiceError("Offline")
        response = self.submit()
        self.jobs.shutdown()
        location = response.headers["Location"]
        document = self.editor_document(self.client.get(location))
        self.assertEqual(document["references"][0]["status"], "not_found")
        self.assertTrue(document["references"][0]["warnings"])
        download = self.client.get(location + "/download")
        self.addCleanup(download.close)
        self.assertEqual(download.data, document["processed"].encode())


if __name__ == "__main__":
    unittest.main()
