from pathlib import Path
from typing import Any 

import bibtexparser

class BibtexReadError(Exception):
    """Error related to reading a BibTeX file.""" 
    pass 

def load_bibtex_file(
        file_path: str | Path) -> tuple[Any, list[dict[str, Any]]]:
    """Reads a BibTeX file and returns its library and entries as dictionaries."""
            
    path = Path(file_path)

    if path.suffix.lower()!=".bib": 
        raise ValueError(
            "The file must have the extension .bib :(("
        )

    if not path.is_file():
        raise FileNotFoundError(
            f"File not found: {path}"
        )


    try:                 
        library = bibtexparser.parse_file( 
            str(path),
            encoding = "utf-8"
        )  
    except Exception as error: 
        raise BibtexReadError(
            f"Unable to interpret the file: {error}") from error

    if library.failed_blocks: 
        errors = [] 
        for block in library.failed_blocks:
            errors.append(
                f"Line {block.start_line}: {block.error}"
            )                  
        raise BibtexReadError(
            "The file contains entries with issues:\n" +"\n".join(errors))

    if not library.entries: 
        raise BibtexReadError("No bibliographic reference was found.")

    records = [] 
            
    # Convert parsed entries into the structure used by the project.
    for entry in library.entries: 

        fields = {}
        field_names = set()

        for field in entry.fields:
            if field.key.lower() in field_names:
                raise BibtexReadError(f"Reference {entry.key} contains a duplicate field: {field.key}")
            field_names.add(field.key.lower())
            fields[field.key] = str(field.value) 

        record = { 
            "key": entry.key,
            "entry_type": entry.entry_type,
            "fields": fields
        }  

        records.append(record)  

    return library, records
