import io, pymupdf, pytest
from fastapi.testclient import TestClient
from app.main import app
from app.filler import validate_url

c = TestClient(app, raise_server_exceptions=False)
def pdf():
    d = pymupdf.open(); d.new_page().insert_text((60, 70), "Sara Ali\nEmail: sara@example.com\nPhone: 01012345678\nCity: Cairo\n"); return d.tobytes()

@pytest.mark.parametrize("origin", ["http://localhost:3000", "http://localhost:3001", "http://127.0.0.1:3001", "http://localhost:5173"])
def test_cors_allows_local_frontends(origin):
    for path in ("/api/config", "/api/fuzzy/model"):
        r = c.get(path, headers={"Origin": origin}); assert r.status_code == 200 and r.headers["access-control-allow-origin"] == origin
    r = c.options("/api/extract", headers={"Origin": origin, "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "content-type"})
    assert r.status_code == 200 and r.headers["access-control-allow-origin"] == origin

def test_cors_rejects_foreign_origin():
    assert "access-control-allow-origin" not in c.get("/api/config", headers={"Origin": "https://evil.example"}).headers

def test_extract_works_and_errors_keep_cors():
    h = {"Origin": "http://localhost:3001"}
    r = c.post("/api/extract", files={"file": ("cv.pdf", pdf())}, headers=h); j = r.json()
    assert r.status_code == 200 and j["fields"]["email"] == "sara@example.com" and r.headers["access-control-allow-origin"] == h["Origin"]
    r = c.post("/api/extract", files={"file": ("x.exe", b"zz")}, headers=h)
    assert r.status_code == 415 and r.headers["access-control-allow-origin"] == h["Origin"]

def test_crash_returns_json_500_with_cors(monkeypatch):
    monkeypatch.setattr("app.extraction.parse_profile", lambda *a: 1 / 0)  # parsing crash is not caught by the endpoint
    r = c.post("/api/extract", files={"file": ("cv.pdf", pdf())}, headers={"Origin": "http://localhost:3001"})
    assert r.status_code == 500 and r.json()["detail"] and r.headers["access-control-allow-origin"] == "http://localhost:3001"

def test_allow_local_flag(monkeypatch):
    monkeypatch.delenv("FILLO_ALLOW_LOCAL", raising=False)
    with pytest.raises(ValueError): validate_url("http://localhost:3000/form")
    monkeypatch.setenv("FILLO_ALLOW_LOCAL", "1"); validate_url("http://localhost:3000/form"); validate_url("http://127.0.0.1/x")
    for bad in ("http://10.0.0.5/", "http://169.254.169.254/", "ftp://localhost/"):
        with pytest.raises(ValueError): validate_url(bad)

# ---------------- 404 / 422 / 400 regressions ----------------
def test_all_routes_registered_and_config_advertises_them():
    paths = set(c.get("/openapi.json").json()["paths"])
    assert {"/api/config", "/api/fuzzy/model", "/api/extract", "/api/analyze", "/api/regenerate", "/api/fill"} <= paths
    assert "regenerate" in c.get("/api/config").json()["features"]

GOOD = {"url": "http://127.0.0.1:1/x", "fields": {"email": "a@b.co"}, "confidence": {"email": .9}}
@pytest.mark.parametrize("patch", [{"fields": {"email": None, "phone": 123}}, {"confidence": {"email": None, "x": "abc", "y": float("nan") if False else None}},
                                   {"doc_text": None}, {"use_llm": "true"}, {"tone": "weird"}, {"extra_unknown": 1}, {"fields": None}])
def test_analyze_tolerates_harmless_payload_noise(patch):
    assert c.post("/api/analyze", json={**GOOD, **patch}).status_code != 422   # reaches URL validation (400) instead of failing the schema

def test_analyze_nan_confidence_from_json_is_ignored():
    r = c.post("/api/analyze", content='{"url":"http://127.0.0.1:1/x","fields":{},"confidence":{"a":NaN}}', headers={"Content-Type": "application/json"})
    assert r.status_code != 422

def test_analyze_missing_url_gives_readable_422():
    r = c.post("/api/analyze", json={"fields": {}}, headers={"Origin": "http://localhost:3001"})
    assert r.status_code == 422 and isinstance(r.json()["detail"], str) and "url" in r.json()["detail"] and r.json()["errors"][0]["field"] == "url"
    assert r.headers["access-control-allow-origin"] == "http://localhost:3001"
    assert c.post("/api/analyze", json={"url": "   ", "fields": {}}).json()["detail"].startswith("url: Enter the URL")

def test_url_without_scheme_gets_https():
    from app.main import AnalyzeReq
    assert AnalyzeReq(url="example.com/apply", fields={}).url == "https://example.com/apply"

@pytest.mark.parametrize("name,data,status,word", [
    ("a.txt", b"hello", 415, "Unsupported"), ("a.pdf", b"", 400, "empty"), ("a.png", b"notapng", 400, "do not match"),
    ("a.pdf", b"%PDF-1.4 broken", 400, "corrupted"), ("a.png", b"\x89PNG\r\n\x1a\nxxxx", 400, "corrupted"),
    ("a.jpg", b"%PDF-1.4", 400, "do not match"), ("big.pdf", b"%PDF" + b"0" * (10 * 1024 * 1024), 413, "10 MB")])
def test_extract_invalid_files_get_specific_clean_errors(name, data, status, word):
    r = c.post("/api/extract", files={"file": (name, data)})
    assert r.status_code == status and word in r.json()["detail"] and "BytesIO" not in r.json()["detail"] and "0x" not in r.json()["detail"]

def test_extract_without_file_is_readable_422():
    r = c.post("/api/extract"); assert r.status_code == 422 and "choose a file" in r.json()["detail"]

def test_extract_ocr_missing_is_503_not_400(monkeypatch):
    import sys; monkeypatch.setitem(sys.modules, "easyocr", None)
    png = b"\x89PNG\r\n\x1a\n" + __import__("base64").b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")[8:]
    r = c.post("/api/extract", files={"file": ("a.png", png)})
    assert r.status_code == 503 and "pip install easyocr" in r.json()["detail"]

def test_extract_unexpected_crash_is_500_not_400(monkeypatch):
    monkeypatch.setattr("app.extraction.extract_text", lambda *a: 1 / 0)
    r = c.post("/api/extract", files={"file": ("cv.pdf", pdf())}); assert r.status_code == 500 and "backend console" in r.json()["detail"]

def test_extract_pdf_without_text_warns():
    import pymupdf
    d = pymupdf.open(); d.new_page(); 
    import app.extraction as ex
    ex_text = ex.extract_text  # blank page -> no text -> OCR path; simulate OCR returning nothing
    import pytest as _p; mp = _p.MonkeyPatch(); mp.setattr(ex, "_ocr_image", lambda img: ("", 0.0))
    try: r = c.post("/api/extract", files={"file": ("blank.pdf", d.tobytes())})
    finally: mp.undo()
    assert r.status_code == 200 and r.json()["warning"] and r.json()["fields"] == {}

def test_regenerate_input_validation(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    r = c.post("/api/regenerate", json={"row": {"field_id": "d:1"}}); assert r.status_code == 422 and "field" in r.json()["detail"]
    r = c.post("/api/regenerate", json={"field": {"id": "d:2", "label": "Q"}, "row": {"field_id": "d:1"}}); assert r.status_code == 400 and "do not match" in r.json()["detail"]
    monkeypatch.delenv("GEMINI_API_KEY"); r = c.post("/api/regenerate", json={"field": {"id": "d:1"}, "row": {"field_id": "d:1"}}); assert r.status_code == 400 and "GEMINI_API_KEY" in r.json()["detail"]

def test_regenerate_keeps_previous_answer_when_no_valid_new_one(monkeypatch):
    from app import llm
    monkeypatch.setattr(llm, "enabled", lambda: True)
    monkeypatch.setattr(llm, "suggest", lambda *a, **k: ({"d:1": {"value": None, "kind": "unknown", "source": "generated", "confidence": 0, "evidence": "", "why": "cannot answer"}}, 0))
    row = {"field_id": "d:1", "value": "old answer", "status": "review", "key": None, "label": "Q", "type": "text"}
    j = c.post("/api/regenerate", json={"field": {"id": "d:1", "label": "Q", "type": "text"}, "row": row}).json()
    assert j["changed"] is False and j["row"]["value"] == "old answer" and "Needs user input" in j["message"]
