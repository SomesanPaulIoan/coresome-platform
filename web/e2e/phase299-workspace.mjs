import {chromium,expect} from "@playwright/test";
import {join} from "node:path";
import {writeFileSync} from "node:fs";
import assert from "node:assert/strict";
const [port,dir,w,id]=process.argv.slice(2);
const width=Number(w),mobile=width<800,height=mobile?844:960;
const browser=await chromium.launch({channel:"chrome",args:["--disable-gpu"]});
const context=await browser.newContext({viewport:{width,height},recordVideo:{dir,size:{width,height}}});
const page=await context.newPage(),errors=[];
page.on("pageerror",error=>errors.push(error.message));
page.setDefaultTimeout(20000);
const room=page.locator(".cut"), button=(name,area=room)=>area.getByRole("button",{name,exact:true}).first();
const tool=async name=>mobile?page.getByLabel("Editing tool").selectOption({label:name}):
  button(name,page.locator(".cut-nav")).click();
const shot=room.locator(".cut-shown"), head=room.getByLabel("Playhead",{exact:true});
const next=button("Next shot",room.locator(".cut-shots"));
const url="http://127.0.0.1:"+port+"/app/";
const snapshot=async name=>{
  await expect(page.locator(".cut-buffer")).toBeHidden();
  await page.waitForTimeout(500);
  await page.screenshot({path:join(dir,name+".png"),fullPage:true,animations:"disabled"});
  assert(await page.evaluate(()=>document.documentElement.scrollWidth)<=width);
};
try{
  await page.addInitScript(({id,mobile})=>{
    sessionStorage.setItem("creator:/app:project",id);
    localStorage.setItem("coresome-theme-preference",mobile?"light":"dark");
  },{id,mobile});
  await page.goto(url);await room.waitFor();
  const doc=(await (await page.request.get(url+"proxy/api/creator/projects/"+id)).json()).timeline;
  const cuts=doc.clips.filter(c=>c.track==="video").sort((a,b)=>a.at-b.at);
  assert.equal(cuts.length,6);
  if(await button("Timeline").getAttribute("aria-pressed")!=="true")await button("Timeline").click();
  await expect(head).toHaveAttribute("max","720");
  await tool("Assets");
  await expect(room.locator(".cut-asset").first()).toBeVisible();
  await snapshot("library");
  const stops=[];
  for(const [index,c] of cuts.entries()){
    if(index)await next.click();else await shot.click();
    const tick=c.at+Math.ceil((c.dissolve||0)/2);
    await expect(head).toHaveValue(String(tick));
    await expect(shot).toHaveAttribute("aria-pressed","true");
    const name=await room.locator(".cut-current div").first().evaluate(n=>n.firstChild.textContent);
    await expect(shot).toContainText(name);
    await expect(page.locator(".cut-buffer")).toBeHidden();
    stops.push({name,tick});
    await page.waitForTimeout(430);
    if(index===1)await snapshot("villa");
    if(index===2){
      await button("Play").click();
      await expect.poll(async()=>Number(await head.inputValue())).toBeGreaterThan(tick+30);
      await button("Pause").click();
      await snapshot("pool");
    }
  }
  await expect(next).toBeDisabled();
  await head.evaluate(el=>{el.value="707";el.dispatchEvent(new Event("input"));});
  await snapshot("night");
  await tool("AI Director");
  await snapshot("director");
  if(!mobile){
    await button("Export MP4").click();
    const dialog=page.locator("dialog.cut-export");
    await dialog.getByLabel("Resolution",{exact:true}).selectOption("1080");
    await expect(dialog.locator(".delivery-flow strong").last()).toContainText(/1920\s*×\s*1080/);
    const sound=dialog.getByLabel("Include sound",{exact:true});
    await sound.uncheck();
    await expect(button("Queue WAV",page)).toBeHidden();
    await sound.check();
    await expect(dialog.locator(".delivery-summary")).toContainText("48 kHz stereo");
    await snapshot("export");
    await button("Queue WAV",page).click();
    await expect(dialog).toBeHidden();
    const mix=page.getByRole("link",{name:"WAV",exact:true}).first();
    await expect(mix).toBeVisible();
    const download=await page.request.get(await mix.evaluate(el=>el.href));
    assert.equal(download.status(),200);
    writeFileSync(join(dir,"delivered.wav"),await download.body());
    await snapshot("mix");
    await button("Export MP4").click();
    await dialog.getByLabel("Resolution",{exact:true}).selectOption("1080");
    await button("Queue MP4",page).click();
    await page.waitForTimeout(850);
  }
  assert.deepEqual(errors,[]);
  writeFileSync(join(dir,"inspect.json"),JSON.stringify({browser:browser.version(),width,height,stops},null,2)+"\n");
}catch(e){
  console.error(errors);
  await page.screenshot({path:join(dir,"diagnostic.png"),fullPage:true});throw e;
}finally{
  await context.close();await page.video().saveAs(join(dir,"session.webm"));await browser.close();
}
