# Fillo — Your Info. Every Form. Filled Smarter.

Upload a CV/PDF/scan → review extracted data → paste a form URL → preview AI mappings with confidence → approve → Fillo fills (never submits).

## Run

```bash
cp .env.example .env
cd backend
pip install -r requirements.txt
playwright install chromium
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In another terminal:

```bash
cd frontend
npm install
npm run dev
```

## How it works

- `extraction.py`: Extracts text from PDFs and uses OCR for scanned documents and images.
- `matching.py`: Matches form fields to extracted data using synonyms, fuzzy matching, and optional embeddings.
- `llm.py` and `ai_fill.py`: Optional Gemini-powered answers with validation and user review.
- `fuzzy.py`: Uses a Mamdani fuzzy system to classify field certainty as auto, review, or skip.
- `filler.py`: Uses Playwright to fill supported form fields. Fillo never submits forms automatically.

## Privacy and limitations

Files are processed in memory and are not stored. AI is optional. Never upload API keys or secrets to GitHub. Login-protected pages, CAPTCHAs, and some dynamic forms may not be supported.

## Troubleshooting

- Restart the backend after changing its configuration.
- Check request validation details if an API returns `422`.
- For upload errors, check file type, size, and whether the file is corrupted.
- If `/api/regenerate` returns `502`, check the backend logs, `GEMINI_API_KEY`, the configured Gemini model, and the Gemini connection test.

## Tests

Run `pytest` from the backend directory.