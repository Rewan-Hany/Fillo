import functools, http.server, threading, pytest
pytest.importorskip("playwright")
from fastapi.testclient import TestClient
from app.main import app
from app import llm

FORM = """<meta charset=utf-8><form>
<label for=a>الاسم بالكامل</label><input id=a>
<label for=b>E-mail address</label><input id=b type=email>
<label for=c>Where do you live?</label><input id=c>
<label for=d>Country of residence</label><select id=d><option value="">-</option><option>Egypt</option><option>Jordan</option></select>
<label for=e>Why do you want to join us?</label><textarea id=e></textarea>
<label for=f>Date of Birth</label><input id=f>
<label><input type=checkbox> I agree</label></form>"""
PROFILE = {"full_name": "Sara Ali", "email": "sara@example.com", "country": "Egypt", "city": "Cairo"}

@pytest.fixture
def form_url(tmp_path, monkeypatch):
    (tmp_path / "f.html").write_text(FORM, encoding="utf-8")
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(tmp_path)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setattr("app.filler.validate_url", lambda u: None)  # test-only: allow the local test server
    yield f"http://127.0.0.1:{srv.server_port}/f.html"
    srv.shutdown()

DOC = "Sara Ali\nCity: Cairo\nEmail: sara@example.com"
def fake_suggest(specs, prof, doc="", tone="professional", language="auto", instruction="", previous=""):
    out = {}
    for f in specs:
        if "live" in f["label"]: out[f["id"]] = {"value": "Cairo", "kind": "fact", "source": "profile", "confidence": .9, "evidence": "City: Cairo", "why": "city in CV"}
        elif "join us" in f["label"]:
            out[f["id"]] = {"value": ("Second version." if previous else "I enjoy building data tools."), "kind": "draft", "source": "generated", "confidence": .7, "evidence": "", "why": "motivation"}
        else: out[f["id"]] = {"value": None, "kind": "unknown", "source": "generated", "confidence": 0, "evidence": "", "why": "not in CV"}
    return out, 0

def test_full_workflow_with_ai(form_url, monkeypatch):
    c = TestClient(app)
    monkeypatch.setattr(llm, "enabled", lambda: True); monkeypatch.setattr(llm, "suggest", fake_suggest)
    body = {"url": form_url, "fields": PROFILE, "confidence": {"full_name": .9, "email": .95, "country": .9}, "use_llm": True, "doc_text": DOC}
    a = c.post("/api/analyze", json=body).json(); rows = {r["label"]: r for r in a["plan"]}
    assert a["ai"]["ok"] and a["ai"]["answered"] == 2
    assert rows["الاسم بالكامل"]["fuzzy"]["inputs"]["match"] >= 0.9 and rows["E-mail address"]["status"] in ("auto", "review")
    live = rows["Where do you live?"]; assert live["source"] == "ai" and live["status"] == "review" and live["value"] == "Cairo" and live["ai"]["evidence"] == "City: Cairo" and "fuzzy" in live
    dr = rows["Why do you want to join us?"]; assert dr["ai"]["kind"] == "draft" and dr["status"] == "review" and dr["value"].startswith("I enjoy")
    assert rows["Date of Birth"]["value"] is None and rows["Date of Birth"]["status"] == "needs_input"   # never invented
    assert rows["I agree"]["value"] is None and rows["I agree"]["status"] == "skip"                       # consent is never auto-ticked
    # regenerate one answer
    spec = next(f for f in a["fields"] if f["label"].startswith("Why"))
    rg = c.post("/api/regenerate", json={"field": spec, "row": dr, "fields": PROFILE, "doc_text": DOC, "instruction": "shorter"}).json()
    assert rg["row"]["value"] == "Second version." and rg["row"]["status"] == "review" and rg["answered"] == 1
    # fill only approved rows (user edits one first)
    approved = [r for r in a["plan"] if r["value"]]; approved[-1]["value"] = "User edited answer"
    out = c.post("/api/fill", json={"url": form_url, "approved": approved, "confirm": True}).json()
    assert out["submitted"] is False and all(r["result"] == "filled" for r in out["results"]) and len(out["results"]) == 5
    assert c.post("/api/fill", json={"url": form_url, "approved": []}).status_code == 400  # needs explicit confirmation

def test_gemini_failure_keeps_semantic_plan(form_url, monkeypatch):
    def boom(*a, **k): raise llm.LLMError("Gemini quota / rate limit reached - try again shortly")
    monkeypatch.setattr(llm, "enabled", lambda: True); monkeypatch.setattr(llm, "suggest", boom)
    r = TestClient(app).post("/api/analyze", json={"url": form_url, "fields": PROFILE, "use_llm": True}); a = r.json()
    rows = {x["label"]: x for x in a["plan"]}
    assert r.status_code == 200 and a["ai"]["ok"] is False and "quota" in a["ai"]["error"]
    assert rows["E-mail address"]["value"] == "sara@example.com" and rows["Where do you live?"]["value"] is None

def test_fuzzy_model_endpoint():
    j = TestClient(app).get("/api/fuzzy/model").json()
    assert len(j["rules"]) == 7 and j["thresholds"]["auto"] == 0.7 and set(j["sets"]) == {"low", "med", "high"}
