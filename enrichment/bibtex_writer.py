from pathlib  import Path
from copy import deepcopy #function that copies all nested objects inside it without changing the original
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
    destination = Path(output_path)

    #Check whether the destination has the .bib extension
    if destination.suffix.lower() != ".bib":
        raise ValueError(
            "The output file must have the .bib extension"
        )


    if input_path is not None: #if the original path was provided
        source = Path(input_path)

        if destination.resolve()==source.resolve():
            raise ValueError(
                "The original file cannot be overwritten."
            )


    updated_library = deepcopy(library)

    #Organizes the entries by key in a dictionary, where the key of each item is the reference key and the value is the reference (the object)
    entries_by_key = {} #makes it easier to locate references that need to be changed
    for entry in updated_library.entries:
        entries_by_key[entry.key] = entry


    unknown_keys = (
        set(approved_updates.keys())- set(entries_by_key.keys())   
    )   
                                #returns elements that are in the first set but not in the second
    if unknown_keys:
        raise BibtexWriteError(
            f"References not found: {unknown_keys}"
        )

    #Part 2: making the approved changes to the references
    for citation_key, changes in approved_updates.items(): #for each key and its corresponding change
        if not isinstance(changes, dict): #if the changes are not a dictionary
            raise BibtexWriteError(
                f"Invalid changes for {citation_key}"
            )
        entry = entries_by_key[citation_key]
        existing_fields = {field.key.lower(): field.key for field in entry.fields}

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

            field_name = existing_fields.get(field_name.lower(), field_name)

            if new_value is None:
                continue

            value = str(new_value).strip() #converts the new value into text

            if value == "":
                continue

                        #places the new value in the correct field of the reference
            entry.set_field(
                Field(
                    key=field_name,
                    value=value
                )
            )
            existing_fields[field_name.lower()] = field_name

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

