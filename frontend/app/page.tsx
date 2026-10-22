"use client";
import { useEffect, useState } from "react";
const API = process.env.NEXT_PUBLIC_API || "http://127.0.0.1:8000";
type Row = { field_id: string; label: string; type: string; key: string | null; match: number; value: string | null; certainty: number; status: string; reason: string; source?: string; required?: boolean; ai?: { kind: string; source: string; confidence: number; evidence: string; issues: string[] }; fuzzy?: { inputs: Record<string, number>; memberships: Record<string, Record<string, number>> } };
const chip: Record<string, string> = { auto: "bg-emerald-100 text-emerald-700", review: "bg-amber-100 text-amber-700", skip: "bg-slate-100 text-slate-500", needs_input: "bg-rose-100 text-rose-700" };
const vchip: Record<string, string> = { "Valid format": "text-emerald-600", Missing: "text-slate-400", Invalid: "text-rose-600", "Needs review": "text-amber-600" };
const STEPS = ["Upload", "Review data", "Form URL", "Mapping", "Results"];

export default function Home() {
  const [step, setStep] = useState(0);
  const [fields, setFields] = useState<Record<string, string>>({});
  const [meta, setMeta] = useState<any>({});
  const [url, setUrl] = useState("");
  const [plan, setPlan] = useState<Row[]>([]);
  const [ok, setOk] = useState<Record<string, boolean>>({});
  const [res, setRes] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [model, setModel] = useState<any>(null);
  const [health, setHealth] = useState<any>(null);
  const [backend, setBackend] = useState<"checking" | "ok" | "stale" | "down">("checking");
  const [specs, setSpecs] = useState<any[]>([]);
  const [aiInfo, setAiInfo] = useState<any>(null);
  const [tone, setTone] = useState("professional");
  const [lang, setLang] = useState("auto");
  const [rej, setRej] = useState<Record<string, boolean>>({});
  const [instr, setInstr] = useState<Record<string, string>>({});
  const [llmOk, setLlmOk] = useState(false);
  const [useLlm, setUseLlm] = useState(false);
  useEffect(() => { fetch(API + "/api/config").then(r => r.json()).then(j => { setLlmOk(j.llm_available); setBackend((j.features || []).includes("regenerate") ? "ok" : "stale"); }).catch(() => setBackend("down")); fetch(API + "/api/fuzzy/model").then(r => r.json()).then(setModel).catch(() => {}); }, []);

  async function call(path: string, init: RequestInit) {
    setBusy(true); setErr("");
    try { const r = await fetch(API + path, init); const j = await r.json().catch(() => ({}));
      if (r.status === 404) throw new Error(`The backend has no ${path} endpoint (404). It is most likely running an old version - stop it (Ctrl+C) and restart: uvicorn app.main:app --host 127.0.0.1 --port 8000`);
      if (!r.ok) throw new Error(typeof j.detail === "string" ? j.detail : Array.isArray(j.detail) ? j.detail.map((d: any) => `${(d.loc || []).slice(1).join(".")}: ${d.msg}`).join("; ") : `Request failed (HTTP ${r.status})`);
      return j; }
    catch (e: any) { setErr(e instanceof TypeError ? `Cannot reach the backend at ${API}. Is it running?` : e.message); return null; } finally { setBusy(false); }
  }
  const json = (b: object): RequestInit => ({ method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(b) });
  const cleanFields = () => Object.fromEntries(Object.entries(fields).filter(([, v]) => typeof v === "string" && v.trim()));
  const cleanConf = (c: Record<string, number> = {}) => Object.fromEntries(Object.entries(c).filter(([, v]) => Number.isFinite(v)));
  const testGemini = async () => { setHealth(null); const j = await call("/api/llm/health", {}); if (j) setHealth(j); };
  const upload = async (f: File) => {
    const ext = (f.name.split(".").pop() || "").toLowerCase();
    if (!["pdf", "png", "jpg", "jpeg", "webp"].includes(ext)) { setErr(`Unsupported file type ".${ext}". Upload a PDF, PNG, JPG or WEBP.`); return; }
    if (f.size === 0) { setErr("The selected file is empty."); return; }
    if (f.size > 10 * 1024 * 1024) { setErr("The file is larger than 10 MB."); return; }
    const fd = new FormData(); fd.append("file", f); fd.append("use_llm", String(useLlm));
    const j = await call("/api/extract", { method: "POST", body: fd });
    if (j) { setFields(j.fields); setMeta(j); setStep(1); }
  };
  const analyze = async () => {
    const j = await call("/api/analyze", json({ url: url.trim(), fields: cleanFields(), confidence: cleanConf(meta.confidence), use_llm: useLlm, doc_text: meta.doc_text, tone, language: lang }));
    if (j) { setPlan(j.plan); setSpecs(j.fields); setAiInfo(j.ai); setRej({}); setOk(Object.fromEntries(j.plan.map((r: Row) => [r.field_id, r.status === "auto"]))); setStep(3); }
  };
  const regen = async (r: Row) => {
    const spec = specs.find(x => x.id === r.field_id);
    if (!spec) { setErr("This field's form data is missing - click Analyze form again."); return; }
    const j = await call("/api/regenerate", json({ field: spec, row: r, fields: cleanFields(), doc_text: meta.doc_text, tone, language: lang, instruction: instr[r.field_id] || "" }));
    if (!j) return;
    setPlan(plan.map(p => p.field_id === r.field_id ? j.row : p)); setOk({ ...ok, [r.field_id]: j.changed ? false : !!ok[r.field_id] }); setRej({ ...rej, [r.field_id]: false });
    if (!j.changed) setErr(`AI could not produce a valid new answer (${j.message}). Your current answer was kept.`);
  };
  const fill = async () => {
    const j = await call("/api/fill", json({ url, approved: plan.filter(r => ok[r.field_id] && r.value && !rej[r.field_id]), confirm: true }));
    if (j) { setRes(j); setStep(4); }
  };
  const card = "bg-white/90 backdrop-blur rounded-3xl shadow-xl shadow-violet-100 border border-violet-100 p-6 sm:p-8";
  const btn = "bg-gradient-to-r from-violet-600 to-fuchsia-500 hover:opacity-90 disabled:opacity-50 text-white rounded-xl px-6 py-2.5 font-semibold shadow-md transition";

  return (
    <div className="min-h-screen bg-[radial-gradient(ellipse_at_top,_#ede9fe,_#fff_60%)]">
      <header className="max-w-4xl mx-auto px-4 pt-8 flex items-center gap-3">
        <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-violet-600 to-fuchsia-500 text-white grid place-items-center font-black text-xl">F</div>
        <div><div className="text-xl font-extrabold text-violet-700 leading-none">Fillo</div><div className="text-xs text-slate-500">Your Info. Every Form. Filled Smarter.</div></div>
      </header>
      <main className="max-w-4xl mx-auto px-4 py-8">
        {backend === "down" && <p className="mb-4 text-sm bg-rose-50 text-rose-700 rounded-xl p-3">⚠️ Cannot reach the backend at {API}. Start it with: <code>uvicorn app.main:app --host 127.0.0.1 --port 8000</code></p>}
        {backend === "stale" && <p className="mb-4 text-sm bg-amber-50 text-amber-800 rounded-xl p-3">⚠️ The backend is running an older version (missing /api/regenerate). Stop it (Ctrl+C) and start it again from the updated project.</p>}
        <ol className="flex gap-2 mb-6 overflow-x-auto">{STEPS.map((s, i) => <li key={s} className={`flex items-center gap-2 text-xs sm:text-sm px-3 py-1.5 rounded-full whitespace-nowrap ${i === step ? "bg-violet-600 text-white" : i < step ? "bg-violet-100 text-violet-700" : "bg-white text-slate-400 border"}`}><b>{i < step ? "✓" : i + 1}</b>{s}</li>)}</ol>

        {step === 0 && <section className={card}>
          <h1 className="text-3xl font-extrabold">Fill any web form from your own documents.</h1>
          <p className="mt-2 text-slate-600">Upload a CV, PDF or scan (Arabic / English). Fillo reads it, understands the form, and fills only what you approve. It never submits for you.</p>
          <label className="mt-6 block border-2 border-dashed border-violet-300 rounded-2xl p-10 text-center cursor-pointer hover:bg-violet-50">
            <div className="text-4xl">📄</div><div className="font-semibold mt-2">{busy ? "Reading your document…" : "Click to upload PDF, PNG or JPG (max 10 MB)"}</div>
            <input type="file" className="hidden" accept=".pdf,.png,.jpg,.jpeg,.webp" onChange={e => e.target.files?.[0] && upload(e.target.files[0])} /></label>
          <label className={`mt-4 flex gap-3 items-start text-sm ${llmOk ? "" : "opacity-50"}`}>
            <input type="checkbox" disabled={!llmOk} checked={useLlm} onChange={e => setUseLlm(e.target.checked)} className="mt-1" />
            <span><b>AI assistant (optional)</b> - helps with unclear data and drafts answers to open questions (e.g. “Why do you want this job?”) from your CV. Drafts always need your review. Your document text and data are sent to Google Gemini&apos;s API; it may only use facts already in your document and never invents personal facts - missing ones (birth date, ID, salary…) stay empty.{!llmOk && " (Not configured: set GEMINI_API_KEY on the server.)"}</span></label>
          {useLlm && <div className="mt-3 flex flex-wrap gap-4 text-sm">
            <label>Tone <select value={tone} onChange={e => setTone(e.target.value)} className="border rounded-lg px-2 py-1 ml-1"><option value="professional">Professional</option><option value="friendly">Friendly</option><option value="concise">Concise</option></select></label>
            <label>Answer language <select value={lang} onChange={e => setLang(e.target.value)} className="border rounded-lg px-2 py-1 ml-1"><option value="auto">Same as the field</option><option value="en">English</option><option value="ar">العربية</option></select></label>
            <button type="button" disabled={busy} className="text-violet-700 underline disabled:opacity-50" onClick={testGemini}>Test Gemini connection</button></div>}
          {useLlm && health && <div className={`mt-2 text-sm rounded-xl p-3 ${health.ok ? "bg-emerald-50 text-emerald-700" : "bg-rose-50 text-rose-700"}`}>
            {health.ok ? `✅ Gemini works (model: ${health.model}).` : `❌ Gemini problem (model: ${health.model}): ${health.error}`}
            {health.available_models?.length > 0 && <div className="mt-1 text-xs">Models your key can use - set one as FILLO_LLM_MODEL: {health.available_models.join(", ")}</div>}</div>}
          <p className="mt-3 text-xs text-slate-500">🔒 Files are processed in memory and never stored. Without the AI option, nothing leaves your machine.</p>
        </section>}

        {step === 1 && <section className={card}>
          <div className="flex flex-wrap justify-between gap-2"><h2 className="text-xl font-bold">Review your extracted data</h2>
            <span className="text-sm bg-violet-50 text-violet-700 rounded-full px-3 py-1">Completeness {meta.completeness_score}%{meta.ocr_confidence != null && ` · OCR ${meta.ocr_confidence}%`}</span></div>
          {meta.warning && <p className="mt-2 text-sm text-amber-700">⚠️ {meta.warning}</p>}
          {meta.ai_error && <p className="mt-2 text-sm text-rose-600">⚠️ AI assistant: {meta.ai_error}</p>}
          {Object.keys(meta.conflicts || {}).length > 0 && <p className="mt-2 text-sm text-amber-700">Conflicting values found for: {Object.keys(meta.conflicts).join(", ")}. The first was used - please check.</p>}
          <div className="grid sm:grid-cols-2 gap-4 mt-4">{Object.keys(meta.validation || {}).map(k => <label key={k} className="text-sm">
            <span className="font-medium">{k.replace("_", " ")} {meta.sources?.[k] === "ai" && <span className="text-xs bg-fuchsia-100 text-fuchsia-700 rounded px-1.5">AI</span>}
              <span className={`ml-2 text-xs ${vchip[meta.validation[k].status === "Valid format" && !(fields[k]) ? "Missing" : (fields[k] ? meta.validation[k].status : "Missing")]}`}>{fields[k] ? meta.validation[k].status : "Missing"}</span></span>
            <input dir="auto" className="w-full border rounded-xl px-3 py-2 mt-1 focus:ring-2 ring-violet-300 outline-none" value={fields[k] || ""} placeholder="Not found - leave empty or type it" onChange={e => setFields({ ...fields, [k]: e.target.value })} />
            {meta.confidence?.[k] != null && <div className="h-1 bg-slate-100 rounded mt-1"><div className="h-1 bg-violet-400 rounded" style={{ width: `${meta.confidence[k] * 100}%` }} /></div>}</label>)}</div>
          <button className={btn + " mt-6"} onClick={() => setStep(2)}>Looks right →</button></section>}

        {step === 2 && <section className={card}><h2 className="text-xl font-bold">Which form should Fillo fill?</h2>
          <input className="w-full border rounded-xl px-4 py-3 mt-4 focus:ring-2 ring-violet-300 outline-none" placeholder="https://example.com/apply" value={url} onChange={e => setUrl(e.target.value)} />
          <p className="text-xs text-slate-500 mt-2">Works with public pages that show their form directly. Not supported: logins, CAPTCHAs, multi-step or heavily dynamic forms, iframes, file uploads.</p>
          <button className={btn + " mt-4"} disabled={busy || !url} onClick={analyze}>{busy ? "Analyzing form…" : "Analyze form →"}</button></section>}

        {step === 3 && <section className={card}><h2 className="text-xl font-bold">Mapping preview</h2><p className="text-sm text-slate-500">Tick what Fillo may fill. Each field gets a <b>fuzzy-logic certainty</b>: green ≥ 70% (confident), yellow 40-70% (needs review), grey &lt; 40% (skipped).</p>
          {aiInfo?.error && <p className="mt-3 text-sm bg-rose-50 text-rose-700 rounded-xl p-3">⚠️ AI assistant: {aiInfo.error}. Fields were matched without it - you can still type answers and fill manually.</p>}
          {aiInfo?.enabled && !aiInfo.error && <p className="mt-3 text-sm bg-fuchsia-50 text-fuchsia-700 rounded-xl p-3">✨ AI answered {aiInfo.answered} field(s){aiInfo.dropped ? `; ${aiInfo.dropped} malformed answer(s) ignored` : ""}. Review every AI answer - nothing is filled until you approve it.</p>}
          {model && <details className="mt-3 bg-violet-50 rounded-xl p-3 text-sm"><summary className="cursor-pointer font-semibold text-violet-700">🧠 How the fuzzy engine decides (Mamdani, scikit-fuzzy)</summary>
            <svg viewBox="0 0 300 90" className="w-full max-w-md mt-3 bg-white rounded-lg border">{Object.entries(model.sets as Record<string, number[]>).map(([n, [a, b, c]], i) =>
              <g key={n}><polyline fill="none" strokeWidth="2" stroke={["#f43f5e", "#f59e0b", "#10b981"][i]} points={[[a, a === b ? 1 : 0], [b, 1], [c, b === c ? 1 : 0]].map(([x, y]) => `${10 + x * 280},${80 - y * 65}`).join(" ")} />
                <text x={10 + b * 280 - (b === 1 ? 22 : b === 0 ? -2 : 8)} y="12" fontSize="9" fill="#475569">{n}</text></g>)}</svg>
            <p className="mt-2 text-xs text-slate-500">Each input (0-1) belongs partly to low / med / high. The rules below combine them and the output is defuzzified (centroid) into one certainty.</p>
            <ol className="list-decimal ml-5 mt-2 text-xs space-y-0.5">{(model.rules as string[]).map(r => <li key={r}>{r}</li>)}</ol>
            <ul className="mt-2 text-xs text-slate-600">{Object.entries(model.inputs as Record<string, string>).map(([k, v]) => <li key={k}><b>{k}</b>: {v}</li>)}</ul></details>}
          <div className="mt-3 divide-y">{plan.map(r => { const rj = !!rej[r.field_id]; const id = r.field_id; const edit = (v: string) => setPlan(plan.map(p => p.field_id === id ? { ...p, value: v } : p));
            return <div key={id} className={`flex gap-3 py-3 ${rj ? "opacity-50" : ""}`}>
            <input type="checkbox" className="mt-1.5 accent-violet-600" disabled={!r.value || rj} checked={!!ok[id] && !rj} onChange={e => setOk({ ...ok, [id]: e.target.checked })} />
            <div className="flex-1 min-w-0"><div className="flex flex-wrap gap-2 items-center font-medium" dir="auto">{r.label}{r.required && <span className="text-rose-500">*</span>}
              <span className={`text-xs px-2 py-0.5 rounded-full ${chip[rj ? "skip" : r.status]}`}>{rj ? "rejected" : r.status === "auto" ? "confident" : r.status === "review" ? "review" : r.status === "needs_input" ? "needs your input" : "skipped"}</span>
              {r.source === "ai" && <span className="text-xs bg-fuchsia-100 text-fuchsia-700 rounded-full px-2 py-0.5">{r.ai?.kind === "draft" ? "AI draft" : "AI"}</span>}</div>
              {!rj && r.type === "checkbox" && r.value && <div className="text-sm text-slate-600">☑ Will tick this box</div>}
              {!rj && r.type !== "checkbox" && (r.value !== null || r.status === "needs_input") && (r.ai?.kind === "draft" || r.type === "textarea"
                ? <textarea dir="auto" rows={4} placeholder="Type your answer" className="w-full border rounded-lg px-2 py-1 mt-1 text-sm" value={r.value ?? ""} onChange={e => edit(e.target.value)} />
                : <input dir="auto" placeholder="Type your answer" className="w-full border rounded-lg px-2 py-1 mt-1 text-sm" value={r.value ?? ""} onChange={e => edit(e.target.value)} />)}
              <div className="text-xs text-slate-400 mt-1">{r.reason}{r.value && ` · certainty ${Math.round(r.certainty * 100)}%`}</div>
              {r.ai && r.source === "ai" && <div className="text-xs mt-1 text-slate-500">Source: {r.ai.source} · confidence {Math.round(r.ai.confidence * 100)}%{r.ai.evidence && <> · evidence: <i>“{r.ai.evidence}”</i></>}{r.ai.issues.length > 0 && <span className="text-amber-600"> · {r.ai.issues.join("; ")}</span>}</div>}
              <div className="flex flex-wrap gap-2 mt-2 items-center text-xs">
                {r.value && !rj && <button className="px-2 py-1 rounded-lg bg-emerald-50 text-emerald-700" onClick={() => setOk({ ...ok, [id]: true })}>✓ Approve</button>}
                {(r.value || r.status === "needs_input") && !rj && <button className="px-2 py-1 rounded-lg bg-rose-50 text-rose-700" onClick={() => { setRej({ ...rej, [id]: true }); setOk({ ...ok, [id]: false }); }}>✕ Reject</button>}
                {rj && <button className="px-2 py-1 rounded-lg bg-slate-100" onClick={() => setRej({ ...rej, [id]: false })}>Undo reject</button>}
                {useLlm && llmOk && !rj && r.type !== "checkbox" && (r.source === "ai" || r.status === "needs_input" || (r.status === "skip" && !r.value)) && <>
                  <input className="border rounded-lg px-2 py-1 w-44" placeholder="Instruction, e.g. shorter" value={instr[id] || ""} onChange={e => setInstr({ ...instr, [id]: e.target.value })} />
                  <button disabled={busy} className="px-2 py-1 rounded-lg bg-fuchsia-50 text-fuchsia-700 disabled:opacity-50" onClick={() => regen(r)}>↻ {r.source === "ai" ? "Regenerate" : "Ask AI"}</button></>}</div>
              {r.fuzzy && <details className="mt-1"><summary className="text-xs text-violet-600 cursor-pointer">Fuzzy details</summary>
                <div className="grid grid-cols-2 gap-x-4 gap-y-1 mt-2">{Object.entries(r.fuzzy.inputs).map(([k, v]) => <div key={k} className="text-xs">
                  <div className="flex justify-between"><span className="font-medium">{k}</span><span>{Math.round(v * 100)}%</span></div>
                  <div className="h-1.5 bg-slate-100 rounded"><div className="h-1.5 bg-violet-400 rounded" style={{ width: `${v * 100}%` }} /></div>
                  <div className="text-slate-400">low {r.fuzzy!.memberships[k].low} · med {r.fuzzy!.memberships[k].med} · high {r.fuzzy!.memberships[k].high}</div></div>)}</div>
                <div className="relative h-2 bg-slate-100 rounded mt-2"><div className={`h-2 rounded ${r.certainty >= 0.7 ? "bg-emerald-400" : r.certainty >= 0.4 ? "bg-amber-400" : "bg-slate-400"}`} style={{ width: `${r.certainty * 100}%` }} /><i className="absolute top-0 h-2 w-px bg-slate-500" style={{ left: "40%" }} /><i className="absolute top-0 h-2 w-px bg-slate-500" style={{ left: "70%" }} /></div>
                <div className="text-xs text-slate-400">Output certainty {Math.round(r.certainty * 100)}% (markers: 40% review, 70% auto)</div></details>}</div></div>; })}</div>
          <button className={btn + " mt-5"} disabled={busy} onClick={fill}>{busy ? "Filling…" : "Fill approved fields (no submit)"}</button></section>}

        {step === 4 && res && <section className={card}><h2 className="text-xl font-bold">Results</h2>
          <ul className="mt-3 text-sm space-y-1">{res.results.map((r: any) => <li key={r.field_id}>{r.result === "filled" ? "✅" : "⚠️"} {r.label}{r.error && ` - ${r.error}`}</li>)}
            {plan.filter(r => !ok[r.field_id] || !r.value).map(r => <li key={r.field_id} className="text-slate-400">⏭ Skipped: {r.label}</li>)}</ul>
          <p className="text-sm mt-3 font-medium text-violet-700">The form was NOT submitted. Open the page yourself to review and submit.</p>
          <img className="mt-4 rounded-xl border w-full" alt="Filled form preview" src={`data:image/png;base64,${res.screenshot}`} />
          <button className={btn + " mt-4"} onClick={() => { setStep(2); setRes(null); }}>Fill another form</button></section>}
        {err && <p className="mt-4 text-rose-600 text-sm bg-rose-50 rounded-xl p-3">{err}</p>}
      </main></div>);
}
