"""Semantic field matching (EN/AR synonyms + fuzzy + optional embeddings) and value transformations."""
import os, re, difflib, unicodedata
from datetime import datetime

FIELDS = {
 "full_name": ["full name","name","your name","الاسم بالكامل","الاسم الكامل","الاسم","اسم المتقدم"],
 "first_name": ["first name","given name","forename","الاسم الأول"],
 "last_name": ["last name","surname","family name","اسم العائلة","الاسم الأخير","اللقب"],
 "email": ["email","e-mail","email address","mail","البريد الإلكتروني","البريد الالكتروني","ايميل"],
 "phone": ["phone","mobile","telephone","phone number","cell","contact number","رقم الهاتف","رقم الجوال","رقم الموبايل","الهاتف","موبايل"],
 "address": ["address","street address","home address","residential address","العنوان","عنوان السكن"],
 "city": ["city","town","المدينة"],
 "country": ["country","nation","البلد","الدولة"],
 "date_of_birth": ["date of birth","birth date","birthday","dob","born","تاريخ الميلاد","تاريخ ميلاد"],
 "gender": ["gender","sex","الجنس","النوع"],
 "education": ["education","degree","qualification","university","التعليم","المؤهل","المؤهل العلمي"],
 "experience": ["experience","work history","employment","career","الخبرة","الخبرات","خبرة العمل"],
 "skills": ["skills","expertise","competencies","technologies","المهارات","مهارات"],
 "summary": ["summary","about you","about me","bio","profile","cover letter","نبذة","نبذة عنك","نبذة شخصية"],
 "linkedin": ["linkedin","linkedin profile","لينكدإن","لينكد ان"],
}
PENALTY = {"company","organization","employer","school","user","file","father","mother","reference","manager","مدير","شركة"}

def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "").lower()
    s = "".join(c for c in s if not unicodedata.combining(c)).replace("ـ", "")
    s = re.sub("[أإآ]", "ا", s)
    return " ".join(re.sub(r"[^\w\s]|_", " ", s).split())

def _score(label: str, syn: str) -> float:
    l, s = norm(label), norm(syn)
    if not l or not s: return 0.0
    if l == s: return 1.0
    if re.search(rf"(?:^| ){re.escape(s)}(?: |$)", l):
        return max(0.6, 0.88 - 0.06 * (len(l.split()) - len(s.split())))
    return difflib.SequenceMatcher(None, l, s).ratio() * 0.85

_emb = None
def _embed_match(label):
    global _emb
    try:
        from sentence_transformers import SentenceTransformer, util
        if _emb is None:
            m = SentenceTransformer("paraphrase-multilingual-MiniLM-L12-v2")
            keys = [(k, s) for k, v in FIELDS.items() for s in v]
            _emb = (m, keys, m.encode([s for _, s in keys], convert_to_tensor=True))
        m, keys, vecs = _emb
        sims = util.cos_sim(m.encode(label, convert_to_tensor=True), vecs)[0]
        i = int(sims.argmax()); return keys[i][0], float(sims[i]) * 0.9
    except Exception:
        return None, 0.0

def match_field(label: str) -> tuple[str | None, float]:
    best, score = None, 0.0
    for k, syns in FIELDS.items():
        sc = max(_score(label, s) for s in syns)
        if k in ("full_name","first_name","last_name") and PENALTY & set(norm(label).split()): sc *= 0.4
        if sc > score: best, score = k, sc
    if score < 0.6 and os.getenv("FILLO_EMBEDDINGS") == "1":
        k, s = _embed_match(label)
        if s > score: best, score = k, s
    return (best, round(score, 3)) if score >= 0.5 else (None, round(score, 3))

def parse_date(v: str):
    for f in ("%Y-%m-%d","%d/%m/%Y","%d-%m-%Y","%d %B %Y","%B %d, %Y","%d %b %Y"):
        try: return datetime.strptime(v.strip(), f)
        except ValueError: pass

def pick_option(value: str, options: list[str]):
    nv = norm(value)
    scored = [(max(difflib.SequenceMatcher(None, nv, norm(o)).ratio(), 0.9 if nv and (nv in norm(o) or norm(o) in nv) else 0), o) for o in options if norm(o)]
    scored.sort(reverse=True)
    return (scored[0][1], scored[0][0]) if scored and scored[0][0] >= 0.6 else (None, 0.0)

def fit_value(key: str, value: str, field: dict):
    """Return (value_to_fill | None, compatibility 0..1, issue | None). Never invents data."""
    t = field.get("type", "text")
    opts = [o["label"] for o in field.get("options", [])]
    if t in ("select", "radio"):
        o, sc = pick_option(value, opts)
        return (o, sc, None) if o else (None, 0.1, f"No option matches '{value}'")
    if t == "checkbox": return None, 0.2, "Checkboxes are never ticked automatically"
    if key == "email":
        ok = re.fullmatch(r"[^@\s]+@[^@\s]+\.\w+", value) is not None
        return (value, 1.0, None) if ok else (None, 0.1, "Invalid email")
    if key == "phone":
        d = re.sub(r"[^\d+]", "", value)
        return (d, 0.95, None) if 8 <= len(d.lstrip("+")) <= 15 else (None, 0.1, "Invalid phone")
    if key == "date_of_birth":
        dt = parse_date(value)
        if not dt: return None, 0.1, "Unrecognised date"
        return (dt.strftime("%Y-%m-%d") if t == "date" else dt.strftime("%d/%m/%Y")), 0.95, None
    if t == "email" and key != "email": return None, 0.1, "Field type mismatch"
    return value, (0.9 if len(value) < 300 else 0.7), None

def build_plan(fields: list[dict], profile: dict, conf: dict) -> list[dict]:
    from .fuzzy import assess
    core = ["full_name", "email", "phone", "address", "city", "country", "date_of_birth"]
    completeness = len([k for k in core if profile.get(k)]) / len(core)
    plan = []
    for f in fields:
        key, ms = match_field(f["label"])
        row = {"field_id": f["id"], "label": f["label"], "type": f["type"], "key": key, "match": ms, "value": None, "certainty": 0.0, "status": "skip", "reason": ""}
        if not key: row["reason"] = "No confident match to your data"
        elif not profile.get(key): row["reason"] = f"'{key}' is missing from your data - not invented"
        else:
            val, compat, issue = fit_value(key, profile[key], f)
            if val is None: row["reason"] = issue
            else:
                r = assess(conf.get(key, 0.7), completeness, ms, compat)
                row.update(value=val, certainty=r["certainty"], status=r["status"], fuzzy={"inputs": r["inputs"], "memberships": r["memberships"]}, reason=f"Matched '{f['label']}' -> {key} (similarity {ms}); certainty {r['certainty']}")
        row["required"] = bool(f.get("required"))
        if row["value"] is None and row["required"]: row["status"] = "needs_input"
        plan.append(row)
    return plan
