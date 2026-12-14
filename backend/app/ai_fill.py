"""Validates Gemini's answers and merges them into the semantic-matching plan. Nothing here trusts the model."""
import re
from . import llm
from .matching import fit_value, norm, parse_date
from .fuzzy import assess

CONSENT = re.compile(r"agree|terms|consent|privacy|policy|accept|subscribe|newsletter|أوافق|الشروط|الخصوصية|موافقة|اشتراك", re.I)
SRC_WEIGHT = {"cv": 1.0, "profile": 1.0, "inferred": 0.8, "generated": 0.6}
TONES, LANGS = {"professional", "friendly", "concise"}, {"auto", "en", "ar"}

def word_limit(*texts):
    m = re.search(r"(\d{1,4})\s*(?:words?|كلمة|كلمات)", " ".join(t or "" for t in texts), re.I)
    return int(m.group(1)) if m else None

def char_limit(f):
    m = re.search(r"(\d{2,5})\s*(?:characters?|chars?|حرف|حرفا)", f"{f.get('label','')} {f.get('description','')}", re.I)
    return f.get("maxlength") or (int(m.group(1)) if m else None)

_nums = lambda s: set(re.findall(r"\d+", s or ""))

def spec(f: dict) -> dict:
    d = {"id": f["id"], "label": f["label"], "type": f["type"], "options": [o["label"] for o in f.get("options", [])],
         "required": bool(f.get("required")), "description": f.get("description", ""), "placeholder": f.get("placeholder", ""),
         "section": f.get("section", ""), "maxlength": char_limit(f), "word_limit": word_limit(f["label"], f.get("description")), "pattern": f.get("pattern")}
    return {k: v for k, v in d.items() if v not in (None, "", [], False) or k in ("required",)}

def check(a: dict, f: dict, key, profile: dict, doc_text: str):
    """-> (value | None, issues, compatibility). Rejects anything unsupported by the user's own data."""
    v = (a.get("value") or "").strip()
    if a["kind"] in ("unknown", "skip") or not v: return None, [a.get("why") or "Not found in your documents"], 0.0
    ctx = norm(doc_text + " " + " ".join(map(str, profile.values())))
    if a["kind"] in ("fact", "choice"):
        if a["source"] == "generated" or not a["evidence"] or norm(a["evidence"]) not in ctx:
            return None, ["No supporting evidence found in your documents"], 0.0
        if a["kind"] == "fact" and a["source"] in ("cv", "profile") and f["type"] not in ("select", "radio", "checkbox", "date") and norm(v) not in ctx:
            return None, ["Answer is not stated in your documents"], 0.0  # real quote, but the value itself was not copied from it
    else:
        bad = _nums(v) - _nums(ctx) - _nums(f"{f.get('label')} {f.get('description')} {f.get('maxlength')}")
        if bad: return None, ["Draft mentions numbers that are not in your CV: " + ", ".join(sorted(bad))], 0.0
    t, issues, compat = f["type"], [], 0.95
    if t == "checkbox":
        return ("true", [], 0.9) if v.lower() in ("true", "yes", "1") else (None, ["Not supported by your data"], 0.0)
    if t == "date":
        dt = parse_date(v)
        return (dt.strftime("%Y-%m-%d"), [], 0.9) if dt else (None, ["Unrecognised date format"], 0.0)
    wl, words = word_limit(f["label"], f.get("description")), v.split()
    if wl and len(words) > wl: v, compat = " ".join(words[:wl]), 0.6; issues.append(f"Trimmed to {wl} words")
    cl = char_limit(f)
    if cl and len(v) > cl: v, compat = (v[:cl].rsplit(" ", 1)[0] or v[:cl]), 0.6; issues.append(f"Trimmed to {cl} characters")
    if f.get("minlength") and len(v) < f["minlength"]: return None, [f"Shorter than the minimum length ({f['minlength']})"], 0.0
    if f.get("pattern"):
        try:
            if not re.fullmatch(f["pattern"], v): return None, ["Does not match the field's required format"], 0.0
        except re.error: pass
    key = key or {"email": "email", "tel": "phone"}.get(t, "")
    val, c, issue = fit_value(key, v, f)
    return (val, issues, min(compat, c)) if val is not None else (None, [issue or "Invalid value"], 0.0)

def run(fields, plan, profile, doc_text, tone="professional", language="auto", instruction="", previous="") -> dict:
    """Mutates plan rows whose value is still empty. Raises llm.LLMError (callers keep the semantic-matching plan)."""
    tone, language = (tone if tone in TONES else "professional"), (language if language in LANGS else "auto")
    by_id, rows, todo = {f["id"]: f for f in fields}, {r["field_id"]: r for r in plan}, []
    for r in plan:
        f = by_id.get(r["field_id"])
        ranking = r.get("ranking") or {}
        if not f or r["value"] is not None or ranking.get("conflict") or ranking.get("manual_only"): continue
        if f["type"] == "checkbox" and CONSENT.search(f"{f['label']} {f.get('description', '')}"):
            r.update(status="needs_input" if f.get("required") else "skip", reason="Consent / terms boxes always need your own decision"); continue
        todo.append(f)
    if not todo: return {"answered": 0, "dropped": 0}
    answers, dropped = llm.suggest([spec(f) for f in todo], profile, doc_text, tone, language, instruction[:300], previous)
    comp = len([k for k in ("full_name", "email", "phone", "address", "city", "country", "date_of_birth") if profile.get(k)]) / 7
    n = 0
    for f in todo:
        r, a = rows[f["id"]], answers.get(f["id"]) or llm._answer(None)[0]
        val, issues, compat = check(a, f, r.get("key"), profile, doc_text)
        ai = {"kind": a["kind"], "source": a["source"], "confidence": a["confidence"], "evidence": a["evidence"], "issues": issues}
        if val is None:
            if a["kind"] == "skip" and not f.get("required"): r.update(status="skip", ai=ai, reason="Not relevant - left blank")
            else: r.update(status="needs_input", ai=ai, reason="Needs user input: " + (issues[0] if issues else "not found in your documents"))
            continue
        fz = assess(a["confidence"] * SRC_WEIGHT[a["source"]], comp, 0.8 if a["kind"] in ("fact", "choice") else 0.6, compat)
        r.update(value=val, status="review" if fz["status"] != "skip" else "needs_input", certainty=fz["certainty"], source="ai", ai=ai,
                 fuzzy={"inputs": fz["inputs"], "memberships": fz["memberships"]},
                 reason=f"AI {'draft' if a['kind'] == 'draft' else 'answer'} ({a['source']}): {a['why']} - review before filling"); n += 1
    return {"answered": n, "dropped": dropped}
