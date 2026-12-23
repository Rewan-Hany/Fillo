# FILLO

**Upload a CV. Review what it read. Fillo fills the form — it never submits it.**

Filling an online application by hand is the same twenty fields every time. FILLO reads a CV or a scan, shows you exactly what it extracted so you can correct it, matches those values to the fields on a real form, and fills them in a browser. You approve the mapping before anything is typed, and FILLO stops before the submit button.

## What it does

- **Reads PDFs, images and scans** — text extraction where there is a text layer, OCR where there is not.
- **Shows its work** — every field is previewed with a confidence tier, so a low-confidence match is reviewed by you instead of guessed.
- **Handles conflicting documents** — upload several CVs, choose between disagreeing values, type a correction, or explicitly leave a field blank.
- **Never submits** — the last action is always yours.
- **Keeps your data on your machine** — the extraction server works in memory, and the optional saved profile is encrypted in your browser with AES-GCM and a PBKDF2-derived key. No recovery, no sync, no server copy.
- **Matches a CV to a job ad** *(optional)* — paste a public vacancy link and it reads the skills asked for and compares them with your CV.

## How it works

| Module | Job |
| --- | --- |
| `extraction.py` | Text from PDFs, OCR for scans and images |
| `app/neural.py` | Frozen multilingual MiniLM encoder on CPU — form labels and dictionary aliases only, inference local |
| `matching.py` | SciPy linear sum assignment to maximise total similarity, with abstention and explicit alternatives |
| `fuzzy.py` | Mamdani fuzzy system classifying each field as auto, review or skip |
| `llm.py` / `ai_fill.py` | Optional Gemini answers, validated and always reviewed by you |
| `filler.py` | Playwright fills the supported fields — and stops |

## Stack

Python · FastAPI · Playwright / Chromium · scikit-fuzzy · SciPy · sentence-transformers · Next.js · Tailwind CSS · SQLite

## Run it

```bash
cp .env.example .env
cd backend
pip install -r requirements.txt
python -m app.neural          # download the local encoder once
playwright install chromium
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

```bash
# second terminal
cd frontend
npm install
npm run dev                   # http://localhost:3000
```

Use `localhost` or HTTPS: the encrypted profile is stored in browser local storage and needs a secure context.

## Tests

`pytest` from `backend`. Two browser-level checks run against the live app: `python -m tests.profile_browser` (saved profile, synthetic PDFs) and `python -m tests.dashboard_browser` (dashboard and activity history), both with Playwright Chromium installed.

## Team and credits

Team project for Computational Intelligence (AI312) at Innovation University, Faculty of Computers and Information Technology.

Original repository: [merhanmedhat2006-max/fillo](https://github.com/merhanmedhat2006-max/fillo). This is a fork, kept so the project sits on my profile with its history intact.

## License

No license file yet. The code is published for viewing; copyright belongs to the team. If you want to reuse it, ask first.
