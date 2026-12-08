from pathlib import Path #library that helps access and manipulate files and folders
from typing import Any #helps work with type annotations. In this case, Any accepts any data type without specifying which one.

import bibtexparser

class BibtexReadError(Exception): #creates a class named BibtexReadError of type Exception, which already exists in Python
    """Error related to reading a BibTeX file.""" #docstring that explains what the class does
    pass #does not have a function yet

def load_bibtex_file( #function "load BibTeX files"
        file_path: str | Path) -> tuple[Any, list[dict[str, Any]]]:
                      #or    #returns         #list of dictionaries
    path = Path(file_path) #here I convert the path I receive into a Path object


            #file extension in lowercase, such as .bib
    if path.suffix.lower()!=".bib": #check whether it is actually a BibTeX file
        raise ValueError(
            "The file must have the extension .bib :(("
        )


    #check whether the file exists and matches
    if not path.is_file():
        raise FileNotFoundError(
            f"File not found: {path}"
        )


    try:                        #parse = interpret/analyze, so use bibtexparser to interpret the file and store the result in the library variable
        library = bibtexparser.parse_file( #read the file using bibtexparser
            str(path),
            encoding = "utf-8"
        )  
    except Exception as error: #if something goes wrong
        raise BibtexReadError(
            f"Unable to interpret the file: {error}") from error

    if library.failed_blocks: #check whether there are blocks that could not be parsed
        errors = [] #block = current block that could not be parsed
        for block in library.failed_blocks:
            errors.append(
                f"Line {block.start_line}: {block.error}"
            )                  #indicates which line the block starts on
        raise BibtexReadError(
            "The file contains entries with issues:\n" +"\n".join(errors))

    if not library.entries: #check whether there are references
        raise BibtexReadError("No bibliographic reference was found.")

    records = [] #list to store neatly organized records
        #entry
    for entry in library.entries: #iterate through entries = references

        fields = {} #organize fields in a dictionary
        field_names = set()

        for field in entry.fields:#iterate through the fields of EACH reference
            if field.key.lower() in field_names:
                raise BibtexReadError(f"Reference {entry.key} contains a duplicate field: {field.key}")
            field_names.add(field.key.lower())
            fields[field.key] = str(field.value) 

        record = { #organize records
            "key": entry.key,
            "entry_type": entry.entry_type,
            "fields": fields
        }  

        records.append(record)  #add record to the list

    return library, records #returns the parsed BibTeX file and the list of dictionaries
