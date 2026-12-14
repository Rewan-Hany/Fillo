# Fillo — Your Info. Every Form. Filled Smarter.

Upload a CV/PDF/scan → review extracted data → paste a form URL → preview AI mappings with confidence → approve → Fillo fills (never submits).

## Run

```bash
cp .env.example .env
cd backend
pip install -r requirements.txt
python -m app.neural
python -X utf8 demo_ci.py
playwright install chromium
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In another terminal:

```bash
cd frontend
npm install
npm run dev
```

## Multi-document review and saved profile

Select multiple PDFs or images at once, or add more from Review. Each document goes to the extraction API separately. Choose between conflicting values, type a correction or explicitly leave a field blank. Suggestions favor format checks and agreement across sources. They do not establish which document is newer. A bad upload does not discard the others.

Choose **Save selected fields for next time**, select the fields, enter a passphrase twice and click **Encrypt and save**. Open the same site in the same browser profile to unlock, edit, replace or delete the saved profile. You can unlock without uploading anything. A new save replaces the previous selection.

The browser stores one AES-GCM encrypted profile with a PBKDF2-derived key in local storage. Use localhost or HTTPS. Files, raw text and passphrases are not stored in the vault. There is no recovery or sync. Site data deletion removes the profile. Use a trusted device and close the tab or clear the session after use. Optional Gemini extraction can receive each document. Later form analysis uses the reviewed values in place of raw source text.

Run `python -m tests.profile_browser` from backend with the frontend running on localhost port 3000 and Playwright Chromium installed. The test uses synthetic PDFs and an in-process API.

## How it works

- `extraction.py`: Extracts text from PDFs and uses OCR for scanned documents and images.
- `app/neural.py` runs a frozen [multilingual MiniLM encoder](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2) on the CPU. Download it once with the command above. Only form labels and dictionary aliases enter the encoder. Inference is local. If unavailable or disabled with `FILLO_EMBEDDINGS=0`, the preview reports text-only matching.
- `matching.py` uses SciPy linear sum assignment to maximize total eligible similarity, with abstention, explicit alternatives and confirmation handling. See [Arabic walkthrough](CI_AR.md).
- `llm.py` and `ai_fill.py`: Optional Gemini-powered answers with validation and user review.
- `fuzzy.py`: Uses a Mamdani fuzzy system to classify field certainty as auto, review, or skip.
- `filler.py`: Uses Playwright to fill supported form fields. Fillo never submits forms automatically.

## Privacy and limitations

The extraction server processes files in memory. AI is optional. Never upload API keys or secrets to GitHub. Login-protected pages, CAPTCHAs, and some dynamic forms may not be supported.

## Documents and applications

During review, mark the CVs and select **Keep** under **My documents** to save encrypted originals and extracted data in IndexedDB. This library is separate from the saved profile. On the same browser and site, unlock and choose **Use document** to skip uploading and extraction. Download or remove individual copies while unlocked. Clearing site data removes local copies. Keep your own backups and passphrase.

Choose **Job** or **Internship** in **Match & form**. Paste a public HTTPS link to one vacancy and click **Get skills & match**. The Next.js /listing endpoint reads static HTML and JobPosting data without sending CV information. It uses a skills vocabulary and section headings. Check for omissions and optional requirements. If a site requires login, blocks access or renders content only with JavaScript, enter the skills directly, separated by commas or line breaks. The percentage measures exact mentions of distinct skills in the selected CV's first 8,000 extracted characters or relevant reviewed fields when no CV is selected. It cannot predict hiring outcomes.

Each fill with at least one successful field counts once. CVs marked in those reviews are counted by distinct file content. Only manually confirmed submissions count toward jobs and internships. Activity history is visible without unlocking, including titles, dates, file fingerprints, counts and skill scores. Clear it separately from documents. Nothing is submitted automatically.

With the API and site running, set FILLO_TEST_WEB to the frontend URL and run `python -m tests.dashboard_browser` from backend. The test uses a synthetic CV and stubs form analysis and filling.

## Troubleshooting

- Restart the backend after changing its configuration.
- Check request validation details if an API returns `422`.
- For upload errors, check file type, size, and whether the file is corrupted.
- If `/api/regenerate` returns `502`, check the backend logs, `GEMINI_API_KEY`, the configured Gemini model, and the Gemini connection test.

## Tests

Run `pytest` from the backend directory.

The CVs and Documents tabs support viewing and downloading saved originals. Certificates are stored locally without extraction and are excluded from form answers. Enable the save-link checkbox for each form you want to reopen from Forms. Full saved URLs are visible in local activity, so avoid storing private links. Earlier entries without URLs show history only.
