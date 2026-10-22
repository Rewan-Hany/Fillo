"""Local stand-in for the Gemini generateContent HTTP API (used by tests; point llm at it with GEMINI_API_BASE)."""
import json, re, threading, http.server

class State: calls: list = []; mode = "ok"

ERR = {"badkey": (400, "API key not valid. Please pass a valid API key.", "INVALID_ARGUMENT"),
       "nomodel": (404, "models/x is not found for API version v1beta, or is not supported for generateContent.", "NOT_FOUND"),
       "429": (429, "You exceeded your current quota.", "RESOURCE_EXHAUSTED")}

class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _send(self, code, obj):
        raw = json.dumps(obj).encode(); self.send_response(code); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw))); self.end_headers(); self.wfile.write(raw)
    def do_GET(self):
        self._send(200, {"models": [{"name": "models/gemini-test-1", "supportedGenerationMethods": ["generateContent"]},
                                    {"name": "models/embed-x", "supportedGenerationMethods": ["embedContent"]}]})
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        prompt = body["contents"][0]["parts"][0]["text"]
        State.calls.append({"path": self.path, "key": self.headers.get("x-goog-api-key"), "prompt": prompt, "cfg": body["generationConfig"], "system": body.get("systemInstruction")})
        m_ = State.mode
        if m_ in ERR: c, msg, st = ERR[m_]; return self._send(c, {"error": {"code": c, "message": msg, "status": st}})
        if m_ == "badjson": return self._send(200, {"candidates": [{"content": {"parts": [{"text": "sorry, no JSON here"}]}, "finishReason": "STOP"}]})
        if m_ == "blocked": return self._send(200, {"promptFeedback": {"blockReason": "SAFETY"}})
        if m_ == "truncated": return self._send(200, {"candidates": [{"content": {"parts": [{"text": '{"d:1": {"value": "abc'}]}, "finishReason": "MAX_TOKENS"}]})
        if m_ == "nocontent": return self._send(200, {"candidates": [{"finishReason": "MAX_TOKENS"}]})
        m = re.search(r"FORM FIELDS[^\n]*?: (\[.*\])\n", prompt); specs = json.loads(m.group(1)) if m else []
        ans = {}
        for f in specs:
            l = f["label"].lower()
            if "live" in l: ans[f["id"]] = {"value": "Cairo", "kind": "fact", "source": "cv", "confidence": 0.9, "evidence": "City: Cairo", "why": "city stated in CV"}
            elif "join us" in l:
                v = "Second draft: my Python and SQL skills fit this role." if "rejected this previous answer" in prompt else "First draft: I enjoy building data tools with Python."
                ans[f["id"]] = {"value": v, "kind": "draft", "source": "generated", "confidence": 0.7, "evidence": "", "why": "motivation based on CV skills"}
            else: ans[f["id"]] = None
        parts = [{"text": json.dumps(ans, ensure_ascii=False)}]
        if m_ == "thought": parts.insert(0, {"text": "Let me think about the fields... {not json}", "thought": True})
        self._send(200, {"candidates": [{"content": {"parts": parts}, "finishReason": "STOP"}]})

def start():
    State.calls, State.mode = [], "ok"
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_port}/v1beta"
