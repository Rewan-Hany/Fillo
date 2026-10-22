"""502 root-cause regressions: Gemini's real errors must reach the user, and legitimate replies must not be rejected."""
import urllib.error, pytest
from fastapi.testclient import TestClient
from app.main import app
from app import llm
from tests import fake_gemini as fg

c = TestClient(app)
FIELD = {"id": "d:1", "label": "Why do you want to join us?", "type": "textarea"}
ROW = {"field_id": "d:1", "label": FIELD["label"], "type": "textarea", "value": "old answer", "key": None}
REGEN = {"field": FIELD, "row": ROW, "fields": {"city": "Cairo"}, "doc_text": "City: Cairo\nSkills: Python"}

@pytest.fixture
def gem(monkeypatch):
    srv, base = fg.start()
    monkeypatch.setenv("GEMINI_API_KEY", "test-key"); monkeypatch.setenv("GEMINI_API_BASE", base); monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    yield fg; srv.shutdown()

def test_regenerate_works_end_to_end_over_http(gem):
    j = c.post("/api/regenerate", json=REGEN).json()
    assert j["changed"] and j["row"]["value"].startswith("Second draft") and j["row"]["status"] == "review"
    call = fg.State.calls[-1]; assert call["key"] == "test-key" and call["path"].endswith("/models/gemini-2.5-flash:generateContent")

def test_thought_parts_are_ignored(gem):
    fg.State.mode = "thought"; assert c.post("/api/regenerate", json=REGEN).json()["changed"]

@pytest.mark.parametrize("mode,status,texts", [
    ("badkey", 400, ["API key not valid", "GEMINI_API_KEY is invalid", "HTTP 400 INVALID_ARGUMENT"]),
    ("nomodel", 404, ["is not found for API version", "FILLO_LLM_MODEL"]),
    ("429", 429, ["quota", "HTTP 429 RESOURCE_EXHAUSTED"]),
    ("truncated", None, ["cut off", "MAX_TOKENS"]), ("nocontent", None, ["empty or blocked", "MAX_TOKENS"]),
    ("badjson", None, ["malformed JSON", "sorry, no JSON"]), ("blocked", None, ["blockReason=SAFETY"])])
def test_real_upstream_error_reaches_the_client_as_502(gem, mode, status, texts):
    fg.State.mode = mode; r = c.post("/api/regenerate", json=REGEN, headers={"Origin": "http://localhost:3001"})
    assert r.status_code == 502 and r.json()["upstream_status"] == status and r.json()["model"] == "gemini-2.5-flash"
    assert all(t in r.json()["detail"] for t in texts) and r.headers["access-control-allow-origin"] == "http://localhost:3001"

def test_health_ok_and_failures(gem):
    assert c.get("/api/llm/health").json() | {} and c.get("/api/llm/health").json()["ok"] is True
    fg.State.mode = "badkey"; h = c.get("/api/llm/health").json(); assert h["ok"] is False and "API key not valid" in h["error"] and h["status"] == 400
    fg.State.mode = "nomodel"; h = c.get("/api/llm/health").json(); assert h["status"] == 404 and h["available_models"] == ["gemini-test-1"]  # embedding-only model filtered out

def test_health_not_configured(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False); h = c.get("/api/llm/health").json()
    assert h["configured"] is False and "GEMINI_API_KEY is not set" in h["error"]

def test_key_and_model_normalisation(gem, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", '  "my-key"  \r'); monkeypatch.setenv("FILLO_LLM_MODEL", "models/gemini-custom")
    assert llm.model() == "gemini-custom"; c.post("/api/regenerate", json=REGEN)
    call = fg.State.calls[-1]; assert call["key"] == "my-key" and call["path"].endswith("/models/gemini-custom:generateContent") and "models/models" not in call["path"]

def test_network_reason_is_not_hidden(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k"); monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    def boom(req, timeout=0): raise urllib.error.URLError("[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed")
    monkeypatch.setattr("urllib.request.urlopen", boom)
    with pytest.raises(llm.LLMError, match="CERTIFICATE_VERIFY_FAILED"): llm._ask("hi")

def test_config_reports_model_and_health_feature():
    j = c.get("/api/config").json(); assert "llm_health" in j["features"] and j["llm_model"]
