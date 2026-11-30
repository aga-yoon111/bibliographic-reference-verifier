"""
Testes do Módulo 3 (verificação e enriquecimento).
Rodar a partir da raiz do projeto:
    python -m pytest tests/test_verification.py
ou  python -m unittest tests.test_verification
"""

import unittest
from datetime import date

from enrichment.metadata_enricher import build_approved_updates, verify_and_enrich
from verification.author_checker import check_authors
from verification.candidate_adapter import collect_candidates
from verification.metadata_checker import check_venue, find_missing_fields
from verification.publication_checker import check_venue_lists
from verification.utils import normalize_doi, normalize_text, split_bibtex_authors
from verification.verifier import NEEDS_REVIEW, NOT_FOUND, VERIFIED, verify_all, verify_record

CROSSREF_ITEM = {
    "DOI": "10.1000/ABC.123",
    "title": ["Deep Learning for Bibliographic Verification"],
    "author": [{"given": "João", "family": "Silva"}, {"given": "Maria", "family": "Souza"}],
    "issued": {"date-parts": [[2020, 5, 1]]},
    "container-title": ["Journal of Information Science"],
    "volume": "12", "issue": "3", "page": "100-120",
    "publisher": "Example Press", "ISSN": ["1234-5678"], "type": "journal-article",
}

OPENALEX_ITEM = {
    "id": "https://openalex.org/W1",
    "title": "Deep Learning for Bibliographic Verification",
    "doi": "https://doi.org/10.1000/abc.123",
    "publication_year": 2020,
    "authorships": [{"author": {"display_name": "João Silva"}}, {"author": {"display_name": "Maria Souza"}}],
    "primary_location": {"source": {"display_name": "Journal of Information Science", "issn": ["1234-5678"]}},
    "biblio": {"volume": "12", "issue": "3", "first_page": "100", "last_page": "120"},
    "is_retracted": False,
}


def record(key="silva2020", **fields):
    base = {"ID": key, "ENTRYTYPE": "article",
            "title": "{Deep Learning} for Bibliographic Verification",
            "author": "Silva, Jo{\\~a}o and Souza, Maria",
            "journal": "Journal of Information Science", "year": "2020"}
    base.update(fields)
    return {k: v for k, v in base.items() if v is not None}


class TestUtils(unittest.TestCase):
    def test_normalize_text_removes_latex_and_accents(self):
        self.assertEqual(normalize_text("{\\'E}tude des {R}\\'eseaux"), "etude des reseaux")

    def test_normalize_doi(self):
        self.assertEqual(normalize_doi("https://doi.org/10.1000/ABC"), "10.1000/abc")
        self.assertEqual(normalize_doi("doi: 10.1000/x."), "10.1000/x")

    def test_split_authors_formats(self):
        authors = split_bibtex_authors("Silva, João and Maria da Costa and {World Health Organization}")
        self.assertEqual([a["family"] for a in authors], ["Silva", "da Costa", "World Health Organization"])


class TestAdapter(unittest.TestCase):
    def test_crossref_and_openalex_by_source(self):
        cands = collect_candidates({"crossref": [CROSSREF_ITEM], "openalex": [OPENALEX_ITEM]})
        self.assertEqual(len(cands), 2)
        self.assertEqual(cands[0]["doi"], "10.1000/abc.123")
        self.assertEqual(cands[0]["pages"], "100--120")
        self.assertEqual(cands[1]["authors"][0]["family"], "Silva")

    def test_raw_crossref_response(self):
        cands = collect_candidates({"message": {"items": [CROSSREF_ITEM]}})
        self.assertEqual(cands[0]["source"], "crossref")


class TestCheckers(unittest.TestCase):
    def test_author_order(self):
        cand = [{"given": "Maria", "family": "Souza"}, {"given": "João", "family": "Silva"}]
        result = check_authors("Silva, João and Souza, Maria", cand)
        self.assertIn("author_order", result["issues"])
        self.assertFalse(result["order_ok"])

    def test_author_and_others(self):
        cand = [{"given": "João", "family": "Silva"}, {"given": "A", "family": "B"}, {"given": "C", "family": "D"}]
        result = check_authors("Silva, João and others", cand)
        self.assertEqual(result["status"], "match")

    def test_venue_abbreviation(self):
        result = check_venue({"journal": "IEEE Trans. Pattern Anal. Mach. Intell."},
                             {"venue": "IEEE Transactions on Pattern Analysis and Machine Intelligence"})
        self.assertEqual(result["status"], "match")
        self.assertEqual(check_venue({"journal": "Nature"}, {"venue": "Nature Communications"})["status"] != "match", True)

    def test_missing_fields(self):
        missing = find_missing_fields("article", {"title": "x", "year": "2020"})
        self.assertIn("author", missing["required_missing"])
        self.assertIn("doi", missing["recommended_missing"])

    def test_blacklist(self):
        lists = {"predatory_journals": {"issn:12345678"}}
        self.assertEqual(check_venue_lists("Qualquer", ["1234-5678"], None, lists)["status"], "blacklisted")


class TestVerification(unittest.TestCase):
    def test_verified_and_fills_missing_fields(self):
        updates, results = verify_and_enrich([record()], {"silva2020": [CROSSREF_ITEM]})
        self.assertEqual(results["silva2020"]["status"], VERIFIED)
        upd = updates["silva2020"]
        self.assertEqual(upd["doi"], "10.1000/abc.123")
        self.assertEqual(upd["pages"], "100--120")
        self.assertEqual(upd["x-verification-status"], "corrected")
        self.assertNotIn("title", upd)  # título original preservado

    def test_year_corrected_and_original_kept(self):
        rec = record(year="2015", doi="10.1000/abc.123")
        updates, results = verify_and_enrich([rec], {"silva2020": [CROSSREF_ITEM]})
        upd = updates["silva2020"]
        self.assertEqual(upd["year"], "2020")
        self.assertEqual(upd["x-original-year"], "2015")

    def test_doi_points_to_other_work(self):
        other = dict(CROSSREF_ITEM, DOI="10.9999/errado", title=["A Completely Different Paper on Fish"],
                     author=[{"given": "X", "family": "Peixe"}])
        rec = record(doi="10.9999/errado")
        results = verify_all([rec], {"silva2020": [CROSSREF_ITEM, other]})
        self.assertIn("doi_points_to_different_work", results["silva2020"]["issues"])

    def test_not_found_keeps_original(self):
        unrelated = dict(CROSSREF_ITEM, title=["Something Else Entirely About Cooking"],
                         author=[{"given": "Z", "family": "Chef"}], issued={"date-parts": [[1999]]})
        updates, results = verify_and_enrich([record()], {"silva2020": [unrelated]})
        self.assertEqual(results["silva2020"]["status"], NOT_FOUND)
        self.assertEqual(set(k for k in updates["silva2020"] if not k.startswith("x-")), set())

    def test_no_candidates(self):
        result = verify_record(record(), None)
        self.assertEqual(result["status"], NOT_FOUND)
        self.assertIn("no_candidates", result["issues"])

    def test_retraction_requires_review(self):
        retracted = dict(OPENALEX_ITEM, is_retracted=True)
        updates, results = verify_and_enrich([record()], {"silva2020": {"openalex": [retracted]}})
        self.assertEqual(results["silva2020"]["status"], NEEDS_REVIEW)
        self.assertEqual(updates["silva2020"]["x-retracted"], "true")

    def test_fixed_date(self):
        _, results = verify_and_enrich([record()], {"silva2020": [CROSSREF_ITEM]})
        upd = build_approved_updates(results, today=date(2026, 1, 1))
        self.assertEqual(upd["silva2020"]["x-verification-date"], "2026-01-01")


if __name__ == "__main__":
    unittest.main()
