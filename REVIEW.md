# Review - v0.2 (free setup)

## Changes from v0.1
- The default answer model is now Ollama, a free local model server. No API key or payment is needed.
- Anthropic is an optional backend, not required. `LLM_BACKEND=none` disables generated answers.
- If the model is not running, the app still works: it shows passages and says the model is unavailable.
- Dependencies reduced to `flask` and `python-dotenv` (plus optional packages).
- New unit tests for the backend selection and the fallback when Ollama is unreachable.

## What was verified and what was not
- Verified in the build environment: retrieval, normalization, corpus loading and backend selection (unit tests).
- Not verified: the Ollama model itself, the Flask routes, and the Chrome page. These need to run on your machine.

## Strengths
- Zero cost and no external account. Everything runs on your PC.
- Retrieval works without any model, so the app is useful even with Ollama off.
- Answers are restricted to the retrieved passages and show citations.

## Risks and problems, ranked
1. **Sample corpus is not a real source.** Still the top priority before any real use.
2. **Local model quality in Arabic is unknown.** Qwen2.5 handles Arabic, but smaller local models are weaker than paid cloud models. Test Arabic answers carefully and compare the 7B and 3B models.
3. **Speed depends on the PC.** On a laptop without a good GPU, a 7B model can take a minute per answer. The 3B model is the fallback.
4. **Retrieval is still keyword-based by default.** Arabic stemming and cross-language matching are weak. Enable `USE_EMBEDDINGS=1` (free, about 2 GB) to test semantic search.
5. **The model can still ignore the "answer only from passages" rule.** Check citations against the passages on every test.
6. **Debug mode is on.** Turn it off before any public deployment.
7. **No evaluation set yet.** Build about 50 questions with the expected passage ids and measure the results.
8. **Religious and historical content needs scholarly review** before publication.

## Suggested next steps
1. Run the checklist in COMMANDS.md section 9 and send me any error text or screenshot.
2. Compare the 7B and 3B answers on the same 10 Arabic questions.
3. Replace the sample corpus with a small verified set.

## v0.3 - library ingestion
- New `ingest.py` builds a searchable library from your own .txt, .md and .pdf files, using a manifest with author, edition, language, tradition and kind for each book.
- The app loads every corpus file in `corpus/`, so the library and the sample data can coexist.
- Source cards now show author and type.
- Risks: PDF text extraction can garble Arabic (check a few passages after ingestion); scanned PDFs need OCR first; keyword search gets weaker as the library grows, so enable `USE_EMBEDDINGS=1` for large libraries; the `verified` flag must be set by a person who has checked the text.
