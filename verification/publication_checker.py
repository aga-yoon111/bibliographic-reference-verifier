"""
Qualidade da publicação: retratações, periódicos/editoras predatórios,
whitelists/blacklists e rankings.

As listas ficam em arquivos de texto em data/lists/ (um nome ou ISSN por linha,
linhas iniciadas com # são comentários). Assim a equipe atualiza as listas
sem mexer no código.
"""

import csv
import os

from .utils import normalize_text

DEFAULT_LIST_DIR = os.path.join("data", "lists")
DEFAULT_LIST_FILES = {
    "predatory_journals": "predatory_journals.txt",
    "predatory_publishers": "predatory_publishers.txt",
    "journal_whitelist": "whitelist_journals.txt",
}


# ---------------------------------------------------------------------------
# Retratações
# ---------------------------------------------------------------------------

def check_retraction(best_candidate, all_candidates=None):
    """
    Considera retratado se o melhor candidato tiver is_retracted=True.
    Também olha os demais candidatos com o mesmo DOI (Crossref e OpenAlex
    nem sempre concordam).
    """
    if not best_candidate:
        return {"retracted": None, "sources": []}
    doi = best_candidate.get("doi")
    pool = [best_candidate] + [c for c in all_candidates or []
                               if c is not best_candidate and doi and c.get("doi") == doi]
    sources = sorted({c.get("source") for c in pool if c.get("is_retracted") is True})
    if sources:
        return {"retracted": True, "sources": sources}
    known = any(c.get("is_retracted") is False for c in pool)
    return {"retracted": False if known else None, "sources": []}


# ---------------------------------------------------------------------------
# Listas
# ---------------------------------------------------------------------------

def _normalize_entry(value):
    value = str(value).strip()
    compact = value.replace("-", "").upper()
    if len(compact) == 8 and compact[:7].isdigit():
        return "issn:" + compact  # ISSN
    return normalize_text(value)


def load_list(path):
    """Lê um .txt (um item por linha) ou .csv (primeira coluna)."""
    if not path or not os.path.exists(path):
        return set()
    items = set()
    with open(path, encoding="utf-8") as handle:
        if path.lower().endswith(".csv"):
            for row in csv.reader(handle):
                if row and row[0].strip() and not row[0].startswith("#"):
                    items.add(_normalize_entry(row[0]))
        else:
            for line in handle:
                line = line.strip()
                if line and not line.startswith("#"):
                    items.add(_normalize_entry(line))
    return items


def load_default_lists(base_dir=DEFAULT_LIST_DIR):
    return {name: load_list(os.path.join(base_dir, filename))
            for name, filename in DEFAULT_LIST_FILES.items()}


def check_venue_lists(venue, issns=None, publisher=None, lists=None):
    """
    Retorna {"status": "blacklisted" | "whitelisted" | "unknown", "reasons": [...]}.
    A blacklist tem prioridade sobre a whitelist.
    """
    lists = lists or {}
    venue_keys = {_normalize_entry(venue)} if venue else set()
    venue_keys |= {_normalize_entry(i) for i in issns or []}
    publisher_key = _normalize_entry(publisher) if publisher else None

    reasons = []
    if venue_keys & lists.get("predatory_journals", set()):
        reasons.append("predatory_journal")
    if publisher_key and publisher_key in lists.get("predatory_publishers", set()):
        reasons.append("predatory_publisher")
    if reasons:
        return {"status": "blacklisted", "reasons": reasons}
    if venue_keys & lists.get("journal_whitelist", set()):
        return {"status": "whitelisted", "reasons": ["journal_whitelist"]}
    return {"status": "unknown", "reasons": []}


# ---------------------------------------------------------------------------
# Rankings
# ---------------------------------------------------------------------------

def load_ranking(path):
    """
    CSV com cabeçalho 'issn,rank' (ex.: 1234-5678,Q1 ou A1 do Qualis).
    Retorna {"issn:12345678": "Q1", ...}.
    """
    ranking = {}
    if not path or not os.path.exists(path):
        return ranking
    with open(path, encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if row.get("issn") and row.get("rank"):
                ranking[_normalize_entry(row["issn"])] = row["rank"].strip()
    return ranking


def check_ranking(issns, ranking):
    for issn in issns or []:
        rank = (ranking or {}).get(_normalize_entry(issn))
        if rank:
            return rank
    return None
