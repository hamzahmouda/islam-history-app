"""Retrieval layer.

- Arabic/English normalization and light stemming
- Synonym groups (config/synonyms.json): "maghrib" also finds "sunset prayer", "مغرب" finds "maghrib"
- BM25 keyword search
- Optional multilingual semantic search (sentence-transformers), with embeddings cached on disk
- extra_terms: keywords from the query rewriter (llm.rewrite_query), added to the search
"""
import hashlib
import json
import math
import os
import re
import unicodedata
from collections import Counter
from pathlib import Path

BASE = Path(__file__).resolve().parent
SYNONYMS_PATH = BASE / "config" / "synonyms.json"
CACHE_DIR = BASE / "cache"

_DIACRITICS = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED]")
_STOP_RAW = [
    "the", "a", "an", "of", "and", "or", "in", "on", "to", "from", "was", "is", "be", "by", "it",
    "what", "when", "who", "where", "how", "did", "does", "about", "for", "with", "that", "this",
    "في", "من", "على", "عن", "إلى", "ما", "متى", "هو", "هي", "أو", "أن", "كان",
]


def normalize(text: str) -> str:
    """Lowercase, strip Arabic diacritics and tatweel, unify common letter variants."""
    text = unicodedata.normalize("NFKC", text)
    text = _DIACRITICS.sub("", text)
    text = text.replace("\u0640", "")
    text = re.sub("[إأآ]", "ا", text)
    text = text.replace("ى", "ي").replace("ة", "ه")
    return text.lower()


STOPWORDS = {normalize(w) for w in _STOP_RAW}


def _stem(token: str) -> str:
    """Very light stemming: 'pray', 'prayed', 'praying', 'prayers' share a root.
    Arabic: removes the definite article 'ال' ('المدينه' matches 'مدينه')."""
    if token.isascii():
        for suffix in ("ing", "ers", "er", "ed", "es", "s"):
            if token.endswith(suffix) and len(token) - len(suffix) >= 4:
                return token[: -len(suffix)]
        return token
    if token.startswith("ال") and len(token) - 2 >= 3:
        return token[2:]
    return token


def tokenize(text: str) -> list[str]:
    tokens = []
    for t in re.findall(r"\w+", normalize(text)):
        if len(t) < 2 or t in STOPWORDS:
            continue
        t = _stem(t)
        if t not in STOPWORDS:
            tokens.append(t)
    return tokens


def load_synonyms(path=SYNONYMS_PATH) -> dict:
    """Each group lists terms that mean the same thing. Returns token -> set of equivalent tokens."""
    if not Path(path).exists():
        return {}
    groups = json.loads(Path(path).read_text(encoding="utf-8"))["groups"]
    table = {}
    for group in groups:
        terms = set()
        for phrase in group:
            terms.update(tokenize(phrase))
        for t in terms:
            table.setdefault(t, set()).update(terms - {t})
    return table


def expand_tokens(tokens: list[str], table: dict) -> list[str]:
    out, seen = [], set()
    for t in tokens:
        for x in [t, *sorted(table.get(t, ()))]:
            if x not in seen:
                seen.add(x)
                out.append(x)
    return out


def load_corpus(path) -> list[dict]:
    """Load a JSON Lines corpus. Each line needs id, lang, title, text and source."""
    docs = []
    with open(path, encoding="utf-8") as f:
        for line_no, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            item = json.loads(line)
            for field in ("id", "lang", "title", "text", "source"):
                if field not in item:
                    raise ValueError(f"{path}:{line_no} is missing field '{field}'")
            item.setdefault("tradition", "general")
            item.setdefault("verified", False)
            docs.append(item)
    ids = [d["id"] for d in docs]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate ids in corpus")
    return docs


def load_corpus_dir(directory) -> list[dict]:
    """Load every .jsonl file in a folder as one corpus, checking ids across files."""
    docs = []
    for path in sorted(Path(directory).glob("*.jsonl")):
        docs.extend(load_corpus(path))
    ids = [d["id"] for d in docs]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate ids across corpus files")
    return docs


class BM25:
    def __init__(self, docs_tokens, k1=1.5, b=0.75):
        self.docs = docs_tokens
        self.k1, self.b = k1, b
        self.n = len(docs_tokens)
        self.avgdl = max(sum(len(d) for d in docs_tokens) / max(self.n, 1), 1.0)
        self.tf = [Counter(d) for d in docs_tokens]
        df = Counter()
        for d in docs_tokens:
            df.update(set(d))
        self.df = df
        self.idf = {t: math.log(1 + (self.n - c + 0.5) / (c + 0.5)) for t, c in df.items()}

    def scores(self, query_tokens):
        out = []
        for tf, doc in zip(self.tf, self.docs):
            dl = len(doc)
            s = 0.0
            for t in query_tokens:
                f = tf.get(t, 0)
                if not f:
                    continue
                s += self.idf[t] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * dl / self.avgdl))
            out.append(s)
        return out


class Retriever:
    def __init__(self, corpus, use_embeddings=False, embedding_model=None, synonyms_path=SYNONYMS_PATH):
        self.corpus = corpus
        self._texts = [f"{d['title']} {d['text']}" for d in corpus]
        self.synonyms = load_synonyms(synonyms_path)
        self.bm25 = BM25([tokenize(t) for t in self._texts])
        self.embedder = None
        self.model_name = None
        self._doc_vecs = None
        if use_embeddings:
            self._load_embeddings(embedding_model or os.getenv("EMBEDDING_MODEL", "intfloat/multilingual-e5-small"))

    # ----- semantic search -----

    def _is_e5(self) -> bool:
        return bool(self.model_name) and "e5" in self.model_name.lower()

    def _doc_text(self, text: str) -> str:
        return f"passage: {text}" if self._is_e5() else text

    def _query_text(self, text: str) -> str:
        return f"query: {text}" if self._is_e5() else text

    def _load_embeddings(self, model_name):
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError:
            print("[rag] sentence-transformers not installed; using keyword search only.")
            return
        self.model_name = model_name
        self.embedder = SentenceTransformer(model_name)
        docs = [self._doc_text(t) for t in self._texts]
        self._doc_vecs = self._cached_doc_vectors(docs)

    def _cached_doc_vectors(self, docs):
        import numpy as np

        CACHE_DIR.mkdir(exist_ok=True)
        sig = hashlib.sha256(self.model_name.encode("utf-8"))
        for d in docs:
            sig.update(d.encode("utf-8"))
        safe_name = re.sub(r"[^A-Za-z0-9]+", "_", self.model_name)
        path = CACHE_DIR / f"{safe_name}-{sig.hexdigest()[:16]}.npy"
        if path.exists():
            print(f"[rag] loading cached embeddings: {path.name}")
            return np.load(path)
        print("[rag] building embeddings. The first run is slow on a laptop; the result is cached.")
        vecs = self.embedder.encode(docs, batch_size=32, normalize_embeddings=True, show_progress_bar=True)
        vecs = np.asarray(vecs, dtype="float32")
        np.save(path, vecs)
        return vecs

    # ----- search -----

    def search(self, query, lang=None, k=4, extra_terms=None):
        if not query.strip() or not self.corpus:
            return []
        tokens = tokenize(query)
        if extra_terms:
            tokens += tokenize(extra_terms)
        tokens = expand_tokens(tokens, self.synonyms)

        keyword = self.bm25.scores(tokens)
        top = max(keyword) or 1.0
        kw = [s / top for s in keyword]

        if self.embedder is not None:
            qv = self.embedder.encode([self._query_text(query)], normalize_embeddings=True)[0]
            sims = self._doc_vecs @ qv
            span = float(sims.max() - sims.min()) or 1e-9
            sem = (sims - sims.min()) / span
            scores = [0.35 * a + 0.65 * float(b) for a, b in zip(kw, sem)]
            threshold = -1.0  # semantic scores always rank the corpus; the top k are returned
        else:
            scores = kw
            threshold = 0.0

        ranked = sorted(range(len(self.corpus)), key=lambda i: scores[i], reverse=True)
        results = []
        for i in ranked:
            if scores[i] <= threshold:
                break
            doc = self.corpus[i]
            if lang and doc["lang"] != lang:
                continue
            results.append({**doc, "score": round(float(scores[i]), 3)})
            if len(results) == k:
                break
        return results
