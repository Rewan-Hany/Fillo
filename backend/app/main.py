import logging, os
from pathlib import Path
try:  # load <project>/.env so GEMINI_API_KEY, FILLO_ALLOW_LOCAL etc. work on Windows without extra flags
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parents[2] / ".env")
except ImportError:
    pass
from fastapi import FastAPI, Request, UploadFile, File, Form, HTTPException
from fastapi.exceptions import RequestValidationError
from pydantic import ConfigDict, field_validator, model_validator
import math
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from . import ai_fill, extraction, filler, llm
from .fuzzy import assess, model_info
from .matching import build_plan, fit_value, FIELDS

log = logging.getLogger("fillo")
app = FastAPI(title="Fillo")

@app.middleware("http")
async def json_500(request: Request, call_next):
    """Turn crashes into JSON 500s *inside* the CORS layer, so the browser sees the real error, not a fake CORS error."""
    try:
        return await call_next(request)
    except Exception:
        log.exception("Unhandled error on %s", request.url.path)
        return JSONResponse({"detail": "Internal server error - see backend console"}, status_code=500)

# Any localhost / 127.0.0.1 port (Next.js picks 3001+ when 3000 is busy). Add more via FILLO_CORS_ORIGINS="https://a.com,https://b.com".
EXTRA = [o.strip() for o in os.getenv("FILLO_CORS_ORIGINS", "").split(",") if o.strip()]
app.add_middleware(CORSMiddleware, allow_origins=EXTRA, allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$",
                   allow_methods=["GET", "POST", "OPTIONS"], allow_headers=["*"])  # added last = outermost layer

class _Req(BaseModel):
    """Lenient on harmless noise (null values, numbers, NaN), strict - with readable messages - on what really matters."""
    model_config = ConfigDict(extra="ignore")

    @model_validator(mode="before")
    @classmethod
    def _drop_nulls(cls, data):
        return {k: v for k, v in data.items() if v is not None} if isinstance(data, dict) else data

def _profile(v):
    if not isinstance(v, dict): raise ValueError("must be an object of field -> text")
    return {str(k): str(x).strip() for k, x in v.items() if x is not None and str(x).strip()}

def _conf(v):
    if not isinstance(v, dict): raise ValueError("must be an object of field -> number")
    out = {}
    for k, x in v.items():
        try: f = float(x)
        except (TypeError, ValueError): continue
        if math.isfinite(f): out[str(k)] = min(1.0, max(0.0, f))
    return out

def _url(v):
    v = str(v).strip()
    if not v: raise ValueError("Enter the URL of the form")
    return v if "://" in v else "https://" + v

class FieldSpec(BaseModel):
    model_config = ConfigDict(extra="allow")
    id: str
    label: str = ""
    type: str = "text"
    options: list[dict] = []

class AnalyzeReq(_Req):
    url: str
    fields: dict[str, str] = {}
    confidence: dict[str, float] = {}
    use_llm: bool = False
    doc_text: str = ""
    tone: str = "professional"
    language: str = "auto"
    _f = field_validator("fields", mode="before")(lambda cls, v: _profile(v))
    _c = field_validator("confidence", mode="before")(lambda cls, v: _conf(v))
    _u = field_validator("url", mode="before")(lambda cls, v: _url(v))

class RegenReq(_Req):
    field: FieldSpec
    row: dict
    fields: dict[str, str] = {}
    doc_text: str = ""
    tone: str = "professional"
    language: str = "auto"
    instruction: str = ""
    _f = field_validator("fields", mode="before")(lambda cls, v: _profile(v))

class FillReq(_Req):
    url: str
    approved: list[dict] = []
    confirm: bool = False
    _u = field_validator("url", mode="before")(lambda cls, v: _url(v))

@app.exception_handler(RequestValidationError)
async def bad_request_body(request: Request, exc: RequestValidationError):
    errs = [{"field": ".".join(str(x) for x in e["loc"][1:]) or "body", "message": e["msg"].replace("Value error, ", "")} for e in exc.errors()]
    msg = "; ".join(f"{e['field']}: {e['message']}" for e in errs)
    if any(e["field"] == "file" for e in errs): msg = "Please choose a file to upload (PDF, PNG, JPG or WEBP)."
    return JSONResponse({"detail": msg or "Invalid request", "errors": errs}, status_code=422)

@app.get("/api/config")
def config(): return {"llm_available": llm.enabled(), "features": ["extract", "analyze", "regenerate", "fill", "llm_health"], "version": "1.4", "llm_model": llm.model()}

@app.get("/api/llm/health")
def llm_health(): return llm.health()

@app.get("/api/fuzzy/model")
def fuzzy_model(): return model_info()

@app.post("/api/extract")
async def extract(file: UploadFile = File(...), use_llm: bool = Form(False)):
    data = await file.read(extraction.MAX_BYTES + 1)  # never buffer more than the limit
    try: text, ocr = extraction.extract_text(data, file.filename or "")
    except extraction.DocumentError as e: raise HTTPException(e.status, str(e))
    except Exception:
        log.exception("Unexpected error while extracting %s", file.filename)
        raise HTTPException(500, "Unexpected error while reading the document - see the backend console for details")
    p = extraction.parse_profile(text, 0.95 if ocr is None else max(ocr, 30) / 100)
    sources = {k: "document" for k in p["fields"]}
    ai_error = None
    if use_llm:
        try:
            for k, v in llm.extract_missing(text, [k for k in extraction.CORE if k not in p["fields"]]).items():
                p["fields"][k], p["confidence"][k], sources[k] = v, 0.6, "ai"
        except llm.LLMError as e: ai_error = str(e)
    val = {k: extraction.validate_field(k, p["fields"].get(k, "")) for k in set(extraction.CORE) | set(p["fields"])}
    score = round(100 * sum(1 for k in extraction.CORE if p["fields"].get(k)) / len(extraction.CORE), 1)
    return {**p, "sources": sources, "validation": val, "completeness_score": score, "ocr_confidence": ocr, "doc_text": text[:8000], "ai_error": ai_error,
            "warning": None if text.strip() else "No readable text was found in this document. Try a clearer scan or type your details manually."}

@app.post("/api/analyze")
def analyze(req: AnalyzeReq):
    try: fields = filler.analyze(req.url)
    except Exception as e: raise HTTPException(400, f"Could not analyze form: {e}")
    plan = build_plan(fields, req.fields, req.confidence)  # semantic matching + fuzzy first; Gemini only handles what is left
    ai = {"enabled": req.use_llm, "ok": True, "error": None, "answered": 0, "dropped": 0}
    if req.use_llm:
        if not llm.enabled(): ai.update(ok=False, error="Gemini is not configured (set GEMINI_API_KEY on the server)")
        else:
            try: ai.update(ai_fill.run(fields, plan, req.fields, req.doc_text, req.tone, req.language))
            except llm.LLMError as e: ai.update(ok=False, error=str(e))
    return {"fields": fields, "plan": plan, "ai_used": ai["answered"] > 0, "ai": ai}

@app.post("/api/regenerate")
def regenerate(req: RegenReq):
    if not llm.enabled(): raise HTTPException(400, "Gemini is not configured (set GEMINI_API_KEY on the server)")
    field = req.field.model_dump()
    if req.row.get("field_id") != field["id"]: raise HTTPException(400, "The row and field do not match - analyze the form again")
    row = {**req.row, "value": None, "status": "skip", "source": None}
    try: stats = ai_fill.run([field], [row], req.fields, req.doc_text, req.tone, req.language, req.instruction, req.row.get("value") or "")
    except llm.LLMError as e:  # upstream failure: report Gemini's real error, never a fake success
        log.warning("regenerate failed: %s", e)
        return JSONResponse({"detail": str(e), "upstream_status": e.status, "model": llm.model()}, status_code=502)
    if row["value"] is None and req.row.get("value"):  # keep the user's current answer instead of silently wiping it
        return {"row": req.row, "changed": False, "message": row["reason"], **stats}
    return {"row": row, "changed": True, "message": None, **stats}

@app.post("/api/fill")
def fill(req: FillReq):
    if not req.confirm: raise HTTPException(400, "Explicit confirmation required")
    try: return filler.fill(req.url, [a for a in req.approved if a.get("value")])
    except Exception as e: raise HTTPException(400, str(e))
