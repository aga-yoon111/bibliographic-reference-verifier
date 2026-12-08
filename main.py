import argparse
from pathlib import Path

from pipeline import process_bibtex


def main(input_path: str | Path, output_path: str | Path | None = None) -> dict:
    """Keep the existing callable entry point available to terminal users."""
    return process_bibtex(input_path, output_path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Verify and enrich a BibTeX file.")
    parser.add_argument("input_path", type=Path, help="Input .bib file")
    parser.add_argument(
        "-o", "--output", type=Path,
        help="Output .bib file (default: output/<input-stem>-processed.bib)",
    )
    args = parser.parse_args()
    result = main(args.input_path, args.output)
    print("BibTeX:", result["output_path"])
    print("Report:", result["report_path"])
    print("Summary:", result["summary"])
    if result["warnings"]:
        print("Lookup failures:", len(result["warnings"]), "(see the JSON report)")
