import {lookup} from "node:dns/promises";
import {get} from "node:https";
import ipaddr from "ipaddr.js";
import {parse} from "node-html-parser";

async function download(url:URL, signal:AbortSignal, redirects=0):Promise<string>{
  if(redirects>4 || url.protocol!=="https:" || url.username || url.password || url.port || url.hostname.includes(":")) throw Error();
  const addresses=await lookup(url.hostname,{all:true,family:4});
  if(!addresses.length || addresses.some(a=>ipaddr.parse(a.address).range()!=="unicast"))throw Error();
  // Connect directly to the verified address and verify TLS against the original host.
  return new Promise((resolve,reject)=>{
    get({hostname:addresses[0].address,servername:url.hostname,agent:false,signal,
      path:url.pathname+url.search,headers:{host:url.hostname,Accept:"text/html","User-Agent":"Fillo/1.0"}},res=>{
      res.on("error",reject);
      const code=res.statusCode||0;
      if([301,302,303,307,308].includes(code)&&res.headers.location){
        res.destroy();
        try{resolve(download(new URL(res.headers.location,url),signal,redirects+1));}catch{reject(Error());}
        return;
      }
      if(code!==200 || !res.headers["content-type"]?.includes("text/html")){res.destroy();reject(Error());return;}
      const chunks:Buffer[]=[];
      let bytes=0;
      res.on("data",chunk=>{
        bytes+=chunk.length;
        if(bytes>3000000){res.destroy();reject(Error());return;}
        chunks.push(chunk);
      });
      res.on("end",()=>resolve(Buffer.concat(chunks).toString("utf8")));
    }).on("error",reject);
  });
}

const terms=("Distributed Systems|AI coding tools|Debugging|Relational Databases|Ruby on Rails|Python|JavaScript|TypeScript|SQL|Java|C++|C#|.NET|PHP|GoLang|Kotlin|Swift|Dart|Ruby|Rust|HTML|CSS|React|React Native|Angular|Vue.js|Node.js|Next.js|Express.js|Django|Flask|FastAPI|Laravel|Spring Boot|Flutter|Android|iOS|REST APIs|GraphQL|Git|GitHub|Docker|Kubernetes|Linux|AWS|Azure|GCP|Terraform|CI/CD|PostgreSQL|MySQL|MongoDB|Redis|Oracle|Pandas|NumPy|Power BI|Tableau|Excel|Word|PowerPoint|Microsoft Office|Google Sheets|Data Analysis|Data Visualization|Machine Learning|Deep Learning|NLP|PyTorch|TensorFlow|Scikit-learn|Statistics|Figma|Photoshop|Illustrator|InDesign|AutoCAD|Revit|SolidWorks|UI/UX|Graphic Design|Video Editing|SEO|SEM|Google Ads|Google Analytics|Digital Marketing|Social Media|Content Creation|Copywriting|Sales|Customer Service|CRM|SAP|Accounting|Financial Analysis|Project Management|Agile|Scrum|Jira|Testing|Selenium|Communication|Teamwork|Problem Solving|Leadership|Time Management|Critical Thinking|English|Arabic|German|French|تحليل البيانات|التسويق الرقمي|التصميم الجرافيكي|التواصل|العمل الجماعي|إدارة الوقت|حل المشكلات|إدارة المشاريع|خدمة العملاء|المحاسبة|اللغة الإنجليزية").split("|");
const matcher=new RegExp("(?<![\\p{L}\\p{N}_+#])(?:"+terms.sort((a,b)=>b.length-a.length).map(t=>t.replace(/[.+]/g,"\\$&")).join("|")+")(?![\\p{L}\\p{N}_+#])","giu");

export function extract(html:string){
  const root=parse(html);
  const jobs:any[]=[];
  for(const tag of root.querySelectorAll('script[type="application/ld+json"]')){
    try{
      const data=JSON.parse(tag.rawText);
      for(const obj of [data].flat()){
        for(const item of [obj,...(Array.isArray(obj?.["@graph"])?obj["@graph"]:[]),obj?.mainEntity]){
          if([item?.["@type"]].flat().includes("JobPosting"))jobs.push(item);
        }
      }
    }catch{}
  }
  if(jobs.length>1)throw Error("Multiple jobs");
  const job=jobs[0];
  root.querySelectorAll("script,style,nav,footer,noscript,aside,form").forEach(e=>e.remove());
  const title=String(job?.title||root.querySelector("h1")?.text||"").trim().slice(0,140);
  const explicit=[job?.skills].flat().flatMap(x=>typeof x==="string"?parse(x).text.split(/[,;،\n|]/):[])
    .map(x=>x.trim()).filter(x=>x.length>1&&x.length<=45&&x.split(/\s+/).length<=4);
  const desc=[job?.qualifications,job?.experienceRequirements,job?.description,job?.skills].flat().filter(x=>typeof x==="string").join("\n");
  const text=(desc?parse(desc):root.querySelector("article,main")||root).structuredText;
  const lines=text.split(/\n/).map(l=>l.trim()).filter(Boolean);
  const required=/^(?:job requirements|skills required|required skills|requirements|skills|(?:minimum |basic |required )?qualifications|what you(?:.ll| will) bring|what you(?:'ll|’ll) need|what we.re looking for|المهارات المطلوبة|متطلبات الوظيفة|الشروط|المتطلبات|المؤهلات)/i;
  const stop=/^(?:helpful but not required|about the team|preferred|bonus|nice.to.have|benefits|perks|about us|responsibilities|apply now|what we offer|المميزات|يفضل|المزايا|المهام)/i;
  let active=!lines.some(l=>required.test(l));
  const skills=new Map<string,string>();
  for(const s of explicit)skills.set(s.toLowerCase(),s);
  for(const line of lines){
    if(stop.test(line))active=false;
    if(required.test(line))active=true;
    if(!active)continue;
    if(/\bGo\b/.test(line)&&/backend|services|production|language|experience|programming|developer/i.test(line))skills.set("go","Go");
    for(const s of line.split(/\b(?:helpful but not required|nice.to.have|preferred skills|bonus points)\b/i)[0].match(matcher)||[])skills.set(s.toLowerCase(),s);
  }
  return {title,skills:[...skills.values()].slice(0,80)};
}

export async function readListing(value:string){
  const url=new URL(value.includes("://")?value:"https://"+value);
  return extract(await download(url,AbortSignal.timeout(12000)));
}
