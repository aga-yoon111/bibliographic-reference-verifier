
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import time
from pathlib import Path
from typing import Any

import requests
log = logging.getLogger("services")

# email pra API do crossrefe
MAILTO = os.environ.get("BIB_MAILTO", "")

USER_AGENT = f"bibliographic-reference-verifier/0.1 (mailto:{MAILTO or 'not-set'})"

TIMEOUT = 20
MAX_RETRIES = 4

CACHE_DIR = Path(os.environ.get("BIB_CACHE_DIR", "data/cache"))

# se a variavel BIB_NO_CACHE estiver preenchida, nao usa cache
USE_CACHE = os.environ.get("BIB_NO_CACHE", "") == ""

_session: requests.Session | None = None


def _get_session() -> requests.Session:
    # cria uma sessão só uma vez pra nao ficar abrindo toda hora
    global _session

    if _session is None:
        _session = requests.Session()
        _session.headers.update({"User-Agent": USER_AGENT})

    return _session

# parte das requisições e cache
def _cache_path(url: str, params: dict | None) -> Path:
    # uso o hash pra cada consulta ter seu proprio arquivo
    raw = url + "?" + json.dumps(params or {}, sort_keys=True)
    return CACHE_DIR / (hashlib.sha1(raw.encode()).hexdigest() + ".json")


def http_get_json(
    url: str,
    params: dict | None = None,
    headers: dict | None = None
) -> dict | None:
    """Busca os dados da API e tenta devolver em json."""

    cache_file = _cache_path(url, params)

    # primeiro olha se ja tem essa consulta salva
    if USE_CACHE and cache_file.exists():
        try:
            return json.loads(cache_file.read_text(encoding="utf-8"))
        except Exception:
            # se o arquivo estiver ruim, só faz a consulta normal
            pass

    for attempt in range(MAX_RETRIES):
        try:
            resp = _get_session().get(
                url,
                params=params,
                headers=headers,
                timeout=TIMEOUT
            )

        except requests.RequestException as err:
            log.warning("Erro na conexão: %s", err)

            # espera um pouco antes de tentar de novo
            time.sleep(2 ** attempt)
            continue

        if resp.status_code == 404:
            # nao encontrou o registro
            _save_cache(cache_file, None)
            return None

        if resp.status_code == 429 or resp.status_code >= 500:
            wait = float(resp.headers.get("Retry-After", 2 ** attempt))

            log.warning(
                "Erro HTTP %s, tentando novamente em %.0fs",
                resp.status_code,
                wait
            )

            time.sleep(min(wait, 30))
            continue

        if resp.status_code != 200:
            log.error("Erro HTTP %s em %s", resp.status_code, url)
            return None

        try:
            data = resp.json()
        except ValueError:
            log.error("A resposta nao veio em json")
            return None

        _save_cache(cache_file, data)
        return data

    log.error("Nao consegui buscar %s depois de %d tentativas",
              url, MAX_RETRIES)

    return None


def _save_cache(path: Path, data: Any) -> None:
    # salva a resposta pra nao precisar consultar a API de novo
    if not USE_CACHE:
        return

    try:
        path.parent.mkdir(parents=True, exist_ok=True)

        path.write_text(
            json.dumps(data, ensure_ascii=False),
            encoding="utf-8"
        )

    except OSError:
        # se nao conseguir salvar, continua normalmente
        pass



# limpando os dados que vem do bibtex

def clean_title(title: str | None) -> str:
    """Remove chaves e espaços sobrando do titulo."""

    if not title:
        return ""

    title = re.sub(r"[{}]", "", title)

    return re.sub(r"\s+", " ", title).strip()


# regex pra encontrar um DOI mesmo se estiver dentro de uma url
_DOI_RE = re.compile(r"10\.\d{4,9}/[^\s\"<>]+", re.IGNORECASE)


def clean_doi(value: str | None) -> str | None:
    """Tenta pegar só o DOI."""

    if not value:
        return None

    match = _DOI_RE.search(value.strip())

    if not match:
        return None

    # tira pontuação que pode ter ficado no final
    return match.group(0).rstrip(".,;)").lower()


def get_doi_from_fields(fields: dict) -> str | None:
    # primeiro tenta no campo doi, depois na url
    return clean_doi(fields.get("doi")) or clean_doi(fields.get("url"))


def first_author_family(author_field: str | None) -> str | None:
    """Pega o sobrenome do primeiro autor."""

    if not author_field:
        return None

    # no bibtex os autores geralmente ficam separados por and
    first = re.split(r"\s+and\s+", author_field.strip(), maxsplit=1)[0]

    first = clean_title(first)

    if "," in first:
        return first.split(",")[0].strip() or None

    parts = first.split()

    return parts[-1] if parts else None


def to_int_year(value: Any) -> int | None:
    # procura um ano entre 1500 e 2099
    match = re.search(r"\b(1[5-9]\d\d|20\d\d)\b", str(value or ""))

    if match:
        return int(match.group(1))

    return None


# formato que os candidatos precisam seguir

def empty_candidate(source: str, query_type: str) -> dict:
    """Cria um candidato vazio pra manter o mesmo formato."""

    return {
        "source": source,             # crossref ou openalex
        "query_type": query_type,     # doi ou title
        "api_score": None,
        "doi": None,
        "title": None,
        "authors": [],                # lista de autores
        "year": None,
        "container_title": None,      # revista, livro ou anais
        "volume": None,
        "issue": None,
        "pages": None,
        "publisher": None,
        "issn": [],
        "type": None,
        "url": None,
        "language": None,
        "is_retracted": None,         # pode ser true, false ou desconhecido
        "raw": None,                  # resposta original da api
    }
