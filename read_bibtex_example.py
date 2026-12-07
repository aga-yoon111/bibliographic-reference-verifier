import bibtexparser

#create the file path
file_path = "data/text.bib" #the path goes here

library = bibtexparser.parse_file(file_path) #reads the BibTeX file at this path and returns an object named library

#show how many references were found
print("Total references", len(library.entries))

#show each reference using a for loop
for entry in library.entries:
    print("Key:", entry.key)
    print("Type:", entry.entry_type)

    for field in entry.fields: #show the entry fields
        print(field.key, "=", field.value)

    print("-------------------")
