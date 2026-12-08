from pathlib import Path
from typing import Any 

import bibtexparser

class BibtexReadError(Exception):
    """Error related to reading a BibTeX file.""" 
    pass #does not have a function yet

def load_bibtex_file(
        file_path: str | Path) -> tuple[Any, list[dict[str, Any]]]:
    path = Path(file_path)
    """Reads a BibTeX file and returns its library and entries as dictionaries."""

    if path.suffix.lower()!=".bib": #check whether it is actually a BibTeX file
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

    records = [] #list to store neatly organized records
            
# Convert parsed entries into the structure used by the project.
    for entry in library.entries: 

        fields = {} 

        for field in entry.fields:
            fields[field.key] = str(field.value) 

        record = { #organize records
            "key": entry.key,
            "entry_type": entry.entry_type,
            "fields": fields
        }  

        records.append(record)  

    return library, records
