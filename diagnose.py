"""Shows why a question does or does not find passages.

Usage:  python diagnose.py "your question"
        python diagnose.py maghrib
"""
import sys
from pathlib import Path

from rag import Retriever, load_corpus_dir, tokenize

BASE = Path(__file__).resolve().parent


def main():
    if len(sys.argv) < 2:
        sys.exit('Usage: python diagnose.py "your question"')
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    query = " ".join(sys.argv[1:])
    corpus = load_corpus_dir(BASE / "corpus")
    retriever = Retriever(corpus)

    tokens = tokenize(query)
    print(f"Passages in library: {len(corpus)}")
    print(f"Query words after cleaning: {tokens}")
    for t in tokens:
        count = retriever.bm25.df.get(t, 0)
        print(f"  '{t}': found in {count} passages")
    if not tokens:
        print("No usable words: the question only contains stopwords.")
        return

    results = retriever.search(query, k=4)
    if not results:
        print("\nNo passage matches. Try a word from the book itself (check the 'found in' counts above).")
        return
    print("\nTop matches:")
    for r in results:
        print(f"- {r['id']} (score {r['score']}) {r['title']}")
        print(f"  {r['text'][:150]!r}")


if __name__ == "__main__":
    main()
