import {derive, Source} from "./profile";

type Block = {iv: Uint8Array; data: ArrayBuffer};
type RecordFile = {id: string; meta: Block; bytes: Block};
export type Library = {revision: string; salt: Uint8Array; records: RecordFile[]};
export type OpenLibrary = {key: CryptoKey; items: Source[]};

export async function fingerprint(file: File) {
  const digest = await crypto.subtle.digest("SHA-256", await file.arrayBuffer());
  return Array.from(new Uint8Array(digest), b=>b.toString(16).padStart(2,"0")).join("");
}

// A revision check inside the write transaction prevents stale tabs overwriting changes.
export function storage(update?: {before?: string; after?: Library}): Promise<Library|undefined> {
  return new Promise((resolve,reject)=>{
    const request=indexedDB.open("fillo.documents",1);
    request.onupgradeneeded=()=>request.result.createObjectStore("library");
    request.onerror=()=>reject(request.error);
    request.onsuccess=()=>{
      const db=request.result;
      const tx=db.transaction("library",update?"readwrite":"readonly");
      const store=tx.objectStore("library");
      const read=store.get("files");
      read.onsuccess=()=>{
        if (!update) return;
        if (read.result?.revision!==update.before) {tx.abort();return;}
        if (update.after) store.put(update.after,"files");
        else store.delete("files");
      };
      tx.oncomplete=()=>{db.close();resolve(update?update.after:read.result);};
      tx.onabort=()=>{db.close();reject(tx.error || Error("Library changed"));};
    };
  });
}

const encoder = new TextEncoder();
async function encrypt(key:CryptoKey, id:string, payload:ArrayBuffer):Promise<Block> {
  const iv=crypto.getRandomValues(new Uint8Array(12));
  const data=await crypto.subtle.encrypt({name:"AES-GCM",iv,additionalData:encoder.encode(id)},key,payload);
  return {iv,data};
}
function decrypt(key:CryptoKey,id:string,block:Block) {
  return crypto.subtle.decrypt({name:"AES-GCM",iv:block.iv,additionalData:encoder.encode(id)},key,block.data);
}
export async function unlockLibrary(db:Library,password:string):Promise<OpenLibrary> {
  const key=await derive(password,db.salt);
  const items=await Promise.all(db.records.map(async r=>{
    const raw=await decrypt(key,r.id+"/meta",r.meta);
    return JSON.parse(new TextDecoder().decode(raw)) as Source;
  }));
  return {key,items};
}
export async function original(key:CryptoKey,db:Library,index:number,name:string) {
  const r=db.records[index];
  return new File([await decrypt(key,r.id+"/file",r.bytes)],name,{type:"application/octet-stream"});
}
export async function appendFiles(db:Library|undefined,session:OpenLibrary|null,files:Source[],password:string) {
  if(db && !session) throw Error("Locked");
  const salt=db?.salt || crypto.getRandomValues(new Uint8Array(16));
  const key=session?.key || await derive(password,salt);
  const records=[...(db?.records||[])],items=[...(session?.items||[])];
  for(const {file,...source} of files){
    if(!file || !source.hash || items.some(i=>i.hash===source.hash)) continue;
    const item={...source,name:file.name};
    const id=crypto.randomUUID();
    const meta=await encrypt(key,id+"/meta",encoder.encode(JSON.stringify(item)).buffer);
    const bytes=await encrypt(key,id+"/file",await file.arrayBuffer());
    items.push(item); records.push({id,meta,bytes});
  }
  const after={revision:crypto.randomUUID(),salt,records};
  await storage({before:db?.revision,after});
  return {after,session:{key,items}};
}
