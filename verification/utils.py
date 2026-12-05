"""
Helper functions used across all verifiers.

- Text normalization (removes LaTeX, accents, punctuation, case).
- Text similarity scoring.
- DOI normalization and validation.
- Parsing author names in BibTeX format.
- Uniform access to records from the parser (dict or bibtexparser v2 Entry).
"""

import re
import unicodedata
from difflib import SequenceMatcher

_LATEX_ACCENT = re.compile(r"\\[`'^\"~=.uvHcdbtk]\s*\{?\s*([A-Za-z])\s*\}?")
_LATEX_CMD = re.compile(r"\\[A-Za-z]+\s*")


def strip_latex(text):
    """Removes simple LaTeX commands, braces, and LaTeX-written accents."""
    if text is None:
        return ""
    text = str(text)
    text = _LATEX_ACCENT.sub(r"\1", text)
    text = text.replace("\\&", "&").replace("\\_", "_").replace("\\%", "%")
    text = _LATEX_CMD.sub(" ", text)
    text = text.replace("{", "").replace("}", "").replace("~", " ")
    return re.sub(r"\s+", " ", text).strip()


def remove_accents(text):
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def normalize_text(text):
    """Comparable text: no LaTeX, no accents, lowercase, no punctuation."""
    text = remove_accents(strip_latex(text)).lower()
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def text_similarity(a, b):
    """
    Calculates similarity between 0 and 1.
    Combines SequenceMatcher (character order) and Jaccard (words),
    handling subtitles (one title starting with another).
    """
    na, nb = normalize_text(a), normalize_text(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    seq = SequenceMatcher(None, na, nb).ratio()
    ta, tb = set(na.split()), set(nb.split())
    jaccard = len(ta & tb) / len(ta | tb)
    score = max(seq, jaccard)
    shorter, longer = (na, nb) if len(na) <= len(nb) else (nb, na)
    if len(shorter.split()) >= 4 and longer.startswith(shorter):
        score = max(score, 0.90)
    return round(score, 4)


DOI_REGEX = re.compile(r"^10\.\d{4,9}/\S+$")


def normalize_doi(doi):
    """Returns the DOI in '10.xxxx/yyyy' format (lowercase) or None."""
    if not doi:
        return None
    d = strip_latex(str(doi)).strip().lower()
    d = re.sub(r"^(https?://)?(dx\.)?doi\.org/", "", d)
    d = re.sub(r"^doi:\s*", "", d)
    d = d.strip().rstrip(".")
    return d or None


def is_valid_doi(doi):
    return bool(doi) and bool(DOI_REGEX.match(doi))


def parse_year(value):
    if value is None:
        return None
    if isinstance(value, int):
        return value
    match = re.search(r"(1[5-9]\d\d|20\d\d)", str(value))
    return int(match.group(1)) if match else None


def normalize_pages(value):
    """Converts '123-130', '123 -- 130', and '123–130' to '123--130'."""
    if not value:
        return None
    text = strip_latex(str(value))
    text = re.sub(r"\s*[-\u2013\u2014]+\s*", "--", text)
    return text.strip() or None


def _brace_depth_at(text, index):
    return text[:index].count("{") - text[:index].count("}")


def split_bibtex_authors(author_field):
    """Splits 'A and B and C' respecting braces ({Silva and Filhos})."""
    if not author_field:
        return []
    text = str(author_field).strip()
    parts, start = [], 0
    for m in re.finditer(r"\s+and\s+", text, flags=re.IGNORECASE):
        if _brace_depth_at(text, m.start()) == 0:
            parts.append(text[start:m.start()])
            start = m.end()
    parts.append(text[start:])
    return [parse_name(p) for p in parts if p.strip()]


def parse_name(name):
    """
    Converts a name into {'given': ..., 'family': ...}.
    """
    if isinstance(name, dict):
        return {"given": strip_latex(name.get("given", "")),
                "family": strip_latex(name.get("family") or name.get("name", ""))}

    raw = str(name).strip()
    if raw.startswith("{") and raw.endswith("}") and _brace_depth_at(raw, len(raw) - 1) == 1:
        return {"given": "", "family": strip_latex(raw)}

    top_commas = [i for i, c in enumerate(raw) if c == "," and _brace_depth_at(raw, i) == 0]
    if top_commas:
        pieces = [raw[:top_commas[0]]]
        for a, b in zip(top_commas, top_commas[1:] + [len(raw)]):
            pieces.append(raw[a + 1:b])
        family = pieces[0]
        given = pieces[-1] if len(pieces) >= 2 else ""
        return {"given": strip_latex(given), "family": strip_latex(family)}

    words = strip_latex(raw).split()
    if not words:
        return {"given": "", "family": ""}
    if len(words) == 1:
        return {"given": "", "family": words[0]}
    idx = len(words) - 1
    while idx - 1 > 0 and words[idx - 1][:1].islower():
        idx -= 1
    return {"given": " ".join(words[:idx]), "family": " ".join(words[idx:])}


def format_bibtex_authors(authors):
    """List of {'given','family'} -> 'Family, Given and Family, Given'."""
    out = []
    for a in authors or []:
        family = (a.get("family") or "").strip()
        given = (a.get("given") or "").strip()
        if not family and not given:
            continue
        if " " in family and not given:
            out.append("{" + family + "}")
        else:
            out.append(f"{family}, {given}" if given else family)
    return " and ".join(out)


_KEY_NAMES = ("key", "ID", "citation_key", "entry_key", "id")
_TYPE_NAMES = ("ENTRYTYPE", "entry_type", "entrytype", "type")
_META = set(_KEY_NAMES) | set(_TYPE_NAMES) | {"fields"}


def as_plain_record(record):
    """
    Returns (key, entry_type, fields) of a record regardless of its format.
    """
    if not isinstance(record, dict) and hasattr(record, "fields_dict"):
        fields = {k.lower(): f.value for k, f in record.fields_dict.items()}
        return str(record.key), str(record.entry_type).lower(), fields

    key = next((str(record[k]) for k in _KEY_NAMES if record.get(k)), None)
    entry_type = next((str(record[k]).lower() for k in _TYPE_NAMES if record.get(k)), "misc")
    source = record["fields"] if isinstance(record.get("fields"), dict) else record
    fields = {str(k).lower(): v for k, v in source.items()
              if source is not record or k not in _META}
    return key, entry_type, fields
