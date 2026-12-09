"""Entry ranges must preserve neighboring entries and Unicode on export."""

import unittest

from web_document import default_download, matched_publication, reference_details


class TestReviewDocument(unittest.TestCase):
    def test_matched_publication_contains_citation_and_safe_link(self):
        result = {"status": "verified", "best_candidate": {"title": "Example paper", "doi": "10.1000/example",
                  "authors": [{"given": "Jane", "family": "Smith"}], "year": 2020, "venue": "Example Journal"}}
        matched = matched_publication(result)
        self.assertEqual(matched["authors"], "Jane Smith")
        self.assertEqual(matched["url"], "https://doi.org/10.1000/example")
        result["status"] = "not_found"
        self.assertIsNone(matched_publication(result))

    def test_unsafe_publication_url_is_not_linked(self):
        matched = matched_publication({"status": "needs_review", "best_candidate": {"title": "Unconfirmed", "url": "javascript:alert(1)"}})
        self.assertIsNone(matched["url"])

    def test_inline_entries_and_unicode_have_exact_editor_ranges(self):
        first = '@misc{keep, title={José 🐈}}'
        second = '@misc{remove, title={Missing}}'
        text = first + second + '\r\n'
        results = {"keep": {"status": "verified"}, "remove": {"status": "not_found"}}
        references = reference_details(text, text, results)
        self.assertEqual(references[1]["from"], len(first.encode("utf-16-le")) // 2)
        self.assertEqual(references[1]["to"] - references[1]["from"], len(second))
        self.assertEqual(default_download({"processed": text, "references": references}), (first + '\n').encode())
