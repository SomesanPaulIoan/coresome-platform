// Exercise the gated browser workflow against a local protocol fixture. No account or GPU.
import {chromium,expect} from "@playwright/test";
import {readFileSync} from "node:fs";
import {execFileSync} from "node:child_process";
import assert from "node:assert/strict";
const plan=readFileSync("docs/evidence/phase24-1/first-light-storyboard.json","utf8");
const options=JSON.parse(execFileSync("python3",["-c",`import json
from coresome.creator_capabilities import A14B, studio_controls
print(json.dumps(studio_controls(A14B,storyboard=True,voices=[])))`]));
const base="/workspace/"+"1".repeat(32);
const browser=await chromium.launch({channel:"chrome",args:["--disable-gpu"]});
try{
for(const width of [390,1440]){
 const page=await browser.newPage({viewport:{width,height:900}});
 const problems=[],digest="a".repeat(64),calls=[];
 let project;
 page.on("pageerror",e=>problems.push(e.message));
 page.on("dialog",d=>d.accept());
 await page.route("**/*",route=>{
  const req=route.request(),u=new URL(req.url()),p=u.pathname.slice(base.length+1),send=json=>route.fulfill({json});
  if(u.origin!=="http://localhost")return route.abort();
  if(p.endsWith("/meta"))return send({kind:"comfyui",name:"Creator Studio",profile:"video",creator_studio:{...options,project_portability:true,video_extension:true},
   selected_model_id:"wan22-t2v-a14b-fp8",upstream_healthy:true,workflows:["text_to_video"],models:[{id:"wan22-t2v-a14b-fp8",name:options.name,state:"ready",workflows:["text_to_video"]}]});
  if(p.endsWith("/queue"))return send({jobs:[],projects:[]});
  if(p.endsWith("/storyboard/validate")){
   const data=req.postDataJSON().plan;
   execFileSync("python3",["-c",`from coresome.creator_storyboard import validate
import json,sys
validate(json.load(sys.stdin),8,[3.0625])`],{input:JSON.stringify(data)});
   return send(data);
  }
  if(p.endsWith("/projects/save")){
   project={...req.postDataJSON(),id:"first-light",version:1};return send(project);
  }
  if(p.endsWith("/projects/first-light"))return send(project);
  if(p.endsWith("/projects/copy"))return send({...project,id:"copy",exports:[
    {id:"imported",kind:"assembly",finished_at:null,settings:{title:"Prior delivery"},
     output:{width:832,height:468,frames:49,fps:16,bytes:1024,url:"api/creator/media/imported/video",filename:"delivery.mp4"}}
   ]});
  if(p.endsWith("/uploads/init"))return send({offset:0});
  if(p.includes("/uploads/") && req.method()==="PUT")return send({offset:72,finalized:true,entry:{name:"scene.csproject"}});
  if(p.includes("/portable/")){
   const operation=p.split("/").pop(),data=req.postDataJSON();
   calls.push(operation);
   assert(!("seal" in data));
   if(operation==="prepare")return send({digest,files:1,bytes:1024});
   assert.equal(data.digest,digest);
   if(operation==="export")return send({filename:"project-"+digest+".csproject",bytes:1024});
   if(operation==="inspect")return send({title:"First light",scenes:width===390?1:8,bytes:1024,notices:["Check source references."]});
   assert.equal(data.confirm,true);return send({id:"copy",existing:false});
  }
  if(!p||/^[a-z-]+\.js$|^brand\/[a-z.-]+\.svg$/.test(p))return route.fulfill({path:"gateway/static/"+(p||"application.html")});
  if(req.method()!=="GET")problems.push(p);
  return send({workspaces:[],files:[],entries:[]});
 });
 await page.goto("http://localhost"+base+"/");
 const $=id=>page.locator("#creator-"+id);
 await $("studio-mode").click();
 await $("project-title").fill("First light");
 await $("project-canvas").getByRole("button",{name:"16:9 HD 720p landscape"}).click();
 await $("storyboard").locator("summary").click();
 await $("story-template").selectOption("tracking");
 assert(await $("story-template").evaluate(select=>{
  const style=getComputedStyle(select),context=document.createElement("canvas").getContext("2d");
  context.font=style.fontWeight+" "+style.fontSize+" "+style.fontFamily;
  const usable=select.clientWidth-parseFloat(style.paddingLeft)-parseFloat(style.paddingRight)-24;
  return context.measureText(select.selectedOptions[0].text).width<=usable;
 }),"Tracking format must fit next to the picker arrow");
 await $("story-json").fill(plan);
 await $("import-story").click();
 await expect(page.locator(".creator-shot")).toHaveCount(8);
 await page.locator('[data-tool="creator-project-title"]').click();
 await $("transfer").locator("summary").click();
 await $("transfer-export").click();
 await expect($("transfer-status").getByRole("link")).toHaveAttribute("download","project-"+digest+".csproject");
 assert.equal(project.scenes.length,8);
 assert(project.scenes.every(s=>s.length===49&&s.reference_strategy==="none"&&s.negative_prompt.includes("drone")));
 const upload=buffer=>$("transfer-file").setInputFiles({name:"scene.csproject",mimeType:"application/octet-stream",buffer});
 await upload(Buffer.from("invalid"));
 await expect($("transfer-status")).toContainText("Choose a supported");
 await upload(Buffer.from("CORESP01"+digest));
 await expect($("transfer-status")).toContainText("Check source references.");
 await expect($("transfer-status")).toContainText(width===390?"1 scene ·":"8 scenes ·");
 assert.deepEqual(calls,["prepare","export","inspect"]);
 await $("transfer-confirm").click();
 await expect.poll(()=>calls.join("/")).toBe("prepare/export/inspect/import");
 await expect($("exports").locator('option[value="imported"]')).toHaveText("Imported MP4");
 await page.locator("#audio-tool").click();
 await $("exports").selectOption("imported");
 await expect($("preview-details")).toContainText("Imported MP4");
 await expect($("preview-actions").getByRole("button",{name:"Extend video"})).toHaveCount(0);
 assert.deepEqual(problems,[]);
 await page.close();
 console.log(width,"px, eight storyboard shots and explicit import confirmation passed");
}
}finally{await browser.close()}
