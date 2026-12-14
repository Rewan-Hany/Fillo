"use client";
import {useEffect,useState} from "react";
import {Source,Values} from "./profile";

export const kinds=["General form","Job","Internship"] as const;
type Kind=typeof kinds[number];
export type Opportunity={kind:Kind; title:string; requirements:string; cv:string;listing?:string;notice?:string};
export const blank:Opportunity={kind:"General form",title:"",requirements:"",cv:""};
type Entry={id:string;kind:Kind;title:string;at:number;confirmed:boolean;cvs:string[];filled:number;match?:number;url?:string};
const prefix="fillo.activity.v1.";
const normalize=(s:string)=>s.normalize("NFKC").toLowerCase().replace(/[\u064B-\u065F]/g,"").replace(/\s+/g," ").trim();

export function coverage(op:Opportunity,docs:Source[],profile:Values){
  const cv=docs.find(d=>d.hash===op.cv) || docs[0];
  const evidence=normalize(cv?(cv.text||Object.values(cv.fields).join("\n")):
    [profile.skills,profile.experience,profile.summary,profile.education].filter(Boolean).join("\n"));
  const skills=Array.from(new Set(op.requirements.split(/[,،;\n؛]+/).map(normalize).filter(s=>/[\p{L}\p{N}]/u.test(s))));
  const found:string[]=[],missing:string[]=[];
  for(const s of skills){
    const escaped=s.replace(/[.*+?^${}()|[\]\\]/g,"\\$&");
    const match=new RegExp("(^|[^\\p{L}\\p{N}_+#])"+escaped+"(?![\\p{L}\\p{N}_+#])","u").test(evidence);
    (match?found:missing).push(s);
  }
  const score=skills.length && evidence && op.kind!=="General form"?Math.round(100*found.length/skills.length):undefined;
  return {found,missing,score,evidence:!!evidence,cv};
}

export function MatchPanel({op,change,docs,profile}:{op:Opportunity;change:(o:Opportunity)=>void;docs:Source[];profile:Values}){
  const [reading,setReading]=useState(false);
  async function read(){
    setReading(true);
    try{
      const res=await fetch("/listing",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({url:op.listing})});
      const data=await res.json();
      if(!res.ok)throw Error(data.error);
      change({...op,requirements:data.skills.join(", "),title:op.title||data.title,notice:"Skills detected. Review the list below for optional or missing skills."});
    }catch(e){change({...op,notice:e instanceof Error?e.message:"Could not read listing."});}
    finally{setReading(false);}
  }
  const {found,missing,score,cv,evidence}=coverage(op,docs,profile);
  return <fieldset disabled={reading} className="mb-6">
    <h2 className="mb-3 text-xl font-bold">What are you applying for?</h2>
    <div className="flex flex-wrap gap-2">{kinds.map(k=><button key={k} aria-pressed={op.kind===k}
      className={"rounded-xl px-4 py-2 text-sm font-semibold "+(op.kind===k?"bg-indigo-700 text-white":"bg-slate-100 text-slate-700")}
      onClick={()=>change({...op,kind:k})}>{k}</button>)}</div>
    {op.kind!=="General form" && <div className="mt-4 grid gap-4 rounded-2xl border border-indigo-100 bg-indigo-50/50 p-4 sm:grid-cols-5">
      <div className="space-y-3 text-sm sm:col-span-3">
        <label className="block font-semibold">Job or internship link
          <input type="url" className="mt-1 w-full rounded-xl border p-2.5 font-normal" value={op.listing||""} placeholder="https://company.com/careers/..." onChange={e=>change({...op,listing:e.target.value,notice:"",requirements:op.notice?"":op.requirements,title:op.notice?"":op.title})}/></label>
        <button type="button" disabled={!op.listing?.trim()||reading} className="rounded-xl bg-indigo-700 px-4 py-2.5 font-semibold text-white disabled:opacity-50" onClick={read}>{reading?"Reading listing…":"Get skills & match"}</button>
        {op.notice&&<p role="status" className="text-sm text-indigo-900">{op.notice}</p>}
        <label className="block font-semibold">Position or company
          <input className="mt-1 w-full rounded-xl border p-2.5 font-normal" dir="auto" placeholder="Optional · saved in local history" value={op.title} onChange={e=>change({...op,title:e.target.value})}/></label>
        {docs.length>1 && <label className="block font-semibold">Compare against
          <select className="mt-1 w-full rounded-xl border p-2 font-normal" value={cv?.hash} onChange={e=>change({...op,cv:e.target.value})}>
            {docs.map(d=><option key={d.hash} value={d.hash}>{d.name}</option>)}</select></label>}
        <label className="block font-semibold">Detected skills · editable
          <textarea dir="auto" className="mt-1 w-full rounded-xl border p-3 font-normal" rows={3} placeholder="Paste skills separated by commas or new lines" value={op.requirements} onChange={e=>change({...op,requirements:e.target.value})}/></label>
        <p className="text-xs leading-5 text-slate-600">Check the list before relying on this score. We check exact mentions in the extracted text of {cv?.name||"your reviewed profile"}. CV text is limited to the first 8,000 characters. Each distinct skill counts equally. This measures coverage, not hiring chances.</p>
      </div>
      <div aria-live="polite" className="flex min-w-0 flex-col items-center justify-center rounded-xl bg-white p-4 text-center sm:col-span-2">
        <h3 className="text-sm font-bold text-indigo-950">Skill match</h3>
        <div className="my-3 grid h-28 w-28 place-items-center rounded-full" style={{background:"conic-gradient(#4f46e5 "+(score??0)+"%,#edf0f7 0)"}}>
          <strong className="grid h-24 w-24 place-items-center rounded-full bg-white text-2xl">{score===undefined?"—":score+"%"}</strong>
        </div>
        {score===undefined?<p className="text-sm text-slate-500">{evidence?"Add required skills to compare":"Add CV text or skills first"}</p>:<>
          <p className="text-sm font-semibold">{found.length} of {found.length+missing.length} skills found</p>
          {found.length>0&&<p className="mt-2 w-full break-words text-xs text-emerald-800">Found · {found.join(", ")}</p>}
          {missing.length>0&&<p className="mt-2 w-full break-words text-xs text-amber-800">Not found · {missing.join(", ")}</p>}
        </>}
      </div>
    </div>}
  </fieldset>;
}

function read(){
  return Object.keys(localStorage).filter(k=>k.startsWith(prefix))
    .map(k=>JSON.parse(localStorage.getItem(k)!) as Entry).filter(Boolean).sort((a,b)=>b.at-a.at);
}

export function useActivity(){
  const [entries,set]=useState<Entry[]>([]);
  const [warning,warn]=useState("");
  useEffect(()=>{
    function refresh(){try{set(read());}catch{warn("Activity storage is unavailable.");}}
    refresh();window.addEventListener("storage",refresh);
    return ()=>window.removeEventListener("storage",refresh);
  },[]);
  function write(item:Entry){
    try{localStorage.setItem(prefix+item.id,JSON.stringify(item));set(read());warn("");}
    catch{warn("Could not save activity in this browser.");}
  }
  function record(op:Opportunity,cvs:Source[],profile:Values,filled:number,url?:string){
    if(!filled)return "";
    const id=crypto.randomUUID();
    write({id,url,kind:op.kind,title:op.kind==="General form"?"":op.title.trim(),at:Date.now(),confirmed:false,
      cvs:cvs.map(d=>d.hash!),filled,match:coverage(op,cvs,profile).score});
    return id;
  }
  function toggle(entry:Entry){write({...entry,confirmed:!entry.confirmed});}
  function clear(){
    if(!window.confirm("Clear counts and activity from this browser? Saved files and profiles will stay."))return;
    try{entries.forEach(e=>localStorage.removeItem(prefix+e.id));set(read());}
    catch{warn("Could not clear activity.");}
  }
  return {entries,warning,record,toggle,clear};
}
type Activity=ReturnType<typeof useActivity>;
export function ConfirmApplication({entry,activity}:{entry?:Entry;activity:Activity}){
  if(!entry || entry.kind==="General form")return null;
  return <button className={"rounded-lg px-3 py-2 text-xs font-bold "+(entry.confirmed?"bg-emerald-50 text-emerald-800":"bg-indigo-100 text-indigo-800")}
    onClick={()=>activity.toggle(entry)}>{entry.confirmed?"Applied · Undo":"I submitted this application"}</button>;
}

export function Dashboard({activity,history=false,filter,navigate}:{activity:Activity;history?:boolean;filter:string;navigate:(dest:string,kind:string)=>void}){
  const {entries,warning,clear}=activity;
  const shown=filter?entries.filter(e=>e.confirmed&&e.kind===filter):entries;
  const applied=(kind:Kind)=>entries.filter(e=>e.kind===kind&&e.confirmed).length;
  const stats=[["CVs used",new Set(entries.flatMap(e=>e.cvs)).size],["Forms filled",entries.length],["Jobs applied",applied("Job")],["Internships applied",applied("Internship")]];
  return <section className="overview mb-5 rounded-3xl bg-slate-950 p-5 text-white shadow-lg sm:p-6">
    <div className="flex flex-wrap items-center justify-between gap-2"><h2 className="text-lg font-bold">My applications</h2><span className="text-xs text-indigo-200">This browser · All time</span></div>
    <div className="my-4 grid grid-cols-2 gap-3 sm:grid-cols-4">{stats.map(([name,value],i)=>
      <button key={name} onClick={()=>navigate(i===0?"CVs":"Forms",i===2?"Job":i===3?"Internship":"")}
        className="relative rounded-2xl border border-white/10 bg-white/5 p-3 text-left hover:bg-white/15 sm:p-4">
        <svg className="absolute right-3 top-4 h-6 w-6 text-indigo-200" viewBox="0 0 24 24" stroke="currentColor" strokeWidth="1.6" fill="none" strokeLinejoin="round" strokeLinecap="round" aria-hidden="true">
          <path d={["M5 2h10l4 4v16H5ZM14 2v6h5M8 12h8M8 16h5","M6 3h12v18H6ZM9 8h6M9 12h6M9 16h3","M2 7h20v13H2ZM8 7V4h8v3M2 11l10 3 10-3M12 13v3","M1 9l11-6 11 6-11 6ZM5 11v6q7 6 14 0v-6M22 10v7"][i]}/>
        </svg>
        <strong className="block text-3xl font-bold tracking-tight text-teal-200">{value}</strong>
        <span className="text-xs sm:text-sm text-slate-200">{name}</span>
      </button>)}</div>
    <details key={String(history)+filter} open={history}><summary className="cursor-pointer text-sm font-semibold text-indigo-200">Activity history</summary>
      <p className="mt-3 text-xs leading-5 text-slate-300">Local history starts here. Each fill with at least one successful field counts once. CVs are counted by distinct file content. Confirm applications only after submitting them yourself. Saved form links and history are visible without unlocking your files.</p>
      {filter&&<button className="mt-3 text-sm underline" onClick={()=>navigate("Forms","")}>{filter} applications · Show all forms</button>}
      {!shown.length && <p className="mt-3 text-sm">{filter?"No confirmed applications here yet.":"No forms filled yet."}</p>}
      {shown.map(e=><div key={e.id} className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-white/10 pt-3">
        <div className="min-w-0"><div className="break-words text-sm font-semibold">{e.title||e.kind}</div>
        <div className="text-xs text-slate-300">{new Date(e.at).toLocaleString()} · {e.kind} · {e.filled} fields {e.match!==undefined&&" · "+e.match+"% skills"}</div></div>
        {e.url&&/^https?:\/\//i.test(e.url)&&<a className="text-sm underline text-teal-200" target="_blank" rel="noopener noreferrer" href={e.url}>Open form ↗</a>}
        <ConfirmApplication entry={e} activity={activity}/></div>)}
      {!filter&&!!entries.length&&<button className="mt-4 text-xs text-rose-200 underline" onClick={clear}>Clear activity</button>}
    </details>
    {warning&&<p role="alert">{warning}</p>}
  </section>;
}
