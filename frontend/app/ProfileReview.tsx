"use client";
import {useEffect, useMemo, useState} from "react";
import DocumentLibrary from "./Library";
import {fingerprint} from "./documents";
import {core, keys, issue, merge, openVault, seal, vaultKey, Source, Values} from "./profile";

type Props = {
  tab:string; step: number; busy: boolean; ai: boolean; api: string;
  review: () => void;
  proceed: (values: Values, confidence: Record<string,number>, cvs:Source[]) => void;
};
const primary = "rounded-xl bg-violet-700 px-5 py-3 text-sm font-semibold text-white disabled:opacity-40 hover:bg-violet-800";
const input = "w-full rounded-xl border bg-white px-3 py-2 text-sm focus:ring-2 ring-violet-300 outline-none";
const link = "text-sm font-semibold text-violet-700 hover:underline disabled:opacity-50";

export default function Profile({tab,step,busy,ai,api,review,proceed}: Props) {
  const [drag,setDrag] = useState(false);
  const [certs,setCerts]=useState<Source[]>([]);
  const [docs,setDocs] = useState<Source[]>([]);
  const [edits,setEdits] = useState<Values>({});
  const [progress,setProgress] = useState("");
  const [alerts,setAlerts] = useState<string[]>([]);
  const [stored,setStored] = useState(false);
  const [unlocked,setUnlocked] = useState(false);
  const [password,setPassword] = useState("");
  const [confirm,setConfirm] = useState("");
  const [message,setMessage] = useState("");
  const [working,setWorking] = useState(false);
  const [selected,setSelected] = useState<string[]>([]);
  const [saving,setSaving] = useState(false);
  const disabled = busy || working || !!progress;
  useEffect(() => {
    try { setStored(!!localStorage.getItem(vaultKey)); }
    catch { setMessage("Browser storage is unavailable. You can still review documents."); }
  }, []);
  const choices = useMemo(() => merge(docs), [docs]);
  const values: Values = {};
  const confidence: Record<string,number> = {};
  const pending: string[] = [];
  for (const k of keys) {
    const options = choices[k];
    if (options.length > 1 && edits[k] === undefined) pending.push(k);
    const value = (edits[k] ?? (options.length === 1 ? options[0].value : "")).trim();
    if (!value) continue;
    values[k] = value;
    const score = options.find(o => o.value === value)?.confidence;
    if (score != null) confidence[k] = score;
  }
  const ready = !disabled && !pending.length && !!Object.keys(values).length;
  function add(sources: Source[]) {
    const corrections: Values = {};
    for (const k of keys) {
      const value = edits[k]?.trim();
      if (value && !choices[k].some(o=>o.value===value) && sources.some(s=>s.fields[k]))
        corrections[k] = value;
    }
    const combined = [...docs,...sources];
    if (Object.keys(corrections).length)
      combined.push({name:"Manual edits · "+(combined.length+1),fields:corrections});
    const next = merge(combined);
    const keep = {...edits};
    // Reopen a previous decision when a newly imported source disagrees.
    for (const k of keys) {
      if (next[k].length > choices[k].length && next[k].length > 1) delete keep[k];
    }
    setEdits(keep);
    setDocs(combined);
    setMessage(""); setPassword(""); setConfirm(""); setSaving(false);
    review();
  }
  async function upload(files: File[]) {
    const notes: string[] = [];
    const added: Source[] = [];
    setAlerts([]);
    for (const [index,file] of files.entries()) {
      setProgress(`Reading ${index+1} of ${files.length} · ${file.name}`);
      const name = `${docs.length + added.length + 1} · ${file.name}`;
      if (!/\.(pdf|png|jpe?g|webp)$/i.test(file.name) || !file.size || file.size > 10*1024*1024) {
        notes.push(file.name + " — choose a nonempty PDF or image up to 10 MB."); continue;
      }
      if(tab==="Certificates"){
        try{
          const hash=await fingerprint(file);
          if([...certs,...added].some(d=>d.hash===hash))notes.push(file.name+" is already added.");
          else added.push({name,file,hash,fields:{},certificate:true});
        }catch{notes.push("Unable to prepare this certificate.");}
        continue;
      }
      const body = new FormData();
      body.append("file",file); body.append("use_llm",String(ai&&tab==="Workspace"));
      try {
        const response = await fetch(api+"/api/extract",{method:"POST",body});
        const data = await response.json();
        if (!response.ok) throw new Error(data.detail || "Could not read document");
        const {fields,conflicts,confidence,sources,warning,ai_error} = data;
        const hash = crypto.subtle ? await fingerprint(file) : undefined;
        if(hash && [...docs,...added].some(doc=>doc.hash===hash)){
          notes.push(file.name+" is already in this review."); continue;
        }
        const cv=tab==="CVs"|| (tab!=="Documents"&&!!(fields.experience || fields.skills || /\b(cv|resume)\b/i.test(file.name)));
        added.push({name,fields,conflicts,confidence,sources,file,hash,cv,text:data.doc_text});
        for (const note of [warning,ai_error]) if (note) notes.push(name+" — "+note);
      } catch (e) { notes.push(file.name+" — "+(e instanceof Error ? e.message : "Upload failed")); }
    }
    if (added.length){if(tab==="Certificates")setCerts([...certs,...added]);else add(added);}
    setAlerts(notes); setProgress("");
  }
  async function unlock() {
    setWorking(true);
    try {
      const data = await openVault(localStorage.getItem(vaultKey) || "",password);
      add([{name:"Saved profile", fields:data}]);
      setUnlocked(true); setSelected(Object.keys(data));
    } catch { setMessage("Could not unlock. Check the passphrase and try again."); }
    finally { setWorking(false); }
  }
  async function save() {
    setWorking(true);
    try {
      const payload = await seal(Object.fromEntries(Object.entries(values).filter(([k]) => selected.includes(k))),password);
      if (localStorage.getItem(vaultKey) && !unlocked && !window.confirm("Replace the existing saved profile?")) return;
      localStorage.setItem(vaultKey,payload);
      setStored(true); setUnlocked(true); setSaving(false);
      setMessage("Profile saved in this browser."); setPassword(""); setConfirm("");
    } catch { setMessage("Could not save. Check browser storage and use HTTPS or localhost."); }
    finally { setWorking(false); }
  }
  function remove() {
    if (!window.confirm("Delete the saved profile from this browser?")) return;
    try {
      localStorage.removeItem(vaultKey); setStored(false); setMessage("Saved profile deleted.");
      setPassword(""); setConfirm("");
      if (unlocked) window.location.reload();
    } catch { setMessage("Could not access browser storage."); }
  }
  return <div className="mt-5 space-y-4">
    {step === 1 && <div className="flex flex-wrap items-center justify-between gap-3">
      <h2 className="text-2xl font-bold">Review your profile</h2>
      <span className="rounded-full bg-violet-50 px-3 py-1 text-sm text-violet-800">{core.filter(k=>values[k]).length} of {core.length} core fields</span>
    </div>}
    <label onDragOver={e=>{e.preventDefault();setDrag(true);}} onDragLeave={()=>setDrag(false)}
      onDrop={e=>{e.preventDefault();setDrag(false);if(!disabled&&e.dataTransfer.files.length)upload(Array.from(e.dataTransfer.files));}}
      className={step === 0 ? "dropzone block cursor-pointer rounded-2xl border-2 border-dashed border-indigo-200 py-6 px-3 text-center hover:bg-indigo-50 "+(drag?"bg-indigo-100":"bg-indigo-50/40") : link+" inline-block cursor-pointer"}>
      {!step && <svg aria-hidden="true" className="mx-auto mb-3 h-11 w-11 rounded-2xl bg-indigo-100 p-2.5 text-indigo-700" viewBox="0 0 24 24" stroke="currentColor" strokeWidth="2" fill="none" strokeLinecap="round" strokeLinejoin="round"><path d="M12 16V3m-6 6 6-6 6 6M3 15v5h18v-5"/></svg>}
      <span className="font-semibold text-indigo-800">{progress || (step ? "+ Add more documents" : tab==="Certificates"?"Upload certificates":tab==="CVs"?"Upload CVs":"Choose one or more documents")}</span>
      {!step && <><span className="hidden sm:inline text-sm text-slate-600"> or drop files here</span><span className="mt-1 block text-xs text-slate-600">PDF, PNG, JPG or WEBP &middot; Up to 10 MB each</span></>}
      <input type="file" multiple disabled={disabled} className="sr-only" accept=".pdf,.png,.jpg,.jpeg,.webp"
        onChange={e=>{const files=Array.from(e.target.files || []);e.target.value="";if(files.length) upload(files);}}/>
    </label>
    {!step && tab!=="Certificates" && <p className="text-xs text-slate-500">Uploads go to the extraction server. You can choose which files to keep encrypted in this browser.</p>}
    {alerts.map((a,i)=><p key={i} role="alert" className="text-sm text-amber-800">{a}</p>)}
    {step===1 && docs.some(d=>d.hash&&!d.certificate) && <fieldset disabled={disabled} className="space-y-2 text-sm">
      <legend className="font-semibold">Which documents are CVs?</legend>
      <p className="text-xs text-slate-500">Check only CVs for skills comparison and CV usage counts. Other files still contribute to your profile.</p>
      {docs.filter(d=>d.hash&&!d.certificate).map(d=><label key={d.hash} className="block break-words">
        <input type="checkbox" className="mr-2 accent-indigo-700" checked={!!d.cv}
          onChange={e=>setDocs(docs.map(item=>item===d?{...item,cv:e.target.checked}:item))}/>{d.name}</label>)}
    </fieldset>}
    <DocumentLibrary tab={tab} docs={tab==="Certificates"?certs:docs} add={add} disabled={disabled} working={setWorking}/>
    {tab==="Workspace" && stored && !unlocked && <div className="rounded-2xl border bg-slate-50 p-4">
      <h3 className="font-semibold">Open saved profile</h3>
      <div className="mt-2 flex flex-wrap gap-2">
        <input type="password" autoComplete="off" className={input+" flex-1"} value={password} placeholder="Profile passphrase" onChange={e=>setPassword(e.target.value)}/>
        <button disabled={disabled||!password} className={primary} onClick={unlock}>Unlock</button>
        <button disabled={disabled} className="text-sm text-rose-700" onClick={remove}>Delete saved profile</button>
      </div></div>}
    {message && <p role="status" className="text-sm font-medium text-violet-800">{message}</p>}
    {step === 1 && <fieldset disabled={disabled} className="space-y-5">
      <div className="flex flex-wrap gap-2">{docs.map(d=><span key={d.name} className="max-w-full break-words rounded-lg bg-violet-50 px-3 py-1 text-xs text-violet-800">{d.name}</span>)}</div>
      {ai && <p className="text-sm text-amber-900">Gemini is enabled. Reviewed fields will be shared with Gemini when analyzing a form. Additional documents will also use Gemini for extraction.</p>}
      {pending.length > 0 && <p role="status" className="rounded-xl bg-amber-50 p-3 text-sm text-amber-900">Resolve {pending.length} conflicting field(s) before continuing. Choose a source, type a correction or leave the field blank.</p>}
      <div className="grid gap-4 sm:grid-cols-2">
        {keys.map(k=>{
          const options=choices[k], title=k.replaceAll("_"," ");
          const edit=(value:string)=>{setEdits({...edits,[k]:value});setMessage("");};
          const suggestion=options.length>1 && !issue(k,options[0].value) &&
            (options[0].origins.length>options[1].origins.length || !!issue(k,options[1].value));
          return <div key={k} className={"min-w-0 rounded-xl "+(options.length>1?"border p-3 sm:col-span-2 "+(pending.includes(k)?"border-amber-300 bg-amber-50/50":"border-emerald-200"):"")}>
            <label className="text-sm font-semibold capitalize" htmlFor={"field-"+k}>{title}</label>
            {options.length>1 && <div className="my-2 flex flex-wrap gap-2">
              {options.map((o,i)=><button type="button" key={o.value} onClick={()=>edit(o.value)} aria-pressed={values[k]===o.value}
                className={"max-w-full rounded-xl border px-3 py-2 text-start text-sm "+(values[k]===o.value?"border-violet-600 bg-violet-100":"bg-white")}>
                <span dir="auto" className="block break-words">{o.value}</span>
                <span className="block break-words text-xs text-slate-600">{i===0&&suggestion?"Suggested · ":""}{o.origins.join(" / ")}</span></button>)}
              <button className={link} onClick={()=>edit("")}>Leave blank</button>
            </div>}
            <input id={"field-"+k} dir="auto" autoComplete="off" className={input+" mt-1"} value={edits[k]??values[k]??""}
              placeholder={pending.includes(k)?"Choose above or type a value":"Optional"} onChange={e=>edit(e.target.value)}/>
            <div className="mt-1 break-words text-xs text-slate-500">{options.length===1 && values[k]===options[0].value ? options[0].origins.join(" / ") :
              edits[k]!==undefined ? (values[k]?"Reviewed":"Left blank"):""}</div>
            <span className="text-xs text-amber-800">{issue(k,values[k]||"")}</span>
          </div>;
        })}
      </div>
      {(!stored||unlocked) && <div className="rounded-2xl bg-violet-50 p-4 text-sm">
        <button className={link} aria-expanded={saving} onClick={()=>{setSaving(!saving);setPassword("");setConfirm("");}}>{saving?"Cancel saving":stored?"Update saved profile":"Save selected fields for next time"}</button>
        {saving && <div className="mt-3 space-y-3">
          <p>Only checked fields are saved, encrypted in this browser. Keep your passphrase safe. It cannot be recovered. Clearing site data removes the profile.</p>
          <div className="flex flex-wrap gap-3">{Object.keys(values).map(k=><label key={k}><input type="checkbox" checked={selected.includes(k)}
            onChange={e=>setSelected(e.target.checked?[...selected,k]:selected.filter(s=>s!==k))}/> {k.replaceAll("_"," ")}</label>)}</div>
          <input className={input} type="password" autoComplete="new-password" placeholder="New passphrase (12+ characters)" value={password} onChange={e=>setPassword(e.target.value)}/>
          <input className={input} type="password" autoComplete="new-password" placeholder="Repeat passphrase" value={confirm} onChange={e=>setConfirm(e.target.value)}/>
          <button className={primary} disabled={!ready||!selected.some(k=>values[k])||password.length<12||password!==confirm} onClick={save}>{stored?"Replace saved profile":"Encrypt and save"}</button>
        </div>}
        {stored&&<button className="ml-4 text-rose-700" onClick={remove}>Delete saved profile</button>}
      </div>}
      <div className="flex items-center justify-between gap-2">
        <button className={link} onClick={()=>window.location.reload()}>Clear session</button>
        <button className={primary} disabled={!ready||saving} onClick={()=>proceed(values,confidence,docs.filter(d=>d.cv&&d.hash))}>Looks right →</button>
      </div>
    </fieldset>}
  </div>;
}
