from pathlib  import Path
from copy import deepcopy 
from typing import Any

import bibtexparser
from bibtexparser.model import Field

class BibtexWriteError(Exception):
    """Error related to generating the BibTeX file."""
    pass

def write_enriched_bibtex(
    library: Any,
    approved_updates: dict,
    #the value is another dictionary with fields to update
    output_path: str | Path,
    input_path: str | Path | None=None
 ) -> Path:

     """Applies approved field updates and writes the resulting library to a BibTeX file."""
     
    destination = Path(output_path)

    
    if destination.suffix.lower() != ".bib":
        raise ValueError(
            "The output file must have the .bib extension"
        )


    if input_path is not None:
        source = Path(input_path)

        if destination.resolve()==source.resolve():
            raise ValueError(
                "The original file cannot be overwritten."
            )


    updated_library = deepcopy(library)

  # Index entries by citation key for lookup.
    entries_by_key = {} #makes it easier to locate references that need to be changed
    for entry in updated_library.entries:
        entries_by_key[entry.key] = entry


    unknown_keys = (
        set(approved_updates.keys())- set(entries_by_key.keys())   
    )   
                            
    if unknown_keys:
        raise BibtexWriteError(
            f"References not found: {unknown_keys}"
        )
# Apply the approved changes to each entry.
    for citation_key, changes in approved_updates.items(): 
        if not isinstance(changes, dict):
            raise BibtexWriteError(
                f"Invalid changes for {citation_key}"
            )
        entry = entries_by_key[citation_key]

        for field_name, new_value in changes.items():
            if not isinstance(field_name, str) or not field_name.strip():
                raise BibtexWriteError(
                    "Invalid field name."
                )

            field_name = field_name.strip()
                                #within, is
            if field_name.lower() in {"key", "entry_type"}:
                raise BibtexWriteError(
                    f"Changing {field_name} is not allowed."
                )       

            if new_value is None:
                continue

            value = str(new_value).strip() 

            if value == "":
                continue

                   
            entry.set_field(
                Field(
                    key=field_name,
                    value=value
                )
            )

    destination.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    #writes to a new .bib file
    bibtexparser.write_file(
        str(destination),
        updated_library,
        encoding="utf-8"
    )
    return destination

