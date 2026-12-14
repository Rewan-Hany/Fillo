"use client";
import {useEffect,useState} from "react";
import {Source} from "./profile";
import {Library,OpenLibrary,appendFiles,original,storage,unlockLibrary} from "./documents";

type Props={tab:string;docs:Source[];add:(s:Source[])=>void;disabled:boolean;working:(b:boolean)=>void};
const button="rounded-xl bg-indigo-700 px-4 py-2 text-sm font-semibold text-white disabled:opacity-40";
const field="min-w-0 flex-1 rounded-xl border px-3 py-2 text-sm";

export default function DocumentLibrary({tab,docs,add,disabled,working}:Props){
  const [db,setDb]=useState<Library>();
  const [session,setSession]=useState<OpenLibrary|null>(null);
  const [pass,setPass]=useState(""),[repeat,setRepeat]=useState("");
  const [selected,select]=useState<string[]>([]);
  const [note,message]=useState("");
  const [ready,setReady]=useState(false);
  useEffect(()=>{
    storage().then(value=>{setDb(value);setReady(true);})
      .catch(()=>message("Document storage is unavailable in this browser."));
  },[]);
  const [preview,show]=useState<{url:string;pdf:boolean;name:string}>();
  useEffect(()=>()=>{if(preview)URL.revokeObjectURL(preview.url);},[preview]);
  useEffect(()=>show(undefined),[tab]);
  function visible(item:Source){
    if(tab==="CVs")return item.cv;
    if(tab==="Certificates")return item.certificate;
    return true;
  }
  const available=docs.filter(d=>visible(d)&&d.file && d.hash && !session?.items.some(i=>i.hash===d.hash));
  const chosen=available.filter(d=>selected.includes(d.hash!));
  async function run(action:()=>Promise<void>,error="Could not save changes. Check browser storage or reload if another tab updated your library."){
    working(true);message("");
    try {await action();setPass("");setRepeat("");}
    catch {message(error);}
    finally {working(false);}
  }
  function save(){
    run(async()=>{
      const result=await appendFiles(db,session,chosen,pass);
      setDb(result.after);setSession(result.session);select([]);
      message("Saved in this browser. Reuse these files without uploading again.");
    });
  }
  function remove(index?:number){
    if(!db || !window.confirm(index===undefined?"Erase all saved CVs, documents and certificates from this browser?":"Delete this saved copy? Current review data stays until you clear the session."))return;
    run(async()=>{
      show(undefined);
      const records=index===undefined?[]:db.records.filter((_,i)=>i!==index);
      const after=records.length?{...db,records,revision:crypto.randomUUID()}:undefined;
      await storage({before:db.revision,after});
      setDb(after);
      setSession(after && session?{...session,items:session.items.filter((_,i)=>i!==index)}:null);
      message("Saved copy removed.");
    });
  }
  if(!db && !available.length && !note)return tab==="Workspace"?null:<p className="rounded-xl bg-slate-50 p-4 text-sm">No saved files yet.</p>;
  return <fieldset disabled={disabled||!ready} className="rounded-2xl border border-indigo-100 bg-indigo-50/50 p-4 text-sm">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h3 className="font-bold text-indigo-950">My documents {db && <span className="ml-1 rounded-lg bg-indigo-100 px-2 text-indigo-800">{db.records.length}</span>}</h3>
      {session && <button className="font-semibold text-indigo-700" onClick={()=>{show(undefined);setSession(null);message("");select([]);}}>Lock library</button>}
    </div>
    {db && !session ? <>
      <p className="mt-1 text-slate-600">Unlock saved files on this browser to reuse their extracted data.</p>
      <div className="mt-3 flex flex-wrap gap-2"><input type="password" autoComplete="off" className={field} placeholder="Library passphrase" value={pass} onChange={e=>setPass(e.target.value)}/>
      <button className={button} disabled={!pass} onClick={()=>run(async()=>setSession(await unlockLibrary(db,pass)),"Unable to unlock. Check the library passphrase.")}>Unlock documents</button></div>
      <button className="mt-3 text-xs text-rose-700" onClick={()=>remove()}>Erase saved library</button></> :
    <>
      {session?.items.map((item,index)=>{
        if(!visible(item))return null;
        const active=docs.some(d=>d.hash===item.hash);
        return <div key={item.hash} className="mt-3 flex flex-wrap items-center gap-3 rounded-xl border bg-white p-3">
          <div className="min-w-0 flex-1 basis-40"><div className="break-words font-semibold">{item.name}</div>
          <span className="text-xs text-slate-500">{item.certificate?"Certificate":item.cv?"CV":"Document"} · {Object.keys(item.fields).length} extracted fields</span></div>
          {!item.certificate&&<button className={button} disabled={active} onClick={()=>{message("");add([{...item,name:(docs.length+1)+" · "+item.name}]);}}>{active?"In review":"Use document"}</button>}
          <button className="font-semibold text-indigo-700" onClick={()=>run(async()=>{
            const file=await original(session.key,db!,index,item.name);
            const ext=item.name.split(".").pop()?.toLowerCase()||"";
            const type=ext==="pdf"?"application/pdf":ext==="webp"?"image/webp":ext==="png"?"image/png":"image/jpeg";
            show({name:item.name,pdf:ext==="pdf",url:URL.createObjectURL(file.slice(0,file.size,type))});
          },"Could not open preview.")}>View</button>
          <button className="text-indigo-700" onClick={()=>run(async()=>{
            const file=await original(session.key,db!,index,item.name);
            const anchor=document.createElement("a");anchor.download=file.name;
            const url=URL.createObjectURL(file);anchor.href=url;anchor.click();setTimeout(()=>URL.revokeObjectURL(url),30000);
          },"Unable to download the original file.")}>Download</button>
          <button className="text-rose-700" onClick={()=>remove(index)}>Remove</button>
        </div>;
      })}
      {session&&!session.items.some(visible)&&<p className="mt-3">No saved files in this category.</p>}
      {preview&&<div className="mt-3 rounded-xl bg-white p-3">
        <button className="float-right text-indigo-700" onClick={()=>show(undefined)}>Close preview</button>
        <strong>{preview.name}</strong>
        {preview.pdf?<iframe className="mt-2 h-[60vh] w-full" title={preview.name} src={preview.url}/>:<img className="mt-2 max-h-[60vh] w-full object-contain" alt={preview.name} src={preview.url}/>}
      </div>}
      {!!available.length && <div className="mt-2 space-y-2">
        <p className="text-slate-600">Keep selected originals and any extracted data, encrypted on this browser. Clearing site data or losing the passphrase means losing access.</p>
        {available.map(d=><label key={d.hash} className="block break-words"><input type="checkbox" className="mr-2" checked={selected.includes(d.hash!)}
          onChange={e=>select(e.target.checked?[...selected,d.hash!]:selected.filter(x=>x!==d.hash))}/>Keep {d.file?.name}</label>)}
        {!!chosen.length && <div className="flex flex-wrap gap-2">
          {!session && <><input className={field} type="password" autoComplete="new-password" value={pass} placeholder="Create library passphrase (12+)" onChange={e=>setPass(e.target.value)}/>
          <input className={field} type="password" autoComplete="new-password" value={repeat} placeholder="Confirm library passphrase" onChange={e=>setRepeat(e.target.value)}/></>}
          <button className={button} disabled={!session&&(pass.length<12||pass!==repeat)} onClick={save}>Save documents</button>
        </div>}
      </div>}
    </>}
    {note&&<p className="mt-2 font-medium text-indigo-900" role="status">{note}</p>}
  </fieldset>;
}
