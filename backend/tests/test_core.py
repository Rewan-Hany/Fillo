import pytest
from app.matching import match_field, fit_value, build_plan
from app.fuzzy import assess
from app.extraction import parse_profile

@pytest.mark.parametrize("label,key", [("Full Name","full_name"),("الاسم بالكامل","full_name"),("E-mail address *","email"),
  ("رقم الجوال","phone"),("Surname","last_name"),("Date of Birth","date_of_birth"),("تاريخ الميلاد","date_of_birth"),("Home address","address")])
def test_semantic_match(label, key): assert match_field(label)[0] == key

def test_company_name_not_person(): assert match_field("Company name")[0] != "full_name"
def test_unknown_field(): assert match_field("Favourite pizza topping")[0] is None

def test_transformations():
    assert fit_value("phone","+20 100 123 4567",{"type":"tel"})[0] == "+201001234567"
    assert fit_value("date_of_birth","14 March 1996",{"type":"date"})[0] == "1996-03-14"
    assert fit_value("date_of_birth","14 March 1996",{"type":"text"})[0] == "14/03/1996"
    assert fit_value("email","bad",{"type":"email"})[0] is None
    f = {"type":"select","options":[{"label":"Egypt","value":"EG"},{"label":"Jordan","value":"JO"}]}
    assert fit_value("country","egypt",f)[0] == "Egypt"
    assert fit_value("country","Atlantis",f)[0] is None

def test_fuzzy_bands():
    hi = assess(0.95,0.9,0.95,0.95); lo = assess(0.2,0.2,0.3,0.1); mid = assess(0.6,0.5,0.55,0.6)
    assert hi["status"] == "auto" and lo["status"] == "skip" and hi["certainty"] > mid["certainty"] > lo["certainty"]

def test_never_invents():
    plan = build_plan([{"id":"d:0","type":"text","label":"Date of Birth","options":[]}], {"email":"a@b.co"}, {})
    assert plan[0]["value"] is None and "missing" in plan[0]["reason"]

def test_parse_bilingual():
    p = parse_profile("Omar Hassan\nEmail: omar@x.com\nالهاتف: +20 100 123 4567\nالمدينة: القاهرة\n\nSkills\nPython; SQL\n")
    f = p["fields"]
    assert f["email"] == "omar@x.com" and f["city"] == "القاهرة" and f["first_name"] == "Omar" and f["skills"] == "Python; SQL"

def test_sections_split_without_blank_lines():
    f = parse_profile("Omar Hassan\nEducation\nBSc CS\nExperience\nEngineer\nSkills\nPython\n")["fields"]
    assert f["education"] == "BSc CS" and f["skills"] == "Python"

def test_country_of_residence(): assert match_field("Country of residence")[0] == "country"

def test_document_validation():
    from app.extraction import validate_document, validate_field
    assert validate_document("a.exe", b"x")[0] is False and validate_document("a.pdf", b"")[0] is False and validate_document("a.PDF", b"x")[0]
    assert validate_field("email", "bad")["status"] == "Invalid" and validate_field("phone", "")["status"] == "Missing"


def test_llm_drops_hallucinated_values(monkeypatch):
    from app import llm
    monkeypatch.setenv("GEMINI_API_KEY", "k"); monkeypatch.setattr(llm, "_ask", lambda u: {"city": "Paris", "country": "Egypt"})
    assert llm.extract_missing("Lives in Egypt", ["city", "country"]) == {"country": "Egypt"}

def test_internal_urls_blocked():
    from app.filler import validate_url
    for u in ("http://localhost/x", "http://127.0.0.1/", "ftp://a.com", "http://169.254.169.254/"):
        with pytest.raises(ValueError): validate_url(u)

def test_gemini_request_shape(monkeypatch):
    import json, io
    from app import llm
    seen = {}
    class R(io.BytesIO):
        def __enter__(s): return s
        def __exit__(s, *a): pass
    def fake(req, timeout=0):
        seen["url"], seen["key"], seen["body"] = req.full_url, req.headers.get("X-goog-api-key"), json.loads(req.data)
        return R(json.dumps({"candidates": [{"content": {"parts": [{"text": '{"city": "Cairo"}'}]}}]}).encode())
    monkeypatch.setenv("GEMINI_API_KEY", "k"); monkeypatch.setattr("urllib.request.urlopen", fake)
    assert llm.extract_missing("Lives in Cairo", ["city"]) == {"city": "Cairo"}
    assert "generativelanguage.googleapis.com" in seen["url"] and seen["key"] == "k" and seen["body"]["generationConfig"]["responseMimeType"] == "application/json"


