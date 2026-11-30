"""
Transforma os resultados da verificação em `approved_updates`,
a estrutura que o writer da Ágata (write_enriched_bibtex) recebe:

    approved_updates = {
        "silva2020": {
            "doi": "10.1000/xyz123",              # campo preenchido
            "year": "2020",                       # campo corrigido
            "x-original-year": "2019",            # valor antigo preservado
            "x-verification-status": "corrected",
            "x-verification-confidence": "0.97",
            "x-verification-source": "crossref",
            "x-verification-date": "2026-11-30",
            "x-verification-issues": "year_mismatch; doi_missing",
        },
        ...
    }

Regra principal: SÓ ALTERA QUANDO HÁ EVIDÊNCIA SUFICIENTE.
- Preencher campo vazio: confiança >= 0.90.
- Corrigir campo existente: confiança >= 0.95 e só para campos "seguros".
- Título e autores nunca são sobrescritos automaticamente (formatação/LaTeX
  importam); quando divergem, vira sugestão em x-suggested-*.
- Referência sem correspondência confiável: só recebe campos x- de status.
"""

from datetime import date

from verification.metadata_checker import MATCH, MISMATCH, MISSING_ORIGINAL
from verification.utils import format_bibtex_authors
from verification.verifier import NEEDS_REVIEW, NOT_FOUND, VERIFIED, verify_all

DEFAULT_POLICY = {
    "fill_min_confidence": 0.90,
    "correct_min_confidence": 0.95,
    # campos que podem ser PREENCHIDOS quando estão vazios
    "fillable_fields": ["doi", "journal", "booktitle", "volume", "number", "pages", "publisher", "author", "year"],
    # campos que podem ser CORRIGIDOS quando já existem e divergem
    "correctable_fields": ["year", "volume", "number", "pages", "doi"],
    "add_x_fields": True,
    "keep_original_values": True,
    "suggest_on_review": True,
}

VENUE_FIELD = {
    "article": "journal",
    "inproceedings": "booktitle",
    "conference": "booktitle",
    "incollection": "booktitle",
}


def _value_for(field, result):
    best = result.get("best_candidate") or {}
    if field in ("journal", "booktitle"):
        return best.get("venue")
    if field == "author":
        return format_bibtex_authors(best.get("authors")) or None
    if field == "year":
        return str(best["year"]) if best.get("year") else None
    return best.get(field)


def _can_correct(field, result):
    """Regras extras para corrigir um valor que já existe."""
    check = result["checks"].get(field, {})
    issues = set(result["issues"])
    if field == "doi":
        # só troca o DOI se o original for inválido ou levar a outro artigo
        return bool({"doi_invalid", "doi_points_to_different_work"} & issues) and \
            "title_mismatch" not in issues
    if field == "year":
        return check.get("status") == MISMATCH  # diferença de 1 ano vira só sugestão
    return check.get("status") == MISMATCH


def build_updates_for_record(result, policy=None, today=None):
    policy = dict(DEFAULT_POLICY, **(policy or {}))
    fields = result.get("original_fields", {})
    confidence = result.get("confidence", 0.0)
    status = result["status"]
    updates, x_fields = {}, {}

    def is_empty(field):
        return not str(fields.get(field) or "").strip()

    if status in (VERIFIED, NEEDS_REVIEW) and result.get("best_candidate"):
        venue_field = VENUE_FIELD.get(result.get("entry_type"))

        # 1) Preencher campos vazios
        if confidence >= policy["fill_min_confidence"]:
            for field in policy["fillable_fields"]:
                if field in ("journal", "booktitle") and field != venue_field:
                    continue
                if field == "doi" and "doi_mismatch" in result["issues"]:
                    continue
                value = _value_for(field, result)
                if value and is_empty(field):
                    updates[field] = value

        # 2) Corrigir campos existentes
        if confidence >= policy["correct_min_confidence"]:
            for field in policy["correctable_fields"]:
                value = _value_for(field, result)
                if not value or is_empty(field) or field in updates:
                    continue
                if _can_correct(field, result):
                    updates[field] = value
                    if policy["keep_original_values"]:
                        x_fields[f"x-original-{field}"] = str(fields.get(field))

        # 3) Sugestões para revisão humana (não altera o campo)
        if policy["suggest_on_review"]:
            for field in ("title", "author", "year", "doi", "journal", "booktitle"):
                check_name = "venue" if field in ("journal", "booktitle") else field
                check = result["checks"].get(check_name, {})
                if field in updates or check.get("status") in (MATCH, MISSING_ORIGINAL, None):
                    continue
                if field in ("journal", "booktitle") and (field != venue_field or check.get("status") != MISMATCH):
                    continue
                value = _value_for(field, result) if field != "title" else check.get("suggested")
                if value and str(value) != str(fields.get(field)):
                    x_fields[f"x-suggested-{field}"] = str(value)

    if policy["add_x_fields"]:
        changed = any(not k.startswith("x-") for k in updates)
        final_status = "corrected" if changed and status == VERIFIED else status
        if changed and status == NEEDS_REVIEW:
            final_status = "corrected_needs_review"
        x_fields["x-verification-status"] = final_status
        x_fields["x-verification-confidence"] = f"{confidence:.2f}"
        if result.get("source"):
            x_fields["x-verification-source"] = result["source"]
        x_fields["x-verification-date"] = (today or date.today()).isoformat()
        if result.get("issues"):
            x_fields["x-verification-issues"] = "; ".join(result["issues"])
        if result.get("retraction", {}).get("retracted"):
            x_fields["x-retracted"] = "true"
            x_fields["x-retraction-source"] = ", ".join(result["retraction"].get("sources", []))
        venue_status = result.get("venue_quality", {}).get("status")
        if venue_status in ("blacklisted", "whitelisted"):
            x_fields["x-venue-status"] = venue_status
        if result.get("ranking"):
            x_fields["x-venue-rank"] = str(result["ranking"])

    updates.update(x_fields)
    return updates


def build_approved_updates(verification_results, policy=None, today=None):
    """
    verification_results: saída de verification.verifier.verify_all().
    Retorna approved_updates = {chave: {campo: novo_valor}}.
    """
    approved = {}
    for key, result in verification_results.items():
        updates = build_updates_for_record(result, policy=policy, today=today)
        if updates:
            approved[key] = updates
    return approved


def verify_and_enrich(records, api_results, lists=None, ranking=None, policy=None):
    """Atalho para o main.py: retorna (approved_updates, verification_results)."""
    results = verify_all(records, api_results, lists=lists, ranking=ranking)
    return build_approved_updates(results, policy=policy), results
