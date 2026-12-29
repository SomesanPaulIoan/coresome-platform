// Hardware research only. Never invoke this in the editor acceptance run.
// A new single-purpose QA deployment uses its own ordinary customer shell.
// The only reads are files produced specifically for this test.
import {readFileSync,writeFileSync} from "node:fs";
import {join,resolve} from "node:path";
import {expect} from "@playwright/test";
import assert from "node:assert/strict";

export async function technicalProbe({page,studio,report,record,out,instance,wait,mine}){
  assert(instance?.workspace?.tools?.terminal && instance.status==="READY");
  assert(report.signed && report.launches===1 && [4,5].includes(report.count));
  assert(!page.video() && !studio.video());
  record("import native research reference");
  await studio.locator(".cut-nav").getByRole("button",{name:"Media",exact:true}).click();
  await studio.locator(".cut-left").getByLabel("Import media",{exact:true}).setInputFiles(
    resolve("docs/evidence/phase22/wan-native/1280x720-49/sample.mp4"));
  await expect(studio.locator(".cut-left").getByRole("button",{name:"Add to timeline",exact:true}).first()).toBeVisible({timeout:60000});
  // Check the production editor separately from inference research. No
  // generation is submitted. The worker below cannot enable a profile.
  const left=studio.locator(".cut-left"), monitor=studio.locator(".cut-monitor");
  const button=(root,name)=>root.getByRole("button",{name,exact:true}).first();
  const select=name=>left.getByRole("combobox",{name,exact:true});
  await button(left,"Add to timeline").click();
  await expect(studio.locator("#creator-save-state")).toHaveText("Saved",{timeout:30000});
  await button(monitor,"Continue this shot").click();
  await expect(select("Generation model")).toHaveValue("wan22-i2v-a14b-fp8");
  await expect(left.locator(".cut-source small")).toContainText("Frame 49",{timeout:35000});
  await expect(left.locator(".cut-adapt")).toContainText("Imported video");
  await expect(left.getByLabel("Fit entire frame")).not.toBeChecked();
  await studio.screenshot({path:join(out,"production-fit.png")});
  await button(left,"Preview reference frame").click();
  await expect(studio.getByRole("dialog")).toContainText("Frame 49 of 49");
  await studio.screenshot({path:join(out,"production-preview.png")});
  await studio.keyboard.press("Escape");
  await select("Reference frame").selectOption("replace");
  await studio.locator(".grip-left").press("Home");
  await expect(button(left,"Upload image")).toBeVisible();
  await studio.screenshot({path:join(out,"production-uploader.png")});
  report.production_editor=true;
  const base=studio.url().split(/[?#]/)[0].replace(/\/$/,"");
  const download=async file=>studio.request.get(base+"/files/download?"+new URLSearchParams({path:"/ComfyUI/output/"+file}),{maxRedirects:0,timeout:60000});
  const pull=async file=>{
    const response=await download(file);
    try{if(response.ok())return await response.json();}finally{await response.dispose();}
  };
  record("open unrecorded QA shell");
  const action=page.locator(".workspace-action-stack").filter({hasText:"Open Terminal"});
  const [frame]=await Promise.all([page.context().waitForEvent("page"),action.locator(".workspace-action-secondary").click()]);
  await expect(frame.getByText("Secure shell connected",{exact:false}).first()).toBeVisible({timeout:50000});
  // Leave the instance dashboard so its metrics refresh cannot compete
  // with the active editor while a long native profile is being timed.
  await page.goto("https://coresome.eu/docs/creator-studio-projects",{waitUntil:"domcontentloaded"});
  const input=frame.locator(".xterm-helper-textarea");
  const source=readFileSync(resolve("scripts/phase25_4/native_probe.py"),"utf8");
  const command="/usr/bin/python3 -I -B -c 'exec("+JSON.stringify(source)+")'";
  assert(!source.includes("'") && Buffer.byteLength(command)<4000);
  await input.focus();
  await frame.keyboard.insertText(command);
  await frame.keyboard.press("Enter");
  for(let i=0;i<185;i++){
    await wait(10000);
    if(i%12===0)assert.equal((await mine())?.status,"READY");
    const result=await pull("result.json");
    if(!result&&await frame.locator(".connection-state.disconnected").isVisible()){
      throw new Error("Research session ended without a measured result");
    }
    if(result){
      report.probe=result;
      record("research worker returned");
      if(result.state==="decoded"){
        const video=await download("probe.png");
        assert(video.ok());
        writeFileSync(join(out,"probe.png"),await video.body(),{flag:"wx"});
        await video.dispose();
      }
      return;
    }
    if(!report.probe_request){
      report.probe_request=await pull("started.json");
      if(report.probe_request)record("measuring 1280 × 720 I2V");
      else if(i>=4)throw new Error("Missing QA worker confirmation");
    }
  }
  throw new Error("Native sample deadline");
}
