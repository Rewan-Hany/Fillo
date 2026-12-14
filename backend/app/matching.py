"""Semantic field matching (EN/AR synonyms + fuzzy + optional embeddings) and value transformations."""
import re, difflib, unicodedata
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

def match_field(label: str) -> tuple[str | None, float]:
    best, score = None, 0.0
    for k, syns in FIELDS.items():
        sc = max(_score(label, s) for s in syns)
        if k in ("full_name","first_name","last_name") and PENALTY & set(norm(label).split()): sc *= 0.4
        if sc > score: best, score = k, sc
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

def optimal_assignment(scores):
    """One profile key per field and vice versa. Dummy columns allow abstention."""
    import numpy as np
    from scipy.optimize import linear_sum_assignment

    # Transpose so the number of dummy columns depends only on the schema size.
    matrix = np.asarray(scores, dtype=float).T
    padded = np.pad(matrix, ((0, 0), (0, len(matrix))))
    keys, rows = linear_sum_assignment(padded, maximize=True)
    return {int(i): int(j) for j, i in zip(keys, rows)
            if i < matrix.shape[1] and matrix[j, i] > 0}


# These questions ask for facts outside the profile schema. A related
# employment label is not evidence of a salary or availability date.
UNSUPPORTED_WORDS = {"salary", "compensation", "wage", "wages", "راتب", "الراتب",
                     "مرتب", "المرتب", "availability"}
UNSUPPORTED_PHRASES = ("start date", "notice period", "available from", "expected pay",
                        "تاريخ بدء العمل", "موعد بدء العمل")


def assign_fields(fields, profile):
    from .neural import similarities

    if not fields:
        return []
    keys = list(FIELDS)
    labels = [f["label"] for f in fields]
    semantic = similarities(labels, list(FIELDS.values()))
    scores, results = [], []
    for i, field in enumerate(fields):
        text = norm(labels[i])
        words = set(text.split())
        lexical = [max(_score(text, s) for s in group) for group in FIELDS.values()]
        neural = semantic[i] if semantic is not None else None
        combined = [max(v, float(neural[j])) if neural is not None else v
                    for j, v in enumerate(lexical)]
        best = combined.index(max(combined))
        info = dict(ann=None, lexical=None, review=False, conflict=False,
                    available=neural is not None, method="unmatched")
        results.append((None, 0., info))
        scores.append([0.] * len(keys))
        if words & UNSUPPORTED_WORDS or any(phrase in text for phrase in UNSUPPORTED_PHRASES):
            info["manual_only"] = True
            continue
        if (not text or field["type"] == "checkbox" or
                words & (PENALTY | {"code", "otp", "password", "كود", "رمز", "الشركة"})):
            continue
        # Keep the original matcher's acceptance floor. Never substitute a different
        # fact just because the actual one is missing or fails validation.
        if combined[best] < 0.5:
            continue
        key = keys[best]
        expected = {"email": "email", "tel": "phone", "date": "date_of_birth"}.get(field["type"])
        alternatives = bool(words & {"or", "او"})
        if expected and key != expected:
            if not alternatives or lexical[keys.index(expected)] < 0.6:
                continue
            best = keys.index(expected)
            key = expected
        info.update(lexical=round(lexical[best], 3),
                    ann=round(float(neural[best]), 3) if neural is not None else None,
                    review=alternatives or combined[best] > lexical[best])
        score = round(combined[best], 3)
        valid = profile.get(key) and fit_value(key, profile[key], field)[0] is not None
        if not valid:
            results[i] = (key, score, info)
        elif words & {"confirm", "repeat", "retype", "تاكيد", "اعد"}:
            info["method"] = "confirmation"
            results[i] = (key, score, info)
            continue
        else:
            scores[i][best] = combined[best]
        info["candidate"] = key
        # Only explicit alternatives can receive a second-choice value.
        if alternatives:
            for j, other in enumerate(keys):
                if (not expected and lexical[j] >= 0.6 and profile.get(other)
                        and fit_value(other, profile[other], field)[0] is not None):
                    scores[i][j] = combined[j]

    chosen = optimal_assignment(scores)
    for i, options in enumerate(scores):
        if not any(options):
            continue
        info = results[i][2]
        if i not in chosen:
            info.update(conflict=True, method="conflict")
            results[i] = (None, 0., info)
            continue
        j = chosen[i]
        if keys[j] != info["candidate"]:
            info.update(review=True, lexical=round(max(_score(labels[i], s) for s in FIELDS[keys[j]]), 3),
                        ann=round(float(semantic[i, j]), 3) if semantic is not None else None)
        info.update(method="optimized", candidate=keys[j])
        results[i] = (keys[j], round(options[j], 3), info)
    return results


def build_plan(fields: list[dict], profile: dict, conf: dict) -> list[dict]:
    from .fuzzy import assess
    core = ["full_name", "email", "phone", "address", "city", "country", "date_of_birth"]
    completeness = len([k for k in core if profile.get(k)]) / len(core)
    plan = []
    for f, (key, ms, ranking) in zip(fields, assign_fields(fields, profile)):
        row = {"field_id": f["id"], "label": f["label"], "type": f["type"], "key": key, "match": ms, "value": None, "certainty": 0.0, "status": "skip", "reason": ""}
        row["ranking"] = ranking
        if ranking.get("manual_only"):
            row.update(status="needs_input", required=bool(f.get("required")),
                       reason="Only you can provide this answer. Leave blank if optional.")
            plan.append(row)
            continue
        if not key: row["reason"] = "No confident match to your data"
        elif not profile.get(key): row["reason"] = f"'{key}' is missing from your data - not invented"
        else:
            val, compat, issue = fit_value(key, profile[key], f)
            if val is None: row["reason"] = issue
            else:
                r = assess(conf.get(key, 0.7), completeness, ms, compat)
                row.update(value=val, certainty=r["certainty"], status=r["status"], fuzzy={"inputs": r["inputs"], "memberships": r["memberships"]}, reason=f"Matched '{f['label']}' -> {key} (similarity {ms}); certainty {r['certainty']}")
        if ranking["review"] and row["status"] == "auto":
            row["status"] = "review"
        if ranking["conflict"]:
            row["reason"] = "Another field has a stronger claim to this value. Review manually."
        row["required"] = bool(f.get("required"))
        if row["value"] is None and row["required"]: row["status"] = "needs_input"
        plan.append(row)
    return plan
