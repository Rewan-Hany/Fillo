"""Live end-to-end check over real HTTP: uvicorn subprocess + local fake Gemini + local form + Chromium.  Run: python -m tests.live_workflow"""
import functools, http.server, json, os, subprocess, sys, tempfile, threading, time, urllib.request as u, urllib.error as ue, pymupdf
from tests import fake_gemini as fg
from tests.test_workflow import FORM

tmp = tempfile.mkdtemp(); open(f"{tmp}/f.html", "w", encoding="utf-8").write(FORM)
web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(http.server.SimpleHTTPRequestHandler, directory=tmp))
threading.Thread(target=web.serve_forever, daemon=True).start()
gem, base = fg.start(); FORM_URL = f"http://127.0.0.1:{web.server_port}/f.html"
env = {**os.environ, "GEMINI_API_KEY": "live-test-key", "GEMINI_API_BASE": base, "FILLO_ALLOW_LOCAL": "1"}
srv = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8011"], env=env, stdout=open("/tmp/live.log", "w"), stderr=subprocess.STDOUT)
B, O = "http://127.0.0.1:8011", {"Origin": "http://localhost:3001"}
def call(path, body=None, raw=None, ct="application/json"):
    r = u.Request(B + path, raw if raw is not None else (json.dumps(body).encode() if body is not None else None), {**O, "Content-Type": ct})
    try:
        x = u.urlopen(r, timeout=90); return x.status, json.load(x), x.headers.get("access-control-allow-origin")
    except ue.HTTPError as e: return e.code, json.loads(e.read()), e.headers.get("access-control-allow-origin")
try:
    for _ in range(40):
        try: u.urlopen(B + "/api/config"); break
        except Exception: time.sleep(.5)
    st, cfg, cors = call("/api/config"); print("config      ", st, cfg, "CORS:", cors)
    print("llm health  ", call("/api/llm/health")[1]); print("fuzzy model ", call("/api/fuzzy/model")[0]); print("unknown 404 ", call("/api/nope")[0])
    d = pymupdf.open(); d.new_page().insert_text((60, 70), "Sara Ali\nEmail: sara@example.com\nCity: Cairo\nSkills: Python, SQL\n"); pdf = d.tobytes()
    bd = "----f"; part = lambda n, v, fn=None: (f'--{bd}\r\nContent-Disposition: form-data; name="{n}"' + (f'; filename="{fn}"' if fn else "") + "\r\n\r\n").encode() + v + b"\r\n"
    raw = part("file", pdf, "cv.pdf") + part("use_llm", b"false") + f"--{bd}--\r\n".encode()
    st, ex, cors = call("/api/extract", raw=raw, ct=f"multipart/form-data; boundary={bd}"); print("extract     ", st, ex["fields"], "CORS:", cors)
    body = {"url": FORM_URL, "fields": ex["fields"], "confidence": ex["confidence"], "use_llm": True, "doc_text": ex["doc_text"]}
    st, a, cors = call("/api/analyze", body); rows = {r["label"]: r for r in a["plan"]}; print("analyze     ", st, a["ai"])
    for r in a["plan"]: print("   ", r["label"][:38].ljust(38), r["status"].ljust(12), repr(r["value"])[:48])
    why = next(r for r in a["plan"] if r["label"].startswith("Why")); spec = next(f for f in a["fields"] if f["id"] == why["field_id"])
    st, rg, cors = call("/api/regenerate", {"field": spec, "row": why, "fields": ex["fields"], "doc_text": ex["doc_text"], "instruction": "shorter"})
    print("regenerate  ", st, rg["changed"], repr(rg["row"]["value"])[:60], "CORS:", cors)
    approved = [r for r in a["plan"] if r["value"] and r is not why] + [rg["row"]]
    st, out, cors = call("/api/fill", {"url": FORM_URL, "approved": approved, "confirm": True}); print("fill        ", st, [(r["label"][:12], r["result"]) for r in out["results"]], "submitted:", out["submitted"])
    fg.State.mode = "badkey"; st, bad, cors = call("/api/regenerate", {"field": spec, "row": why, "fields": ex["fields"], "doc_text": ex["doc_text"]}); print("badkey 502  ", st, bad["detail"], "CORS:", cors); fg.State.mode = "ok"
    print("422 readable", call("/api/analyze", {"fields": {}})[1]["detail"]); print("extract .txt", call("/api/extract", raw=part("file", b"hi", "a.txt") + f"--{bd}--\r\n".encode(), ct=f"multipart/form-data; boundary={bd}")[:2])
finally:
    srv.terminate(); web.shutdown(); gem.shutdown()
