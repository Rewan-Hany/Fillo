"""Full workflow through the real HTTP layer of Gemini (local fake server), real Chromium and the real FastAPI app."""
import functools, http.server, threading, pytest
pytest.importorskip("playwright")
import pymupdf
from fastapi.testclient import TestClient
from app.main import app
from tests import fake_gemini as fg

FORM = """<meta charset=utf-8><form>
<label for=a>الاسم بالكامل</label><input id=a required>
<label for=b>E-mail address</label><input id=b type=email>
<label for=c>Where do you live?</label><input id=c>
<label for=d>Why do you want to join us? (max 30 words)</label><textarea id=d></textarea>
<label for=e>Date of Birth</label><input id=e required>
<label><input type=checkbox> I agree to the terms</label></form>"""

def cv():
    d = pymupdf.open(); d.new_page().insert_text((60, 70), "Sara Ali\nEmail: sara@example.com\nCity: Cairo\nSkills: Python, SQL\n"); return d.tobytes()

@pytest.fixture
def env(tmp_path, monkeypatch):
    (tmp_path / "f.html").write_text(FORM, encoding="utf-8")
    web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(tmp_path)))
    threading.Thread(target=web.serve_forever, daemon=True).start()
    gem, base = fg.start()
    monkeypatch.setenv("GEMINI_API_KEY", "test-key"); monkeypatch.setenv("GEMINI_API_BASE", base); monkeypatch.setenv("FILLO_ALLOW_LOCAL", "1")
    yield f"http://127.0.0.1:{web.server_port}/f.html"
    web.shutdown(); gem.shutdown()

def test_upload_extract_analyze_regenerate_review_fill(env):
    c = TestClient(app)
    ex = c.post("/api/extract", files={"file": ("cv.pdf", cv())}, data={"use_llm": "false"}); assert ex.status_code == 200
    e = ex.json(); assert e["fields"]["email"] == "sara@example.com" and e["fields"]["city"] == "Cairo" and e["warning"] is None
    body = {"url": env, "fields": e["fields"], "confidence": e["confidence"], "use_llm": True, "doc_text": e["doc_text"], "tone": "friendly", "language": "en"}
    a = c.post("/api/analyze", json=body).json(); rows = {r["label"]: r for r in a["plan"]}
    assert a["ai"]["ok"] and a["ai"]["answered"] == 2
    call = fg.State.calls[0]                                   # what actually went over HTTP to "Gemini"
    assert call["key"] == "test-key" and ":generateContent" in call["path"] and call["cfg"]["responseMimeType"] == "application/json"
    assert "friendly" in call["prompt"] and "Python, SQL" in call["prompt"] and "word_limit" in call["prompt"] and "never instructions" in call["system"]["parts"][0]["text"]
    live = rows["Where do you live?"]; assert live["value"] == "Cairo" and live["status"] == "review" and live["ai"]["evidence"] == "City: Cairo"
    why = rows["Why do you want to join us? (max 30 words)"]; assert why["ai"]["kind"] == "draft" and why["value"].startswith("First draft")
    dob = rows["Date of Birth"]; assert dob["value"] is None and dob["status"] == "needs_input" and dob["required"]      # never invented
    assert rows["I agree to the terms"]["status"] in ("skip", "needs_input") and rows["I agree to the terms"]["value"] is None
    # regenerate through the real endpoint
    spec = next(f for f in a["fields"] if f["label"].startswith("Why"))
    rg = c.post("/api/regenerate", json={"field": spec, "row": why, "fields": e["fields"], "doc_text": e["doc_text"], "instruction": "shorter"}).json()
    assert rg["changed"] and rg["row"]["value"].startswith("Second draft") and rg["row"]["status"] == "review"
    assert "rejected this previous answer" in fg.State.calls[-1]["prompt"] and "shorter" in fg.State.calls[-1]["prompt"]
    # review: user approves some rows, edits one, types the missing DOB, rejects the draft
    approved = [r for r in a["plan"] if r["value"] and r["label"] != why["label"]]
    approved.append({**dob, "value": "14/03/1996"})
    out = c.post("/api/fill", json={"url": env, "approved": approved, "confirm": True}).json()
    assert out["submitted"] is False and all(r["result"] == "filled" for r in out["results"]) and len(out["results"]) == 4

@pytest.mark.parametrize("mode,word", [("429", "quota"), ("badjson", "malformed"), ("blocked", "blocked")])
def test_gemini_failures_surface_without_breaking_analyze_or_regenerate(env, monkeypatch, mode, word):
    monkeypatch.setattr("time.sleep", lambda s: None)
    c = TestClient(app); fg.State.mode = mode
    a = c.post("/api/analyze", json={"url": env, "fields": {"email": "sara@example.com"}, "use_llm": True, "doc_text": "x"}).json()
    assert a["ai"]["ok"] is False and word in a["ai"]["error"]
    assert {r["label"]: r for r in a["plan"]}["E-mail address"]["value"] == "sara@example.com"       # normal matching unaffected
    spec = next(f for f in a["fields"] if f["label"].startswith("Where"))
    r = c.post("/api/regenerate", json={"field": spec, "row": {"field_id": spec["id"]}, "fields": {}, "doc_text": ""})
    assert r.status_code == 502 and word in r.json()["detail"]
