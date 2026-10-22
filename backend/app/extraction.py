import io, re
from pathlib import Path
from .matching import match_field

ALLOWED = {".pdf", ".png", ".jpg", ".jpeg", ".webp"}
MAX_BYTES = 10 * 1024 * 1024
MAGIC = {".pdf": b"%PDF", ".png": b"\x89PNG\r\n\x1a\n", ".jpg": b"\xff\xd8\xff", ".jpeg": b"\xff\xd8\xff", ".webp": b"RIFF"}
_reader = None

class DocumentError(ValueError):
    """A problem with the uploaded document that the user can understand/fix. `status` is the HTTP code to use."""
    def __init__(self, message: str, status: int = 400):
        super().__init__(message); self.status = status

def validate_document(name: str, data: bytes) -> tuple[bool, str]:
    if Path(name).suffix.lower() not in ALLOWED: return False, "Unsupported file type (PDF, PNG, JPG, WEBP)"
    if not data: return False, "The uploaded file is empty"
    if len(data) > MAX_BYTES: return False, "File exceeds 10 MB"
    return True, "Document is valid"

def _ocr_image(img):
    """EasyOCR (ar+en). Returns (text, avg confidence %)."""
    global _reader
    try:
        import easyocr, numpy as np
    except ImportError:
        raise DocumentError("OCR engine (EasyOCR) is not installed on the server, so scanned files and images cannot be read. "
                            "Run: pip install easyocr. PDFs with selectable text still work.", 503)
    _reader = _reader or easyocr.Reader(["ar", "en"], gpu=False)
    res = _reader.readtext(np.array(img.convert("RGB")))
    conf = sum(float(r[2]) for r in res) / len(res) * 100 if res else 0.0
    return "\n".join(r[1] for r in res), round(conf, 2)

def extract_text(data: bytes, filename: str) -> tuple[str, float | None]:
    """Returns (text, OCR confidence % or None for direct PDF text). In memory only. Raises DocumentError."""
    ext = Path(Path((filename or "").strip()).name).suffix.lower()
    if not data: raise DocumentError("The uploaded file is empty.")
    if len(data) > MAX_BYTES: raise DocumentError("The file is larger than 10 MB.", 413)
    if ext not in ALLOWED: raise DocumentError(f"Unsupported file type '{ext or 'none'}'. Upload a PDF, PNG, JPG or WEBP.", 415)
    if not data.startswith(MAGIC[ext]) or (ext == ".webp" and data[8:12] != b"WEBP"):
        raise DocumentError(f"The file content is not a valid {ext[1:].upper()} - its extension and content do not match.")
    from PIL import Image
    if ext == ".pdf":
        import pymupdf
        try: doc = pymupdf.open(stream=data, filetype="pdf")
        except Exception: raise DocumentError("Could not read this PDF - it may be corrupted.")
        try:
            if doc.needs_pass: raise DocumentError("This PDF is password protected. Remove the password and upload it again.")
            pages = [p.get_text("text") for p in doc]
            if any(t.strip() for t in pages): return "\n".join(pages), None
            outs = [_ocr_image(Image.open(io.BytesIO(p.get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False).tobytes("png")))) for p in doc]
            return "\n".join(t for t, _ in outs), round(sum(c for _, c in outs) / max(len(outs), 1), 2)
        finally: doc.close()
    try:
        img = Image.open(io.BytesIO(data)); img.load()
    except Exception:
        raise DocumentError("Could not read this image - it may be corrupted.")
    return _ocr_image(img)

def validate_field(key: str, value: str) -> dict:
    if not value: return {"status": "Missing", "valid": False, "reasons": ["Not found in document"]}
    if key == "email" and not re.fullmatch(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", value, re.I):
        return {"status": "Invalid", "valid": False, "reasons": ["Email format is invalid"]}
    if key == "phone" and not 8 <= len(re.sub(r"\D", "", value)) <= 15:
        return {"status": "Invalid", "valid": False, "reasons": ["Phone length is unexpected"]}
    if key == "full_name" and len(value.split()) < 2:
        return {"status": "Needs review", "valid": False, "reasons": ["Name may be incomplete"]}
    return {"status": "Valid format", "valid": True, "reasons": []}

CORE = ["full_name", "email", "phone", "address", "city", "country", "date_of_birth"]

def parse_profile(text: str, base: float = 0.9) -> dict:
    fields, conf, conflicts = {}, {}, {}
    def put(k, v, c):
        v = v.strip()
        if v and k not in fields: fields[k], conf[k] = v, round(c * base, 2)
        elif v and fields.get(k) != v: conflicts.setdefault(k, [fields[k]]).append(v)
    lines = text.splitlines()
    for line in lines:
        m = re.match(r"\s*([^:：]{2,30})[:：]\s*(.+)", line)
        if m:
            k, s = match_field(m.group(1))
            if k and s >= 0.8: put(k, m.group(2), 0.9)
    for e in re.findall(r"[\w.+-]+@[\w-]+\.[\w.]+", text): put("email", e, 0.97)
    for p in re.findall(r"\+?\d[\d\s\-().]{7,}\d", text):
        if len(re.sub(r"\D", "", p)) >= 9 and not re.search(r"\d{4}-\d\d-\d\d", p): put("phone", p, 0.85)
    for u in re.findall(r"(?:https?://)?(?:www\.)?linkedin\.com/in/[\w-]+", text): put("linkedin", u, 0.95)
    if "full_name" not in fields:
        first = next((l.strip() for l in lines if l.strip()), "")
        if first and not re.search(r"[\d@:]", first) and len(first.split()) <= 5: put("full_name", first, 0.6)
    for i, l in enumerate(lines):
        h = l.strip()
        if h and ":" not in h and "：" not in h:
            k, s = match_field(h)
            if k in ("education", "experience", "skills", "summary") and s >= 0.9 and k not in fields:
                blk = []
                for nxt in lines[i + 1:]:
                    n = nxt.strip()
                    if not n or (":" not in n and match_field(n)[1] >= 0.9 and match_field(n)[0] in ("education","experience","skills","summary")): break
                    blk.append(nxt.strip())
                put(k, "; ".join(blk), 0.75)
    if "full_name" in fields and "first_name" not in fields:
        parts = fields["full_name"].split()
        if len(parts) >= 2:
            fields["first_name"], fields["last_name"] = parts[0], " ".join(parts[1:])
            conf["first_name"] = conf["last_name"] = round(conf["full_name"] * 0.9, 2)
    return {"fields": fields, "confidence": conf, "conflicts": conflicts}
