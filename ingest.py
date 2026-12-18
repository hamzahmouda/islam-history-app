"""Build the searchable library from YOUR OWN source files.

1. Put your books in data/sources/ (.txt, .md, .html, .htm or .pdf).
2. Describe them in data/sources/manifest.json.
3. Run: python ingest.py
Output: corpus/library.jsonl, loaded automatically by app.py at startup.
"""
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

BASE = Path(__file__).resolve().parent
SOURCES = BASE / "data" / "sources"
MANIFEST = SOURCES / "manifest.json"
OUTPUT = BASE / "corpus" / "library.jsonl"

CHUNK_CHARS = 900
REQUIRED = ("id", "file", "title", "author", "lang", "tradition", "kind")
ALLOWED_LANG = {"ar", "en"}
ALLOWED_TRADITION = {"sunni", "shia", "shared", "academic"}
ALLOWED_KIND = {"primary", "classical-history", "hadith", "tafsir", "academic-study", "modern-history"}
SUPPORTED = {".txt", ".md", ".html", ".htm", ".pdf"}

# Table-of-contents lines: dot leaders ("Hadith.......12") and bare page numbers.
TOC_LINE = re.compile(r"\.{4,}|\u2026{2,}")
PAGE_NUMBER_LINE = re.compile(r"^\s*(?:page\s*)?\d{1,4}\s*$", re.IGNORECASE)


# ---------- reading files ----------

class _HTMLText(HTMLParser):
    """Extracts visible text from an HTML page, skipping scripts, styles and the page head."""
    BLOCK = {"p", "div", "br", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "section", "article"}
    SKIP = {"script", "style", "head", "noscript"}

    def __init__(self):
        super().__init__()
        self.parts = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1
        elif tag in self.BLOCK:
            self.parts.append("\n\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def resolve_file(name: str):
    """Return the path named in the manifest. If the extension differs (for example .html vs .pdf),
    use the file with the same name and say so."""
    exact = SOURCES / name
    if exact.exists():
        return exact
    stem = Path(name).stem.lower()
    matches = [p for p in SOURCES.iterdir()
               if p.is_file() and p.stem.lower() == stem and p.suffix.lower() in SUPPORTED]
    if len(matches) == 1:
        print(f"  note: '{name}' not found exactly, using '{matches[0].name}'")
        return matches[0]
    return None


def read_text(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in (".txt", ".md"):
        return path.read_text(encoding="utf-8", errors="replace")
    if suffix in (".html", ".htm"):
        parser = _HTMLText()
        parser.feed(path.read_text(encoding="utf-8", errors="replace"))
        return "".join(parser.parts)
    if suffix == ".pdf":
        try:
            from pypdf import PdfReader
        except ImportError:
            sys.exit("PDF sources need pypdf: python -m pip install pypdf")
        reader = PdfReader(str(path))
        return "\n\n".join((page.extract_text() or "") for page in reader.pages)
    raise ValueError(f"Unsupported file type: {path.name}")


# ---------- cleaning and chunking ----------

def drop_noise_lines(text: str) -> str:
    """Remove table-of-contents entries and bare page numbers, which otherwise match many questions."""
    kept = []
    for line in text.split("\n"):
        if TOC_LINE.search(line) or PAGE_NUMBER_LINE.match(line):
            continue
        kept.append(line)
    return "\n".join(kept)


def normalize_text(text: str) -> str:
    text = text.replace("\r\n", "\n")
    text = drop_noise_lines(text)
    text = re.sub(r"[ \t\u00a0]+", " ", text)
    text = re.sub(r"\n[ \t]+", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)            # keep paragraph breaks
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)      # words split across lines
    text = re.sub(r"(?<!\n)\n(?!\n)", " ", text)      # ordinary line wraps become spaces
    return text.strip()


def _split_long(paragraph: str, max_chars: int) -> list[str]:
    sentences = re.split(r"(?<=[.!?؟])\s+", paragraph)
    pieces, current = [], ""
    for s in sentences:
        if current and len(current) + 1 + len(s) > max_chars:
            pieces.append(current)
            current = s
        else:
            current = f"{current} {s}".strip()
    if current:
        pieces.append(current)
    return pieces


def chunk_text(text: str, max_chars: int = CHUNK_CHARS) -> list[str]:
    """Group paragraphs into chunks of at most max_chars (one very long sentence may exceed it)."""
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks, current = [], ""
    for para in paragraphs:
        pieces = [para] if len(para) <= max_chars else _split_long(para, max_chars)
        for piece in pieces:
            if current and len(current) + 1 + len(piece) > max_chars:
                chunks.append(current)
                current = piece
            else:
                current = f"{current}\n{piece}" if current else piece
    if current:
        chunks.append(current)
    return chunks


# ---------- manifest and build ----------

def load_manifest() -> list[dict]:
    if not MANIFEST.exists():
        sys.exit(f"Missing {MANIFEST}. Create manifest.json from manifest.example.json.")
    try:
        entries = json.loads(MANIFEST.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        sys.exit(f"manifest.json is not valid JSON: {exc}")
    ids = set()
    for i, e in enumerate(entries, 1):
        for field in REQUIRED:
            if field not in e:
                sys.exit(f"manifest entry {i} is missing '{field}'")
        if e["id"] in ids:
            sys.exit(f"manifest: duplicate id '{e['id']}'")
        ids.add(e["id"])
        if e["lang"] not in ALLOWED_LANG:
            sys.exit(f"manifest '{e['id']}': lang must be one of {sorted(ALLOWED_LANG)}")
        if e["tradition"] not in ALLOWED_TRADITION:
            sys.exit(f"manifest '{e['id']}': tradition must be one of {sorted(ALLOWED_TRADITION)}")
        if e["kind"] not in ALLOWED_KIND:
            sys.exit(f"manifest '{e['id']}': kind must be one of {sorted(ALLOWED_KIND)}")
    return entries


def build() -> int:
    entries = load_manifest()
    records = []
    for e in entries:
        print(f"[{e['id']}] {e['title']}")
        path = resolve_file(e["file"])
        if path is None:
            available = sorted(p.name for p in SOURCES.iterdir() if p.is_file())
            sys.exit(f"  file not found: {e['file']}\n  files in data/sources/: {available}")

        raw_chars = len(read_text(path))
        text = normalize_text(read_text(path))
        if not text:
            print("  WARNING: no text extracted (scanned PDF? it needs OCR first). Skipped.")
            continue

        chunks = chunk_text(text)
        print(f"  {raw_chars} characters read, {len(text)} kept after cleaning, {len(chunks)} passages")
        if chunks:
            print(f"  first passage starts: {chunks[0][:70]}")

        citation = f"{e['author']}, {e['title']}"
        if e.get("edition"):
            citation += f", {e['edition']}"
        for n, chunk in enumerate(chunks, 1):
            records.append({
                "id": f"{e['id']}-{n:04d}",
                "lang": e["lang"],
                "era": e.get("era", ""),
                "title": e["title"],
                "author": e["author"],
                "text": chunk,
                "source": citation,
                "tradition": e["tradition"],
                "kind": e["kind"],
                "verified": bool(e.get("verified", False)),
            })

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"\nDone: wrote {len(records)} passages from {len(entries)} sources to {OUTPUT}")
    return len(records)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    build()
