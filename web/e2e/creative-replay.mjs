// Local UI rehearsal only. Never uses the customer site, billing or a real inference worker.
import {chromium} from "@playwright/test";
import {join} from "node:path";
import {writeFileSync,mkdirSync} from "node:fs";
import {editorChecks} from "./creative-checks.mjs";
const [,,port,mode,dir,archive,anchor]=process.argv;
const out=join(dir,mode);mkdirSync(out,{mode:0o700});
const browser=await chromium.launch({channel:"chrome",args:["--disable-gpu"]});
const studio=await browser.newPage({viewport:{width:1440,height:950},acceptDownloads:true});
studio.setDefaultTimeout(7500);
const file=n=>join(out,n),report={type:"CPU UI rehearsal",operations:[],downloads:[]};
studio.on("pageerror",err=>console.error(err.name,err.message));
studio.on("response",async r=>{if(r.status()>=400)console.log(r.status(),new URL(r.url()).pathname.slice(0,55),(await r.text()).slice(0,130))});
const checks=editorChecks({studio,report,file,log:console.log,mode,archive,anchor});
try{
  await studio.route("**/app/proxy/api/meta",async route=>{
    const response=await route.fetch(),json=await response.json();
    for(const m of json.models)m.state="ready";
    await route.fulfill({response,json});
  });
  await studio.goto("http://127.0.0.1:"+Number(port)+"/app/");
  await checks[mode==="create"?"create":"restore"]();
  writeFileSync(file("replay.json"),JSON.stringify(report,null,2));
}catch(e){
  await checks.shot("failed").catch(()=>{});
  console.log((await studio.locator(".screen").innerText()).slice(-450));
  throw e;
}finally{await browser.close()}
