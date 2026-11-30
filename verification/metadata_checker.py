"""
Comparação de metadados entre a referência original e um candidato da API.

Todo verificador devolve um dicionário no mesmo formato ("resultado de checagem"):

    {
        "field":     "title",
        "status":    "match" | "minor_difference" | "mismatch"
                     | "missing_original" | "missing_candidate" | "invalid",
        "score":     0.0 a 1.0,
        "original":  valor da referência,
        "suggested": valor encontrado na API,
    }
"""

import re

from .utils import normalize_pages, normalize_text, parse_year, strip_latex, text_similarity

MATCH = "match"
MINOR = "minor_difference"
MISMATCH = "mismatch"
MISSING_ORIGINAL = "missing_original"
MISSING_CANDIDATE = "missing_candidate"
INVALID = "invalid"

TITLE_MATCH = 0.95
TITLE_MINOR = 0.85


def make_result(field, status, score=0.0, original=None, suggested=None, **extra):
    result = {"field": field, "status": status, "score": round(float(score), 4),
              "original": original, "suggested": suggested}
    result.update(extra)
    return result


# ---------------------------------------------------------------------------
# Título
# ---------------------------------------------------------------------------

def check_title(original, candidate):
    variants = [v for v in (candidate.get("title_variants") or [candidate.get("title")]) if v]
    if not original:
        return make_result("title", MISSING_ORIGINAL, 0.0, original, variants[0] if variants else None)
    if not variants:
        return make_result("title", MISSING_CANDIDATE, 0.0, original, None)

    scored = [(text_similarity(original, v), v) for v in variants]
    score, best = max(scored, key=lambda pair: pair[0])
    if score >= TITLE_MATCH:
        status = MATCH
    elif score >= TITLE_MINOR:
        status = MINOR
    else:
        status = MISMATCH
    return make_result("title", status, score, original, best)


# ---------------------------------------------------------------------------
# Ano
# ---------------------------------------------------------------------------

def check_year(original, candidate):
    orig, cand = parse_year(original), candidate.get("year")
    if orig is None:
        return make_result("year", MISSING_ORIGINAL, 0.0, original, cand)
    if cand is None:
        return make_result("year", MISSING_CANDIDATE, 0.0, original, None)
    diff = abs(orig - cand)
    if diff == 0:
        return make_result("year", MATCH, 1.0, original, cand)
    if diff == 1:
        # comum: versão online num ano, impressa no seguinte
        return make_result("year", MINOR, 0.7, original, cand)
    return make_result("year", MISMATCH, 0.0, original, cand)


# ---------------------------------------------------------------------------
# Periódico / evento
# ---------------------------------------------------------------------------

def _is_abbreviation(short, long):
    """'IEEE Trans. Pattern Anal.' é abreviação de 'IEEE Transactions on Pattern Analysis...'?"""
    s_tokens = normalize_text(short).split()
    l_tokens = [t for t in normalize_text(long).split() if t not in {"of", "on", "the", "and", "for", "in"}]
    if not s_tokens or len(s_tokens) > len(l_tokens):
        return False
    i, truncated = 0, False
    for token in s_tokens:
        while i < len(l_tokens) and not l_tokens[i].startswith(token):
            i += 1
        if i == len(l_tokens):
            return False
        truncated = truncated or l_tokens[i] != token
        i += 1
    # exige ao menos uma palavra realmente abreviada e que nenhuma palavra
    # importante do nome completo tenha ficado sobrando no final
    return truncated and i >= len(l_tokens) - 1


def check_venue(fields, candidate):
    original = fields.get("journal") or fields.get("booktitle")
    cand = candidate.get("venue")
    if not original:
        return make_result("venue", MISSING_ORIGINAL, 0.0, original, cand)
    if not cand:
        return make_result("venue", MISSING_CANDIDATE, 0.0, original, None)
    score = text_similarity(original, cand)
    if score >= 0.85:
        return make_result("venue", MATCH, score, original, cand)
    if _is_abbreviation(original, cand) or _is_abbreviation(cand, original):
        return make_result("venue", MATCH, 0.9, original, cand, note="abbreviation")
    if score >= 0.5:
        return make_result("venue", MINOR, score, original, cand)
    return make_result("venue", MISMATCH, score, original, cand)


# ---------------------------------------------------------------------------
# Volume, número, páginas
# ---------------------------------------------------------------------------

def _digits(value):
    return re.findall(r"\d+", str(value)) if value else []


def check_simple_field(field, original, suggested):
    if field == "pages":
        original_n, suggested = normalize_pages(original), normalize_pages(suggested)
    else:
        original_n = strip_latex(original) if original else None
    if not original_n:
        return make_result(field, MISSING_ORIGINAL, 0.0, original, suggested)
    if not suggested:
        return make_result(field, MISSING_CANDIDATE, 0.0, original, None)
    same = _digits(original_n) == _digits(suggested) if _digits(original_n) \
        else normalize_text(original_n) == normalize_text(suggested)
    return make_result(field, MATCH if same else MISMATCH, 1.0 if same else 0.0, original, suggested)


# ---------------------------------------------------------------------------
# Campos faltantes
# ---------------------------------------------------------------------------

REQUIRED_FIELDS = {
    "article": ["author", "title", "journal", "year"],
    "inproceedings": ["author", "title", "booktitle", "year"],
    "conference": ["author", "title", "booktitle", "year"],
    "book": ["author|editor", "title", "publisher", "year"],
    "incollection": ["author", "title", "booktitle", "publisher", "year"],
    "inbook": ["author|editor", "title", "publisher", "year"],
    "phdthesis": ["author", "title", "school", "year"],
    "mastersthesis": ["author", "title", "school", "year"],
    "techreport": ["author", "title", "institution", "year"],
    "misc": ["title", "year"],
}

RECOMMENDED_FIELDS = {
    "article": ["volume", "number", "pages", "doi"],
    "inproceedings": ["pages", "doi"],
    "conference": ["pages", "doi"],
    "book": ["doi"],
    "incollection": ["pages", "doi"],
}


def find_missing_fields(entry_type, fields):
    def has(spec):
        return any(str(fields.get(name) or "").strip() for name in spec.split("|"))

    required = [f for f in REQUIRED_FIELDS.get(entry_type, ["title", "year"]) if not has(f)]
    recommended = [f for f in RECOMMENDED_FIELDS.get(entry_type, []) if not has(f)]
    return {"required_missing": required, "recommended_missing": recommended}
