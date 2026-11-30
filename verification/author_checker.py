"""
Verifica se os autores da referência batem com os do candidato e se estão na ordem certa.

Compara principalmente o sobrenome (o prenome costuma vir abreviado no BibTeX).
Trata sobrenomes compostos brasileiros/portugueses, partículas (da, van, von)
e o 'and others' do BibTeX.
"""

from .metadata_checker import MATCH, MINOR, MISMATCH, MISSING_CANDIDATE, MISSING_ORIGINAL, make_result
from .utils import format_bibtex_authors, normalize_text, split_bibtex_authors, text_similarity

_PARTICLES = {"da", "de", "do", "das", "dos", "e", "van", "von", "der", "den", "del", "la", "le", "di"}


def _tokens(text):
    return [t for t in normalize_text(text).split() if t not in _PARTICLES and len(t) > 1]


def same_person(original, candidate):
    """Heurística: os dois nomes representam a mesma pessoa?"""
    of, cf = normalize_text(original.get("family")), normalize_text(candidate.get("family"))
    if not of or not cf:
        return False
    if of == cf or text_similarity(of, cf) >= 0.88:
        return True
    # 'Silva, João Pedro' x family='Pedro da Silva' / family='Silva Santos'
    o_family = set(_tokens(of))
    c_full = set(_tokens(f"{candidate.get('given', '')} {candidate.get('family', '')}"))
    c_family = set(_tokens(cf))
    o_full = set(_tokens(f"{original.get('given', '')} {original.get('family', '')}"))
    return bool(o_family & c_family) or (bool(o_family & c_full) and bool(c_family & o_full))


def check_authors(original_field, candidate_authors):
    original = split_bibtex_authors(original_field)
    candidate = [a for a in (candidate_authors or []) if a.get("family") or a.get("given")]
    suggested = format_bibtex_authors(candidate) or None

    if not original:
        return make_result("author", MISSING_ORIGINAL, 0.0, original_field, suggested)
    if not candidate:
        return make_result("author", MISSING_CANDIDATE, 0.0, original_field, None)

    truncated = normalize_text(original[-1]["family"]) in {"others", "et al"}
    if truncated:
        original = original[:-1]

    # quantos autores originais existem no candidato (em qualquer posição)
    used, matched = set(), 0
    for person in original:
        for j, cand in enumerate(candidate):
            if j not in used and same_person(person, cand):
                used.add(j)
                matched += 1
                break

    order_ok = all(same_person(o, c) for o, c in zip(original, candidate))
    count_ok = len(original) == len(candidate) or (truncated and len(original) <= len(candidate))
    denominator = len(original) if truncated else max(len(original), len(candidate))
    score = matched / denominator if denominator else 0.0

    issues = []
    if matched == len(original) and not order_ok:
        issues.append("author_order")
    if not count_ok:
        issues.append("author_count")

    if score == 1.0 and order_ok and count_ok:
        status = MATCH
    elif score >= 0.6:
        status = MINOR
    else:
        status = MISMATCH
        issues.append("author_mismatch")

    return make_result(
        "author", status, score, original_field, suggested,
        issues=issues,
        original_count=len(original),
        candidate_count=len(candidate),
        matched=matched,
        order_ok=order_ok,
        truncated_with_others=truncated,
    )
