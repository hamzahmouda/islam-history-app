"""Flask entry point: page, timeline, period books, book upload and the question endpoint."""
import json
import logging
import re
from functools import lru_cache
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
from rag import Retriever, expand_tokens, load_corpus_dir, normalize, tokenize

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
LIBRARY_VERSION = 0

PEOPLE = {p["id"]: p for p in json.loads((BASE_DIR / "config" / "people.json").read_text(encoding="utf-8"))["people"]}


def _var_pattern(variants):
    pats = sorted({normalize(v) for v in variants}, key=len, reverse=True)
    return re.compile(r"(?<!\w)(?:" + "|".join(re.escape(x) for x in pats) + r")(?!\w)")


PERSON_RE = {pid: _var_pattern(p["variants"]) for pid, p in PEOPLE.items()}
SPEAK_RE = re.compile(r"قال|said|says|told|narrated")
_norm_cache = {"version": -1, "texts": []}


def _norm_texts():
    if _norm_cache["version"] != LIBRARY_VERSION:
        _norm_cache["texts"] = [normalize(d["title"] + " " + d["text"]) for d in CORPUS]
        _norm_cache["version"] = LIBRARY_VERSION
    return _norm_cache["texts"]


def _detect_person(question: str):
    q = normalize(question)
    best = None
    for pid, rx in PERSON_RE.items():
        m = rx.search(q)
        if m and (best is None or len(m.group(0)) > best[1]):
            best = (pid, len(m.group(0)))
    return best[0] if best else None


def person_report(pid: str) -> dict:
    """Counts every mention of the person in the books of the library, and lists the passages
    where the person is quoted or narrated (a saying word within 80 characters)."""
    person = PEOPLE[pid]
    rx = PERSON_RE[pid]
    manifest = {e["id"]: e for e in _read_manifest()}
    per_book = {}
    hits = []
    total = sayings_total = 0
    for rec, txt in zip(CORPUS, _norm_texts()):
        bid = _book_of(rec["id"])
        if bid not in manifest:
            continue  # sample test data is not a book
        ms = list(rx.finditer(txt))
        if not ms:
            continue
        s = sum(1 for m in ms if SPEAK_RE.search(txt, max(0, m.start() - 80), m.end() + 80))
        n = len(ms)
        total += n
        sayings_total += s
        acc = per_book.setdefault(bid, [0, 0])
        acc[0] += n
        acc[1] += s
        hits.append({"id": rec["id"], "book": manifest[bid]["title"], "count": n, "sayings": s,
                     "snippet": rec["text"][:300]})
    books = [{"id": b, "title": manifest[b]["title"], "mentions": v[0], "sayings": v[1]}
             for b, v in per_book.items()]
    books.sort(key=lambda x: -x["mentions"])
    hits.sort(key=lambda h: (-h["sayings"], -h["count"]))
    return {"name": person["name"], "total": total, "sayings": sayings_total,
            "books": books, "top": hits[:8]}


def _book_of(record_id: str) -> str:
    """Records are named <book id>-<number>, so the book id is everything before the last dash."""
    return record_id.rsplit("-", 1)[0]


def _read_manifest() -> list:
    return json.loads(MANIFEST.read_text(encoding="utf-8")) if MANIFEST.exists() else []


def _reload_library():
    global CORPUS, RETRIEVER, LIBRARY_VERSION
    LIBRARY_VERSION += 1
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


MAPS_DIR = BASE_DIR / "data" / "maps"
_SNAP_RE = re.compile(r"^world_(bc)?(\d+)\.geojson$", re.IGNORECASE)


def _snapshots() -> dict:
    """Map files named world_<year>.geojson or world_bc<year>.geojson (historical-basemaps naming)."""
    snaps = {}
    if MAPS_DIR.exists():
        for p in MAPS_DIR.iterdir():
            m = _SNAP_RE.match(p.name)
            if m:
                y = int(m.group(2))
                snaps[-y if m.group(1) else y] = p
    return dict(sorted(snaps.items()))


@lru_cache(maxsize=8)
def _load_geojson(path_str: str) -> dict:
    return json.loads(Path(path_str).read_text(encoding="utf-8"))


@app.get("/api/map")
def map_snapshot():
    year = request.args.get("year", type=int) or 661
    snaps = _snapshots()
    if not snaps:
        return jsonify(available=False)
    earlier = [y for y in snaps if y <= year]
    key = max(earlier) if earlier else min(snaps)
    return jsonify(available=True, snapshot_year=key, geojson=_load_geojson(str(snaps[key])))


@app.get("/api/empires")
def empires():
    return jsonify(json.loads((BASE_DIR / "config" / "empires.json").read_text(encoding="utf-8")))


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


def _ask_core():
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




@app.post("/api/ask")
def ask():
    body = request.get_json(silent=True) or {}
    pid = _detect_person(body.get("question") or "")
    result = _ask_core()
    response, status = (result if isinstance(result, tuple) else (result, None))
    data = response.get_json()
    data["person"] = person_report(pid) if pid else None
    return (jsonify(data), status) if status else jsonify(data)


CALIPHS = json.loads((BASE_DIR / "config" / "caliphs.json").read_text(encoding="utf-8"))["caliphs"]
CALIPH_BY_KEY = {c["key"]: c for c in CALIPHS}


def _evidence(variants) -> dict:
    """Mentions of a caliph in the library books, with the passages that mention him most."""
    rx = _var_pattern(variants)
    manifest = {e["id"]: e for e in _read_manifest()}
    per_book, hits, total = {}, [], 0
    for rec, txt in zip(CORPUS, _norm_texts()):
        bid = _book_of(rec["id"])
        if bid not in manifest:
            continue
        n = len(rx.findall(txt))
        if not n:
            continue
        total += n
        per_book[bid] = per_book.get(bid, 0) + n
        hits.append({"id": rec["id"], "book": manifest[bid]["title"], "count": n, "snippet": rec["text"][:260]})
    books = [{"title": manifest[b]["title"], "mentions": c}
             for b, c in sorted(per_book.items(), key=lambda x: -x[1])]
    hits.sort(key=lambda h: -h["count"])
    return {"total": total, "books": books, "top": hits[:5]}


@app.get("/api/caliphs")
def caliph_list():
    return jsonify([{k: c[k] for k in ("key", "dynasty", "dynasty_name", "name", "reign_text")} for c in CALIPHS])


@app.get("/api/caliph")
def caliph_profile():
    c = CALIPH_BY_KEY.get(request.args.get("key", ""))
    if not c:
        return jsonify(error="Unknown caliph"), 404
    profile = dict(c)
    profile["evidence"] = _evidence(c["variants"])
    return jsonify(profile)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    app.run(host="127.0.0.1", port=5000, debug=True)
