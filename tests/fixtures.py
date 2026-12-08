"""Small catalog responses shared by the pipeline and web tests."""

from contextlib import contextmanager
from unittest.mock import patch

SINGLE_BIB = b"""@article{example,
  title = {Learning from bibliographic records},
  author = {Smith, Jane and Jones, Alex},
  journal = {Example Journal},
  year = {2015},
  doi = {10.1000/example},
  note = {Keep this original note}
}
"""

SECOND_BIB = b"""@article{unconfirmed,
  title = {A completely unrelated paper about ancient pottery},
  author = {Unknown, Author},
  journal = {Another Journal},
  year = {1990}
}
"""

CROSSREF_ITEM = {
    "DOI": "10.1000/example",
    "title": ["Learning from bibliographic records"],
    "author": [{"given": "Jane", "family": "Smith"}, {"given": "Alex", "family": "Jones"}],
    "issued": {"date-parts": [[2020]]},
    "container-title": ["Example Journal"],
    "volume": "12", "issue": "3", "page": "100-120", "publisher": "Example Press",
}

OPENALEX_ITEM = {
    "id": "https://openalex.org/W123",
    "title": "Learning from bibliographic records",
    "doi": "https://doi.org/10.1000/example",
    "publication_year": 2020,
    "authorships": [{"author": {"display_name": "Jane Smith"}},
                    {"author": {"display_name": "Alex Jones"}}],
    "primary_location": {"source": {"display_name": "Example Journal"}},
    "biblio": {"volume": "12", "issue": "3", "first_page": "100", "last_page": "120"},
}


@contextmanager
def mock_catalogues():
    def crossref_response(url, *args):
        if url.endswith("/works"):
            return {"message": {"items": [CROSSREF_ITEM]}}
        return {"message": CROSSREF_ITEM}

    def openalex_response(url, *args):
        return {"results": [OPENALEX_ITEM]} if url.endswith("/works") else OPENALEX_ITEM

    with patch("services.crossref.http_get_json", side_effect=crossref_response) as crossref, \
         patch("services.openalex.http_get_json", side_effect=openalex_response) as openalex, \
         patch("services.openalex._headers", return_value={}):
        yield crossref, openalex
