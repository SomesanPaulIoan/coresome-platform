import {chromium,expect} from "@playwright/test";
import {join} from "node:path";
import assert from "node:assert/strict";
const [port,dir,w,id]=process.argv.slice(2);
const width=+w,mobile=width<800,height=mobile?844:960;
const root="http://127.0.0.1:"+port+"/app/";
const browser=await chromium.launch({channel:"chrome",args:["--disable-gpu"]});
const context=await browser.newContext({viewport:{width,height},recordVideo:{dir,size:{width,height}}});
const page=await context.newPage(), errors=[];
page.on("pageerror",e=>errors.push(e.message));
page.setDefaultTimeout(12000);
const room=page.locator(".cut"), button=(name,area=room)=>area.getByRole("button",{name,exact:true}).first();
const sound=async()=>(await (await page.request.get(root+"proxy/api/creator/projects/"+id)).json()).timeline.clips.find(c=>c.track==="music");
try{
  await page.addInitScript(({id,mobile})=>{
    sessionStorage.setItem("creator:/app:project",id);
    localStorage.setItem("coresome-theme-preference",mobile?"light":"dark");
  },{id,mobile});
  await page.goto(root);await room.waitFor();
  if(mobile)await page.getByLabel("Editing tool").selectOption({label:"Assets"});
  else await button("Assets",page.locator(".cut-nav")).click();
  await button("Add audio",room.locator(".cut-asset").filter({hasText:"shore.wav"})).click();
  await expect.poll(async()=>(await sound())?.duration).toBe(840);
  if(await button("Timeline").getAttribute("aria-pressed")!=="true")await button("Timeline").click();
  const summary=room.getByText("Fit the music ending",{exact:true});
  if(mobile&&!await summary.isVisible())await button("Inspector").click();
  await summary.click();
  await button("Check ending").click();
  await button("Align to last picture").waitFor();
  await page.screenshot({path:join(dir,"review.png"),fullPage:true});
  await button("Align to last picture").click();
  await expect.poll(async()=>(await sound()).at).toBeGreaterThan(72);
  await button("Undo").click();
  await expect.poll(async()=>(await sound()).duration).toBe(840);
  await button("Redo").click();
  await expect.poll(async()=>(await sound()).at).toBeGreaterThan(72);
  await page.reload();await room.waitFor();
  await expect(room.getByLabel("Playhead",{exact:true})).toHaveAttribute("max","720");
  await page.screenshot({path:join(dir,"music.png"),fullPage:true});
  await button("Export MP4").click();await button("Queue MP4",page).click();
  await page.waitForTimeout(720);assert.deepEqual(errors,[]);
}catch(e){
  console.error(errors,await sound());
  await page.screenshot({path:join(dir,"diagnostic.png"),fullPage:true});throw e;
}finally{
  await context.close();await page.video().saveAs(join(dir,"session.webm"));await browser.close();
}
