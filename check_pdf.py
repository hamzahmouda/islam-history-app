"""Shows what text each PDF page contains, so you can see which extractor works and which pages are images.

Usage:  python check_pdf.py data/sources/albukhari01.pdf
"""
import sys
from pathlib import Path


def main():
    if len(sys.argv) < 2:
        sys.exit("Usage: python check_pdf.py <file.pdf>")
    path = Path(sys.argv[1])
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        import pymupdf as fitz
    except ImportError:
        import fitz
    doc = fitz.open(str(path))
    total = len(doc)
    empty = []
    chars = 0
    for i, page in enumerate(doc, 1):
        text = page.get_text("text", sort=True)
        n = len(text.strip())
        chars += n
        if n == 0:
            empty.append(i)
        if i <= 3:
            print(f"--- page {i}: {n} characters")
            print(text.strip()[:300])
            print()
    print(f"Pages: {total}")
    print(f"Pages with text: {total - len(empty)}")
    print(f"Pages with no text (images, need OCR): {len(empty)}")
    if empty:
        print("First empty pages:", empty[:20])
    print(f"Total characters: {chars}")


if __name__ == "__main__":
    main()
