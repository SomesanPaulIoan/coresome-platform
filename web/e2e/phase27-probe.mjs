// Only an approved signed single-purpose QA rental. The customer shell is never recorded.
import {readFileSync,writeFileSync} from "node:fs";
import {join,resolve,basename} from "node:path";
import {createHash} from "node:crypto";
import {expect} from "@playwright/test";
import assert from "node:assert/strict";

const hash=bytes=>createHash("sha256").update(bytes).digest("hex");
export function kit(){
  const file=resolve(process.env.CORESOME_QA_PROBE);
  const digest=process.env.CORESOME_QA_PROBE_SHA256;
  assert(basename(file)==="phase27.zip"&&/^[a-f0-9]{64}$/.test(digest)&&hash(readFileSync(file))===digest);
  return {file,digest};
}

export async function probe({page,studio,report,record,out,instance,wait,mine,campaign,endurance}){
  assert(instance?.workspace?.tools?.terminal&&instance.status==="READY");
  assert(report.signed&&report.launches===1&&!page.video()&&!studio.video());
  assert(["tide","glass","ember","snow","arc"].includes(campaign));
  const {file,digest}=kit();
  report.experiment_sha256=digest;
  const base=studio.url().split(/[?#]/)[0].replace(/\/$/,"");
  const download=async name=>{
    const params=new URLSearchParams({path:"/ComfyUI/output/"+name});
    const response=await studio.request.get(base+"/files/download?"+params,{maxRedirects:0,timeout:60000});
    try{
      if(response.ok())return await response.body();
      if(![404,502,503,504].includes(response.status()))throw new Error("Read access denied");
    }finally{await response.dispose()}
  };
  record("upload verified private QA bundle");
  await studio.locator('#app-tabs [data-view="inputs"]').evaluate(b=>b.click());
  await studio.locator("#files-picker").setInputFiles(file);
  const transfer=studio.locator("#transfer-panel .transfer-row").filter({hasText:"phase27.zip"});
  await expect(transfer).toContainText("Complete",{timeout:150000});
  record("open unrecorded QA shell");
  const action=page.locator(".workspace-action-stack").filter({hasText:"Open Terminal"});
  const [frame]=await Promise.all([page.context().waitForEvent("page"),action.locator(".workspace-action-secondary").click()]);
  await expect(frame.getByText("Secure shell connected",{exact:false}).first()).toBeVisible({timeout:50000});
  await page.goto("https://coresome.eu/docs/creator-studio-projects",{waitUntil:"domcontentloaded"});
  const path="/workspace/ComfyUI/input/phase27.zip";
  const limit=report.hardware_wizard?1200:endurance?900:540;
  const command="echo '"+digest+"  "+path+"' | sha256sum --check --status && timeout "+limit+" /usr/bin/python3 -I -B "+path+" "+campaign+
    (endurance?" --parallel-30":"");
  await frame.locator(".xterm-helper-textarea").focus();
  await frame.keyboard.insertText(command);
  await frame.keyboard.press("Enter");
  for(let i=0;i<limit/5+7;i++){
    await wait(5000);
    if(i%12===0)assert.equal((await mine())?.status,"READY");
    const result=await download("result.json");
    if(result){
      report.probe=JSON.parse(result);
      record("research worker returned");
      assert.equal(report.probe.state,"verified");
      const video=await download("review.mp4");
      assert(video&&hash(video)===report.probe.sha256);
      writeFileSync(join(out,"review.mp4"),video,{flag:"wx",mode:0o600});
      await frame.close();
      return;
    }
    if(!report.started){
      if(await download("started.json")){report.started=true;record("loading candidate models")}
      else if(i>=6)throw new Error("Missing QA worker confirmation");
    }else if(!report.load&&i%2===0){
      const loaded=await download("loaded.json");
      if(loaded){report.load=JSON.parse(loaded);record("processing Ridge on allocated CUDA hardware")}
    }
    if(report.load?.state==="measure"&&i%3===0){
      const samples=["motion-30-1","combined-uhd-1","combined-uhd-2"];
      const step=samples.find(name=>!report.progress?.[name]);
      if(step){
        const checkpoint=await download("trial-"+step+".json");
        if(checkpoint){
          const trial=JSON.parse(checkpoint).trials.at(-1);
          assert.equal(trial.name,step);
          (report.progress??={})[step]=trial.seconds;
          report.completedTrials=JSON.parse(checkpoint).trials;
          record("completed "+step);
        }
      }
    }else if(report.load&&report.load.state!=="measure"&&i%6===0){
      const step=[300,900,1095].find(n=>!report.progress?.[n]);
      if(step){
        const checkpoint=await download("at-"+step+".json");
        if(checkpoint){
          (report.progress??={})[step]=JSON.parse(checkpoint).timings[step];
          record("completed "+step+" output frames");
        }
      }
    }
    if(await frame.locator(".connection-state.disconnected").isVisible())throw new Error("Disconnected");
  }
  throw new Error("Probe deadline");
}
