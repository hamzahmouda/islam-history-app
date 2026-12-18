import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import llm  # noqa: E402


class LLMBackendTests(unittest.TestCase):
    def setUp(self):
        self._old = os.environ.get("LLM_BACKEND")

    def tearDown(self):
        if self._old is None:
            os.environ.pop("LLM_BACKEND", None)
        else:
            os.environ["LLM_BACKEND"] = self._old

    def test_none_backend_returns_none(self):
        os.environ["LLM_BACKEND"] = "none"
        self.assertIsNone(llm.generate_answer("q", [{"id": "x", "lang": "en", "source": "s", "text": "t"}]))

    def test_unreachable_ollama_raises_unavailable(self):
        os.environ["LLM_BACKEND"] = "ollama"
        os.environ["OLLAMA_HOST"] = "http://127.0.0.1:1"  # nothing listens on port 1
        try:
            with self.assertRaises(llm.LLMUnavailable):
                llm.generate_answer("q", [{"id": "x", "lang": "en", "source": "s", "text": "t"}])
        finally:
            os.environ.pop("OLLAMA_HOST", None)


if __name__ == "__main__":
    unittest.main()
