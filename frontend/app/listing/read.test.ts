import {strict as assert} from "node:assert";
import {test} from "node:test";
import {extract,readListing} from "./read";

test("required skills and optional extras",()=>{
  const job=extract("<main><h1>Engineer</h1><h2>What you’ll bring</h2><p>Go backend services, Docker and Kubernetes</p><p>Helpful but not required: Ruby</p></main>");
  assert.deepEqual(job.skills,["Go","Docker","Kubernetes"]);
});
test("structured data, Arabic headings and unlisted skills",()=>{
  const data={"@type":"JobPosting",title:"Analyst",skills:["Metabase"],description:"<h2>المهارات المطلوبة</h2><p>تحليل البيانات، SQL</p><h2>المميزات</h2><p>Excel</p>"};
  assert.deepEqual(extract('<script type="application/ld+json">'+JSON.stringify(data)+'</script>').skills,["Metabase","تحليل البيانات","SQL"]);
});
test("no fabricated matches",()=>assert.deepEqual(extract("<main>Sign in</main>").skills,[]));
test("local URLs are rejected",async()=>{
  for(const url of ["http://example.org","https://127.0.0.1","https://[::1]","https://10.0.0.1"])await assert.rejects(readListing(url));
});
