Put your source files in this folder.

1. Files: .txt, .md (UTF-8 encoding) or .pdf (must contain selectable text; scanned PDFs need OCR first).
2. Copy manifest.example.json to manifest.json and add one entry per file.
3. Allowed values:
   lang:      ar | en
   tradition: sunni | shia | shared | academic
   kind:      primary | classical-history | hadith | tafsir | academic-study | modern-history
   verified:  true only after you have checked the text against the edition
4. Run: python ingest.py
5. Only add books you are allowed to use (you own them, they are public domain, or the license permits it).
