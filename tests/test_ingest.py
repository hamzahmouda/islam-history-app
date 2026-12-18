import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ingest import chunk_text, normalize_text  # noqa: E402


class ChunkingTests(unittest.TestCase):
    def test_chunks_respect_size_limit(self):
        sentence = "This is a sentence of moderate length used for testing. "
        text = "\n\n".join(sentence * 12 for _ in range(10))
        chunks = chunk_text(text, max_chars=400)
        self.assertGreater(len(chunks), 1)
        for c in chunks:
            self.assertLessEqual(len(c), 400)

    def test_no_words_are_lost(self):
        text = "\n\n".join(f"Paragraph {i} with words number {i}." for i in range(50))
        rebuilt = " ".join(chunk_text(text, max_chars=200))
        self.assertEqual(rebuilt.split(), text.split())

    def test_arabic_sentences_are_split(self):
        para = "هذه جملة أولى طويلة نسبيا " * 10 + "؟ " + "هذه جملة ثانية " * 10 + "."
        chunks = chunk_text(para, max_chars=300)
        self.assertGreater(len(chunks), 1)

    def test_normalize_collapses_whitespace(self):
        self.assertEqual(normalize_text("a   b\r\n\r\n\r\n\r\nc"), "a b\n\nc")


if __name__ == "__main__":
    unittest.main()
