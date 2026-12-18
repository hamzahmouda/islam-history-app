"""Flask entry point: page, timeline, period books, book upload and the question endpoint."""
import json
import logging
import os
import re
import threading
import unicodedata
import uuid
from collections import Counter
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request
from werkzeug.utils import secure_filename

import ingest
from llm import LLMUnavailable, backend_name, generate_answer, rewrite_query
from rag import Retriever, expand_tokens, load_corpus_dir, tokenize

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")
SOURCES = BASE_DIR / "data" / "sources"
MANIFEST = SOURCES / "manifest.json"
ALLOWED_UPLOAD = {".pdf", ".html", ".htm", ".txt", ".md"}
MAX_QUESTION_CHARS = 500
MAX_FOCUS_CHARS = 60
CANDIDATES = 400
RESULTS = 4

NOT_FOUND = (
    "لم أجد ما يجيب عن هذا السؤال في المصادر الحالية.\n"
    "No answer found in the current sources."
)

TIMELINE = json.loads((BASE_DIR / "config" / "timeline.json").read_text(encoding="utf-8"))
ERA_TERMS = {item["id"]: item.get("terms", []) for item in TIMELINE["eras"] + TIMELINE["dynasties"]}

CATEGORY_TEST = {
    "sunnah": lambda d: d.get("tradition") in ("sunni", "shared") or d.get("kind") == "hadith",
    "shia": lambda d: d.get("tradition") in ("shia", "shared"),
    "history": lambda d: d.get("kind") in ("classical-history", "modern-history", "academic-study")
                         or d.get("tradition") == "academic",
}

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 200 * 1024 * 1024
INDEX_LOCK = threading.Lock()
CORPUS = load_corpus_dir(BASE_DIR / "corpus")
RETRIEVER = Retriever(CORPUS, use_embeddings=os.getenv("USE_EMBEDDINGS") == "1")


def _book_of(record_id: str) -> str:
    """Records are named <book id>-<number>, so the book id is everything before the last dash."""
    return record_id.rsplit("-", 1)[0]


def _read_manifest() -> list:
    return json.loads(MANIFEST.read_text(encoding="utf-8")) if MANIFEST.exists() else []


def _reload_library():
    global CORPUS, RETRIEVER
    CORPUS = load_corpus_dir(BASE_DIR / "corpus")
    RETRIEVER = Retriever(CORPUS, use_embeddings=os.getenv("USE_EMBEDDINGS") == "1")


@app.get("/")
def index():
    return render_template("index.html")


@app.get("/api/health")
def health():
    return jsonify(
        status="ok",
        documents=len(CORPUS),
        semantic_search=RETRIEVER.embedder is not None,
        synonym_terms=len(RETRIEVER.synonyms),
        llm_backend=backend_name(),
        query_rewrite=os.getenv("QUERY_REWRITE", "1") == "1",
    )


@app.get("/api/timeline")
def timeline():
    return jsonify(TIMELINE)


@app.get("/api/books")
def books():
    counts = Counter(_book_of(d["id"]) for d in CORPUS)
    out = []
    for e in _read_manifest():
        out.append({"id": e["id"], "title": e["title"], "author": e["author"], "lang": e["lang"],
                    "tradition": e["tradition"], "kind": e["kind"], "passages": counts.get(e["id"], 0)})
    return jsonify(out)


@app.get("/api/period_books")
def period_books():
    era = request.args.get("era", "")
    if era not in ERA_TERMS:
        return jsonify([])
    wanted = set()
    for term in ERA_TERMS[era]:
        wanted.update(tokenize(term))
    wanted = set(expand_tokens(list(wanted), RETRIEVER.synonyms))

    manifest = {e["id"]: e for e in _read_manifest()}
    counts = Counter()
    for rec, doc_tokens in zip(CORPUS, RETRIEVER.bm25.docs):
        if wanted.intersection(doc_tokens):
            counts[_book_of(rec["id"])] += 1

    result = []
    for bid, n in counts.items():
        entry = manifest.get(bid)
        if not entry:
            continue  # sample test data is not a book
        result.append({
            "id": bid, "title": entry["title"], "author": entry["author"],
            "count": n, "tagged": era in entry.get("periods", []),
        })
    result.sort(key=lambda b: (not b["tagged"], -b["count"]))
    return jsonify(result[:12])


def _slugify(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:40]


@app.post("/api/books")
def add_book():
    f = request.files.get("file")
    title = (request.form.get("title") or "").strip()
    author = (request.form.get("author") or "").strip()
    edition = (request.form.get("edition") or "").strip()
    lang = request.form.get("lang")
    tradition = request.form.get("tradition")
    kind = request.form.get("kind")
    era = request.form.get("era") or None
    rights = request.form.get("rights") == "yes"

    if not f or not f.filename:
        return jsonify(error="Choose a file."), 400
    ext = Path(f.filename).suffix.lower()
    if ext not in ALLOWED_UPLOAD:
        return jsonify(error="Allowed files: .pdf, .html, .htm, .txt, .md"), 400
    if not title or not author:
        return jsonify(error="Title and author are required."), 400
    if lang not in ("ar", "en") or tradition not in ("sunni", "shia", "shared", "academic") \
            or kind not in ingest.ALLOWED_KIND:
        return jsonify(error="Invalid language, tradition or type."), 400
    if not rights:
        return jsonify(error="Confirm that you have the right to use this file."), 400
    if era not in ERA_TERMS:
        era = None

    with INDEX_LOCK:
        entries = _read_manifest()
        previous_text = MANIFEST.read_text(encoding="utf-8") if MANIFEST.exists() else "[]"
        base = _slugify(title) or f"book-{uuid.uuid4().hex[:6]}"
        taken = {e["id"] for e in entries}
        bid, n = base, 2
        while bid in taken:
            bid, n = f"{base}-{n}", n + 1
        fname = secure_filename(f"{bid}{ext}")
        dest = SOURCES / fname
        f.save(dest)

        entry = {"id": bid, "file": fname, "title": title, "author": author,
                 "edition": edition or "as uploaded", "lang": lang, "tradition": tradition,
                 "kind": kind, "verified": False}
        if era:
            entry["periods"] = [era]
        entries.append(entry)
        MANIFEST.write_text(json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8")

        try:
            ingest.build()
        except BaseException as exc:  # SystemExit from ingest carries a readable message
            MANIFEST.write_text(previous_text, encoding="utf-8")
            if dest.exists():
                dest.unlink()
            message = str(exc) if str(exc) and not isinstance(exc, SystemExit) else "Indexing failed. Check the file."
            return jsonify(error=message), 400

        _reload_library()

    return jsonify(ok=True, id=bid, passages=len(CORPUS), documents=len(CORPUS))


@app.post("/api/ask")
def ask():
    data = request.get_json(silent=True) or {}
    question = (data.get("question") or "").strip()
    lang = data.get("lang")
    if lang not in ("ar", "en"):
        lang = None
    era = data.get("era") if data.get("era") in ERA_TERMS else None
    focus = (data.get("focus") or "").strip()[:MAX_FOCUS_CHARS]
    categories = [c for c in (data.get("categories") or []) if c in CATEGORY_TEST]

    if not question:
        return jsonify(error="Question is empty."), 400
    if len(question) > MAX_QUESTION_CHARS:
        return jsonify(error=f"Question is too long (max {MAX_QUESTION_CHARS} characters)."), 400
    if data.get("categories") is not None and not categories:
        return jsonify(answer="No book category is selected.", sources=[], mode="none", search_terms=[])

    search_terms = rewrite_query(question)
    extra = search_terms + (ERA_TERMS[era] if era else []) + ([focus] if focus else [])
    candidates = RETRIEVER.search(question, lang=lang, k=CANDIDATES, extra_terms=" ".join(extra))
    passages = [p for p in candidates if not categories or any(CATEGORY_TEST[c](p) for c in categories)][:RESULTS]
    if not passages:
        return jsonify(answer=NOT_FOUND, sources=[], mode="none", search_terms=search_terms)

    try:
        answer = generate_answer(question, passages)
    except LLMUnavailable as exc:
        app.logger.warning("%s", exc)
        return jsonify(answer="The local AI model is not running. Start Ollama and ask again. "
                              "The matching passages are listed below.",
                       sources=passages, mode="retrieval", search_terms=search_terms)
    except Exception:
        app.logger.exception("LLM call failed")
        return jsonify(answer="The AI model returned an error; check the terminal log. "
                              "Matching passages are listed below.",
                       sources=passages, mode="retrieval", search_terms=search_terms)

    if answer is None:
        return jsonify(answer="Generated answers are turned off (LLM_BACKEND=none). "
                              "Matching passages are listed below.",
                       sources=passages, mode="retrieval", search_terms=search_terms)
    return jsonify(answer=answer, sources=passages, mode="llm", search_terms=search_terms)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    app.run(host="127.0.0.1", port=5000, debug=True)
