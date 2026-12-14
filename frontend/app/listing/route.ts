import {readListing} from "./read";
export async function POST(request:Request){
  try{
    if(!request.headers.get("content-type")?.includes("application/json"))throw Error();
    const {url}=await request.json();
    if(typeof url!=="string"||!url.trim()||url.length>3000)throw Error();
    const result=await readListing(url.trim());
    if(result.skills.length)return Response.json(result);
    return Response.json({error:"No skills detected. Check the listing or add skills below."},{status:422});
  }catch{
    return Response.json({error:"Could not read this listing. Use a public HTTPS link to one job, or add skills below."},{status:422});
  }
}
