# Islamic History Explorer - commands (100% free setup)

Everything here is free: Python, PyCharm Community, Chrome, Ollama (local AI model), and the open-source packages. No account, no API key, no payment.

## 1. Requirements
- Python 3.10 or newer (`python --version` or `python3 --version`)
- Google Chrome
- PyCharm Community Edition (free) or Professional
- Ollama (free): https://ollama.com/download
- Disk space: about 5 GB for the default model. RAM: 8 GB works with the small model, 16 GB is comfortable.

## 2. Open the project in PyCharm
File > Open > select the `islam-history-app` folder.

## 3. Create and activate a virtual environment

Windows (PyCharm terminal or PowerShell):
```
python -m venv .venv
.venv\Scripts\activate
```

macOS / Linux:
```
python3 -m venv .venv
source .venv/bin/activate
```

PyCharm tip: File > Settings > Project > Python Interpreter > Add Interpreter > Add Local > Existing, then choose `.venv\Scripts\python.exe` (Windows) or `.venv/bin/python` (macOS/Linux).

## 4. Install the dependencies
```
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

## 5. Install the free local AI model (Ollama)
1. Download and install Ollama from https://ollama.com/download and open it once. It runs in the background afterwards.
2. In the terminal, download the model (about 4.7 GB, one time):
```
ollama pull qwen2.5:7b
```
If your PC has only 8 GB RAM or the answers are very slow, use the smaller model instead, and set `OLLAMA_MODEL=qwen2.5:3b` in `.env`:
```
ollama pull qwen2.5:3b
```
3. Check that Ollama is running: open http://127.0.0.1:11434 in Chrome. It should say "Ollama is running".

Skip step 5 if you want passages only: set `LLM_BACKEND=none` in `.env`.

## 6. Run the unit tests
```
python -m unittest discover -s tests -v
```
All tests should print `OK`.

## 7. Configure (optional)
Windows: `copy .env.example .env`
macOS / Linux: `cp .env.example .env`

The defaults in `.env.example` are already the free setup, so you can skip this step.

## 8. Run the application
```
python app.py
```
Or press the green Run button in PyCharm with `app.py` selected. Leave it running.
The server runs at http://127.0.0.1:5000

## 9. Test it in Chrome
1. http://127.0.0.1:5000/api/health should show `"status": "ok"`, `"documents": 11`, and `"llm_backend": "ollama"`.
2. http://127.0.0.1:5000 is the app. Try:
   - English: `Who was the second caliph?`
   - English: `What was the Hijra?`
   - Arabic: `ما هي الهجرة النبوية؟`
   - Arabic: `من هو ثاني الخلفاء؟`
   - Out of scope: `What is the capital of France?` (should say no answer was found)
3. Language filter: choose "English" and ask an Arabic question. It should find nothing.
4. Ollama off test: quit Ollama, ask a question. The page should show the passages and a message that the model is not running. Start Ollama again afterwards.

## 10. Stop the application
Click in the terminal and press `Ctrl+C`.

## 11. Troubleshooting
- `ModuleNotFoundError`: the virtual environment is not active or not selected in PyCharm. Repeat steps 3 and 4.
- Answers are very slow: use `qwen2.5:3b`, close other programs, or set `LLM_BACKEND=none`.
- "The local AI model is not running": open Ollama, then check http://127.0.0.1:11434.
- Port 5000 in use: change `port=5000` in `app.py` to `5001`, then open http://127.0.0.1:5001.
- Start over: delete the `.venv` folder and repeat step 3.

## 12. Add your own books (learning from sources)

The app does not train the AI model. It searches the books you add and gives the model the matching passages for each answer. Adding books therefore needs no GPU and no training.

1. Only add books you are allowed to use (you own them, they are public domain, or the license permits it).
2. Install PDF support if your books are PDFs:
```
python -m pip install pypdf
```
3. Put the files in `data/sources/` (see `data/sources/README.txt`).
4. Copy the manifest and describe each file:
   Windows: `copy data\sources\manifest.example.json data\sources\manifest.json`
   macOS / Linux: `cp data/sources/manifest.example.json data/sources/manifest.json`
   Then edit `manifest.json`: one entry per file, with title, author, edition, language, tradition and kind.
5. Build the library:
```
python ingest.py
```
6. Restart the app (`python app.py`) and check http://127.0.0.1:5000/api/health. The `documents` number should match the count printed by `ingest.py`.
7. Test with a question you know the answer to from the book. Check the source cards: they show the author, edition and tradition.

Once the library is built, you can delete `corpus/sample_corpus.jsonl`, which is only test data.
