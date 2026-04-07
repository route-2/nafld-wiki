"""
parse_pdfs.py
-------------
Finds all PDFs in raw/, extracts text, saves as .md alongside the PDF.
"""

import fitz 
import re
from pathlib import Path

RAW_DIR = Path("raw")


def pdf_to_md(pdf_path: Path) -> str:
    """Extract text from PDF and convert to clean markdown."""
    doc = fitz.open(pdf_path)
    sections = []

    for page_num, page in enumerate(doc, start=1):
        text = page.get_text("text")
        if text.strip():
            sections.append(f"<!-- page {page_num} -->\n{text.strip()}")

    doc.close()
    full_text = "\n\n".join(sections)

    # Basic cleanup
    full_text = re.sub(r'\n{3,}', '\n\n', full_text)   # collapse excess newlines
    full_text = re.sub(r'(\w)-\n(\w)', r'\1\2', full_text)  # fix hyphenated line breaks

    return full_text


def parse_all_pdfs():
    pdfs = list(RAW_DIR.glob("*.pdf"))

    if not pdfs:
        print("[!] No PDFs found in raw/")
        print("    Drop your downloaded PDFs into raw/ and run again.")
        return

    print(f"[+] Found {len(pdfs)} PDFs in raw/\n")

    success = 0
    skipped = 0

    for pdf_path in pdfs:
        md_path = pdf_path.with_suffix(".md")

        # Skip if already converted
        if md_path.exists():
            print(f"  [skip] {pdf_path.name} → already converted")
            skipped += 1
            continue

        try:
            print(f"  [+] Converting {pdf_path.name}...")
            text = pdf_to_md(pdf_path)

            if len(text.strip()) < 100:
                print(f"  [!] {pdf_path.name} — extracted text too short, may be scanned/image PDF")
                continue

            # Write markdown with header
            header = f"""---
source: local PDF
original_file: {pdf_path.name}
ingested: auto
---

"""
            md_path.write_text(header + text, encoding="utf-8")
            print(f"      → saved as {md_path.name} ({len(text):,} chars)")
            success += 1

        except Exception as e:
            print(f"  [!] Failed: {pdf_path.name} — {e}")

    print(f"\n✓ Done — {success} converted, {skipped} skipped")
    print(f"  Markdown files saved alongside PDFs in raw/")


if __name__ == "__main__":
    parse_all_pdfs()