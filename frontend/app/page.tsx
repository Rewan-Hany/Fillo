"use client";
import { useEffect, useState } from "react";
import {Dashboard, MatchPanel, blank, useActivity, ConfirmApplication} from "./Dashboard";
import {Source} from "./profile";
import Profile from "./ProfileReview";
const API = process.env.NEXT_PUBLIC_API || "http://127.0.0.1:8000";
type Ranking = {
  ann: number | null; lexical: number | null; available: boolean; review: boolean;
  method: "optimized" | "confirmation" | "conflict" | "unmatched";
};
type Row = { ranking?: Ranking; field_id: string; label: string; type: string; key: string | null; match: number; value: string | null; certainty: number; status: string; reason: string; source?: string; required?: boolean; ai?: { kind: string; source: string; confidence: number; evidence: string; issues: string[] }; fuzzy?: { inputs: Record<string, number>; memberships: Record<string, Record<string, number>> } };
const chip: Record<string, string> = { auto: "bg-emerald-100 text-emerald-700", review: "bg-amber-100 text-amber-700", skip: "bg-slate-100 text-slate-500", needs_input: "bg-rose-100 text-rose-700" };
const STEPS = ["Documents", "Review", "Match & form", "Answers", "Results"];

export default function Home() {
  const activity=useActivity();
  const tabs=["Workspace","Forms","CVs","Documents","Certificates"];
  const [filter,filterBy]=useState("");
  const [tab,setTab]=useState("Workspace");
  const home=tab==="Workspace";
  const [remember,setRemember]=useState(false);
  const [current,setCurrent]=useState("");
  const [cvs,setCvs]=useState<Source[]>([]);
  const [op,setOp]=useState(blank);
  const [step, setStep] = useState(0);
  useEffect(() => {
    if (step) document.querySelector(".steps")?.scrollIntoView({block:"start"});
  }, [step]);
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
  const approved = plan.filter(r => ok[r.field_id] && r.value && !rej[r.field_id]);
  const fill = async () => {
    const j = await call("/api/fill", json({ url, approved, confirm: true }));
    if (j) {
      setRes(j); setStep(4);
      setCurrent(activity.record(op,cvs,fields,j.results.filter((r:{result:string})=>r.result==="filled").length,remember?(/^https?:\/\//i.test(url.trim())?url.trim():"https://"+url.trim()):undefined));
    }
  };
  const card = "bg-white rounded-3xl shadow-sm border border-slate-200 p-5 sm:p-8";
  const btn = "bg-indigo-700 hover:opacity-90 disabled:opacity-50 text-white rounded-xl px-6 py-2.5 font-semibold shadow-md transition";

  return (
    <div className="min-h-screen bg-[#f5f6fc]">
      <header className="max-w-5xl mx-auto px-4 pt-5 flex items-center gap-3">
        <svg aria-hidden="true" className="h-10 w-10 rounded-xl bg-indigo-600 p-2 text-white shadow-md" viewBox="0 0 24 24" stroke="currentColor" strokeWidth="3.2" strokeLinecap="round" fill="none"><path d="M5 21V4H20M5 11H13"/><path stroke="#85f5d2" d="m12 17 3 3 6-7"/></svg>
        <div className="text-2xl font-extrabold tracking-tight text-indigo-950">Fillo</div>
        {step===0 && <span className="ml-auto flex items-center gap-2 text-xs font-medium text-slate-600"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M12 2 3 6v6q1 6 9 10 8-4 9-10V6Z M8 12l3 3 5-6"/></svg>You control submission</span>}
        {step>0 && <button className="ml-auto text-sm font-semibold text-indigo-700" disabled={busy} onClick={()=>{if(window.confirm("Start over? Unsaved review data will be cleared."))window.location.reload();}}>New session</button>}
      </header>
      <main className="max-w-5xl mx-auto px-4 py-5">
        {backend === "down" && <p className="mb-4 text-sm bg-rose-50 text-rose-700 rounded-xl p-3">⚠️ Cannot reach the backend at {API}. Start it with: <code>uvicorn app.main:app --host 127.0.0.1 --port 8000</code></p>}
        {backend === "stale" && <p className="mb-4 text-sm bg-amber-50 text-amber-800 rounded-xl p-3">⚠️ The backend is running an older version (missing /api/regenerate). Stop it (Ctrl+C) and start it again from the updated project.</p>}
        <nav aria-label="Workspace sections" className="mb-5 flex flex-wrap gap-1 rounded-2xl border bg-white p-1.5 shadow-sm">
          {tabs.map(t=><button key={t} disabled={busy} aria-pressed={tab===t} onClick={()=>{filterBy("");setTab(t);}}
            className={"flex-auto whitespace-nowrap rounded-xl px-3 py-2.5 text-sm font-semibold "+(tab===t?"bg-indigo-700 text-white":"text-slate-600 hover:bg-indigo-50")}>{t}</button>)}
        </nav>
        {tab==="Forms"&&<div className="mb-4 flex items-center justify-between"><h1 className="text-xl font-bold">My forms</h1><button className={btn} onClick={()=>setTab("Workspace")}>Go to workspace</button></div>}
        {(home||tab==="Forms")&&<Dashboard activity={activity} history={tab==="Forms"} filter={filter} navigate={(dest,kind)=>{filterBy(kind);setTab(dest);}}/>}
        <div hidden={!home}>
        <ol aria-label="Application steps" className="steps">{STEPS.map((s,i)=>
          <li key={s} aria-current={i===step?"step":undefined} className={i<step?"done":""}><b>{i<step?"✓":i+1}</b>{s}</li>)}</ol>
        </div>
        <section className={card} hidden={tab==="Forms"||(home&&step>1)}>
          {!home&&<><h1 className="text-2xl font-bold">My {tab==="CVs"?"CVs":tab.toLowerCase()}</h1>
            <p className="mt-2 text-sm text-slate-600">{tab==="Certificates"?"Upload certificates to keep encrypted copies. They stay separate from your form answers.":"View saved files or upload more. Choose Keep to save a copy in this browser."}</p></>}
          <div hidden={!home||step !== 0}>
          <h1 className="text-2xl sm:text-3xl tracking-tight text-indigo-950 font-bold">Start with your documents</h1>
          <p className="mt-2 text-slate-600">Choose your CV to check a job or internship match, or fill a general form.</p>
          <details className="mt-4 text-sm text-slate-600">
            <summary className="cursor-pointer font-semibold text-indigo-700">AI assistant &middot; {useLlm?"On":llmOk?"Optional":"Unavailable"}</summary>
            <label className="mt-3 flex gap-3 items-start">
              <input type="checkbox" disabled={!llmOk} checked={useLlm} onChange={e => setUseLlm(e.target.checked)} className="mt-1" />
              <span>Send document text and profile data to Google Gemini for extraction and draft answers. Review every suggestion before filling.{!llmOk && " Gemini is not configured."}</span></label>
          {useLlm && <div className="mt-3 flex flex-wrap gap-4 text-sm">
            <label>Tone <select value={tone} onChange={e => setTone(e.target.value)} className="border rounded-lg px-2 py-1 ml-1"><option value="professional">Professional</option><option value="friendly">Friendly</option><option value="concise">Concise</option></select></label>
            <label>Answer language <select value={lang} onChange={e => setLang(e.target.value)} className="border rounded-lg px-2 py-1 ml-1"><option value="auto">Same as the field</option><option value="en">English</option><option value="ar">العربية</option></select></label>
            <button type="button" disabled={busy} className="text-violet-700 underline disabled:opacity-50" onClick={testGemini}>Test Gemini connection</button></div>}
          {useLlm && health && <div className={`mt-2 text-sm rounded-xl p-3 ${health.ok ? "bg-emerald-50 text-emerald-700" : "bg-rose-50 text-rose-700"}`}>
            {health.ok ? `✅ Gemini works (model: ${health.model}).` : `❌ Gemini problem (model: ${health.model}): ${health.error}`}
            {health.available_models?.length > 0 && <div className="mt-1 text-xs">Models your key can use - set one as FILLO_LLM_MODEL: {health.available_models.join(", ")}</div>}</div>}
          </details>
          </div>
          <Profile tab={tab} step={home?step:0} busy={busy} ai={useLlm} api={API}
            review={()=>{setTab("Workspace");setStep(1);setErr("");}}
            proceed={(values,confidence,documents)=>{
              setCvs(documents);
              setFields(values);
              setMeta({confidence, doc_text:Object.entries(values).map(([k,v])=>k+" "+v).join("\n")});
              setStep(2);setErr("");
            }}/>
        </section>

        <div hidden={!home}>
        {step === 2 && <section className={card}><button disabled={busy} className="mb-4 text-sm font-semibold text-violet-700" onClick={()=>setStep(1)}>Edit profile</button>
          <fieldset disabled={busy}><MatchPanel op={op} change={setOp} docs={cvs} profile={fields}/></fieldset>
          <h2 className="text-xl font-bold">Which form should Fillo fill?</h2>
          <input className="w-full border rounded-xl px-4 py-3 mt-4 focus:ring-2 ring-violet-300 outline-none" placeholder="https://example.com/apply" value={url} onChange={e => setUrl(e.target.value)} />
          <p className="text-xs text-slate-500 mt-2">Works with public pages that show their form directly. Not supported: logins, CAPTCHAs, multi-step or heavily dynamic forms, iframes, file uploads.</p>
          <label className="mt-4 block text-sm"><input type="checkbox" checked={remember} onChange={e=>setRemember(e.target.checked)}/> Save this form link in Forms after filling. Anyone using this browser can see the full URL.</label>
          <button className={btn + " mt-4"} disabled={busy || !url} onClick={analyze}>{busy ? "Analyzing form…" : "Analyze form →"}</button></section>}

        {step === 3 && <section className={card}><h2 className="text-xl font-bold">Mapping preview</h2><p className="text-sm text-slate-500">Tick what Fillo may fill. Each field gets a <b>fuzzy-logic certainty</b>: green ≥ 70% (confident), yellow 40-70% (needs review), grey &lt; 40% (skipped).</p>
          <div className="mt-3 flex flex-wrap items-center gap-4 text-sm">
            <span>{approved.length} of {plan.length} selected</span>
            <button disabled={busy} className="text-violet-700 underline" onClick={()=>setStep(2)}>Back to form URL</button>
          </div>
          {!plan.some(r=>r.value) && <p role="alert" className="mt-3 rounded-xl bg-amber-50 p-3 text-sm text-amber-900">No answers matched. Check the question titles, your profile and the responder link.</p>}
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
            <div className="flex-1 min-w-0"><div className="flex flex-wrap gap-2 items-center font-medium" dir="auto">{r.label || "Unlabelled field"}{r.required && <span className="text-rose-500">*</span>}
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
              {r.ranking && <details className="mt-2 rounded-lg bg-slate-50 px-3 py-2 text-xs text-slate-600">
                <summary className="cursor-pointer font-medium text-indigo-700">
                  {r.ranking.available ? "MiniLM ANN" : "ANN unavailable - text only"} / Linear assignment / {r.ranking.method}
                </summary>
                {r.ranking.lexical !== null && <p className="mt-2">Text similarity {r.ranking.lexical}
                  {r.ranking.ann !== null && <> / Neural cosine similarity {r.ranking.ann}</>}</p>}
                <p>The optimizer maximizes total similarity across the form. Confirmation fields can reuse values.</p>
                {r.ranking.review && r.ranking.method === "optimized" && <p>Check this suggestion before approving.</p>}
              </details>}
              {r.fuzzy && <details className="mt-1"><summary className="text-xs text-violet-600 cursor-pointer">Fuzzy details</summary>
                <div className="grid grid-cols-2 gap-x-4 gap-y-1 mt-2">{Object.entries(r.fuzzy.inputs).map(([k, v]) => <div key={k} className="text-xs">
                  <div className="flex justify-between"><span className="font-medium">{k}</span><span>{Math.round(v * 100)}%</span></div>
                  <div className="h-1.5 bg-slate-100 rounded"><div className="h-1.5 bg-violet-400 rounded" style={{ width: `${v * 100}%` }} /></div>
                  <div className="text-slate-400">low {r.fuzzy!.memberships[k].low} · med {r.fuzzy!.memberships[k].med} · high {r.fuzzy!.memberships[k].high}</div></div>)}</div>
                <div className="relative h-2 bg-slate-100 rounded mt-2"><div className={`h-2 rounded ${r.certainty >= 0.7 ? "bg-emerald-400" : r.certainty >= 0.4 ? "bg-amber-400" : "bg-slate-400"}`} style={{ width: `${r.certainty * 100}%` }} /><i className="absolute top-0 h-2 w-px bg-slate-500" style={{ left: "40%" }} /><i className="absolute top-0 h-2 w-px bg-slate-500" style={{ left: "70%" }} /></div>
                <div className="text-xs text-slate-400">Output certainty {Math.round(r.certainty * 100)}% (markers: 40% review, 70% auto)</div></details>}</div></div>; })}</div>
          <button className={btn + " mt-5"} disabled={busy || !approved.length} onClick={fill}>{busy ? "Filling…" : "Fill approved fields (no submit)"}</button></section>}

        {step === 4 && res && <section className={card}><h2 className="text-xl font-bold">Results</h2>
          <ul className="mt-3 text-sm space-y-1">{res.results.map((r: any) => <li key={r.field_id}>{r.result === "filled" ? "✅" : "⚠️"} {r.label}{r.error && ` - ${r.error}`}</li>)}
            {plan.filter(r => !ok[r.field_id] || !r.value).map(r => <li key={r.field_id} className="text-slate-400">⏭ Skipped: {r.label}</li>)}</ul>
          <p className="text-sm mt-3 font-medium text-violet-700">This is a preview. Fillo did not submit the form. Open the original form to complete and submit it yourself.</p>
          {/^https?:\/\//i.test(url.trim()) && <a className="inline-block mt-3 text-sm font-semibold underline text-indigo-700" href={url.trim()} target="_blank" rel="noopener noreferrer">Open original form &nearr;</a>}
          <div className="mt-3"><ConfirmApplication entry={activity.entries.find(e=>e.id===current)} activity={activity}/></div>
          {res.screenshot && <img className="mt-4 rounded-xl border w-full" alt="Filled form preview" src={`data:image/png;base64,${res.screenshot}`} />}
          <button className={btn + " mt-4"} onClick={() => { setStep(2); setRes(null); setUrl("");setRemember(false); setOp(blank);setCurrent(""); }}>Fill another form</button></section>}
        {err && <p className="mt-4 text-rose-600 text-sm bg-rose-50 rounded-xl p-3">{err}</p>}
        </div>
      </main></div>);
}
