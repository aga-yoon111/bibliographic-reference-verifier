"""Attach verification details to exact entry ranges in the displayed file."""

import bibtexparser
from urllib.parse import quote, urlparse


def matched_publication(result):
    candidate = result.get("best_candidate")
    if not candidate or result["status"] == "not_found":
        return None
    doi = candidate.get("doi")
    url = "https://doi.org/" + quote(doi, safe="/") if doi else candidate.get("url")
    if url and urlparse(url).scheme not in ("http", "https"):
        url = None
    authors = [" ".join(filter(None, (author.get("given"), author.get("family"))))
               for author in candidate.get("authors", [])]
    return {"title": candidate.get("title"), "authors": ", ".join(authors),
            "year": candidate.get("year"), "venue": candidate.get("venue"), "url": url}


def reference_details(original, processed, results):
    originals = {entry.key: entry.raw for entry in bibtexparser.parse_string(original).entries}
    processed = processed.replace("\r\n", "\n").replace("\r", "\n")
    references = []
    cursor, offset = 0, 0
    for entry in bibtexparser.parse_string(processed).entries:
        result = results[entry.key]
        start = processed.index(entry.raw, cursor)
        # CodeMirror counts UTF-16 code units, including two for emoji.
        offset += len(processed[cursor:start].encode("utf-16-le")) // 2
        end = offset + len(entry.raw.encode("utf-16-le")) // 2
        references.append({
            "key": entry.key,
            "from": offset,
            "to": end,
            "original": originals[entry.key],
            "status": result["status"],
            "source": result.get("source"),
            "confidence": result.get("confidence"),
            "issues": result.get("issues", []),
            "warnings": result.get("retrieval_warnings", []),
            "matched": matched_publication(result),
        })
        cursor, offset = start + len(entry.raw), end
    return references


def pending_removal(reference):
    # A failed provider request is not evidence that a reference was not found.
    return reference["status"] == "not_found" and not reference["warnings"]


def default_download(document):
    """The no-JavaScript download excludes entries awaiting a keep decision."""
    text = document["processed"].replace("\r\n", "\n").replace("\r", "\n").encode("utf-16-le")
    for reference in reversed(document["references"]):
        if pending_removal(reference):
            text = text[:reference["from"] * 2] + text[reference["to"] * 2:]
    return text.decode("utf-16-le").encode("utf-8")
