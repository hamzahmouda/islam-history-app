import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from rag import Retriever, load_corpus, normalize  # noqa: E402

CORPUS_PATH = ROOT / "tests" / "fixtures" / "sample_corpus.jsonl"


class NormalizeTests(unittest.TestCase):
    def test_strips_diacritics(self):
        self.assertEqual(normalize("مَكَّةُ"), normalize("مكة"))

    def test_unifies_alef_variants(self):
        self.assertEqual(normalize("إلى"), normalize("الى"))

    def test_lowercases_english(self):
        self.assertEqual(normalize("Medina"), "medina")


class CorpusTests(unittest.TestCase):
    def test_corpus_loads_with_unique_ids(self):
        docs = load_corpus(CORPUS_PATH)
        self.assertGreater(len(docs), 0)
        self.assertEqual(len({d["id"] for d in docs}), len(docs))


class RetrievalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.docs = load_corpus(CORPUS_PATH)
        cls.retriever = Retriever(cls.docs)

    def test_english_query_finds_hijra(self):
        results = self.retriever.search("Hijra migration to Medina")
        self.assertEqual(results[0]["id"], "hijra-622-en")

    def test_arabic_query_finds_hijra(self):
        results = self.retriever.search("الهجرة المدينة")
        self.assertEqual(results[0]["id"], "hijra-622-ar")

    def test_arabic_ordinal_query(self):
        results = self.retriever.search("ثاني")
        self.assertEqual(results[0]["id"], "umar-ar")

    def test_english_ordinal_query(self):
        results = self.retriever.search("second caliph")
        self.assertEqual(results[0]["id"], "umar-en")

    def test_language_filter_is_respected(self):
        results = self.retriever.search("caliph", lang="en")
        self.assertTrue(results)
        for r in results:
            self.assertEqual(r["lang"], "en")

    def test_unrelated_query_returns_nothing(self):
        self.assertEqual(self.retriever.search("quantum chromodynamics"), [])

    def test_empty_query_returns_nothing(self):
        self.assertEqual(self.retriever.search("   "), [])


if __name__ == "__main__":
    unittest.main()
