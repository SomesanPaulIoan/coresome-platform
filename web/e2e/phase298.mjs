import {chromium, firefox, webkit, expect} from "@playwright/test";
import {join} from "node:path";
import {writeFileSync} from "node:fs";
import assert from "node:assert/strict";

const [port,dir,engine,w,id,mode]=process.argv.slice(2);
const width=Number(w), height=width<800?844:960, mobile=width<800;
const root="http://127.0.0.1:"+port+"/app/";
const browser=engine==="chrome"?await chromium.launch({channel:"chrome",args:["--disable-gpu"]}):
  await ({firefox,webkit})[engine].launch({executablePath:process.env.STUDIO_BROWSER_PATH,
    });
const context=await browser.newContext({viewport:{width,height},recordVideo:{dir,size:{width,height}}});
const page=await context.newPage(), errors=[];
page.on("pageerror",e=>errors.push(e.message));
page.setDefaultTimeout(15000);
const room=page.locator(".cut"), button=(name,area=room)=>area.getByRole("button",{name,exact:true}).first();
const tool=async name=>mobile?page.getByLabel("Editing tool").selectOption({label:name}):
  button(name,page.locator(".cut-nav")).click();
const snap=async name=>{
  await page.waitForTimeout(300);
  await page.screenshot({path:join(dir,name+".png"),fullPage:true,animations:"disabled"});
  assert(await page.evaluate(()=>document.documentElement.scrollWidth)<=width);
};
const speed=room.getByLabel("Speed",{exact:true});
const editor=async()=>{
  if(await button("Timeline").getAttribute("aria-pressed")!=="true")await button("Timeline").click();
  if(mobile&&!await speed.isVisible())await button("Inspector").click();
};
const seek=async n=>{
  await page.getByLabel("Playhead",{exact:true}).evaluate((e,k)=>{e.value=k;e.dispatchEvent(new Event("input"));},n);
  await expect(page.locator(".cut-buffer")).toBeHidden({timeout:15000});
};
const frame=()=>page.locator(".cut-picture").evaluate(c=>{
  const ctx=c.getContext("2d");
  let value=0;
  for(let bit=0;bit<8;bit++){
    if(ctx.getImageData((36+34*bit)*c.width/320,148*c.height/180,1,1).data[0]>128)value+=1<<bit;
  }
  return value;
});
const checkTime=async n=>expect(room.getByLabel("Playhead",{exact:true})).toHaveAttribute("max",String(n));
const add=async title=>{
  await tool("Assets");
  await button("Add to timeline",room.locator(".cut-asset").filter({hasText:title})).click();
  await editor();
};
const state=async()=> (await (await page.request.get(root+"proxy/api/creator/projects/"+id)).json()).timeline;
const receipt={browser:browser.version(),engine,width,changes:[]};
try {
  await page.addInitScript(({id,mobile})=>{
    sessionStorage.setItem("creator:/app:project",id);
    localStorage.setItem("coresome-theme-preference",mobile?"light":"dark");
    const make=document.createElement.bind(document);
    window.testPlayers=[];
    window.seeks={};
    document.createElement=function(...args){
      const e=make(...args);
      if(["video","audio"].includes(args[0])){
        window.testPlayers.push(e);
        e.addEventListener("seeking",()=>{window.seeks[e.tagName]=(window.seeks[e.tagName]||0)+1;});
      }
      return e;
    };
  },{id,mobile});
  await page.goto(root);
  await room.waitFor();
  if(mode==="legacy"){
    await editor();
    await checkTime(240);
    await seek(239);
    await expect.poll(frame).toBe(119);
    await button("Use through last frame").click();
    await checkTime(480);
    await button("Relink original sound").click();
    await expect.poll(async()=> (await state()).clips.some(c=>c.linkedTo&&c.speed===.5&&c.duration===480)).toBe(true);
    await button("Undo").click();
    await expect(button("Relink original sound")).toBeVisible();
    await button("Redo").click();
    await expect(button("Relink original sound")).toHaveCount(0);
    await seek(479);
    await expect.poll(frame).toBe(239);
    await snap("recovered");
    receipt.legacy={previousLast:119,recoveredLast:239};
    await speed.selectOption("1");
  } else await add(/clock/i);
  await checkTime(240);
  for(const [rate,ticks] of [[.25,960],[.5,480],[.75,320],[1,240],[1.5,160],[2,120],[4,60],[0,60],[1,240],[.5,480]]){
    await speed.selectOption(String(rate));
    await checkTime(ticks);
    await seek(ticks-1);
    await expect.poll(frame,{timeout:10000}).toBe(rate?239:0);
    receipt.changes.push({rate,ticks,last:await frame()});
  }
  if(process.env.STUDIO_RATE_SWEEP==="1"){
    receipt.transport=[];
    for(const n of [.25,.75,1,1.5,2,4,.5]){
      await speed.selectOption(String(n));
      await seek(0);
      const play=button("Play");
      await play.evaluate(b=>{
        window.transportTest=new Promise(resolve=>{
          const started=performance.now(),errors=[];
          let i=0;
          function scan(){
            const players=window.testPlayers.filter(e=>e.dataset.url&&!e.paused);
            if(players.length===2)errors.push(Math.abs(players[0].currentTime-players[1].currentTime));
            if(b.textContent==="Play"&&i>0){
              errors.sort((a,b)=>a-b);
              resolve({ms:Math.round(performance.now()-started),samples:errors.length,
                p95SourceMs:Math.round(1000*errors[Math.floor(.95*errors.length)])});
            } else if(performance.now()-started>55000)resolve({timeout:true});
            else {i++;requestAnimationFrame(scan);}
          }
          b.addEventListener("click",()=>requestAnimationFrame(scan),{once:true});
        });
      });
      await play.click();
      const row=await page.evaluate(()=>window.transportTest);
      console.log("transport",n,row);
      assert(!row.timeout&&row.samples&&Math.abs(row.ms-10000/n)<2500);
      await expect.poll(frame,{timeout:10000}).toBe(239);
      receipt.transport.push({rate:n,...row,final:await frame()});
    }
    await button("Undo").click();await checkTime(60);
    await button("Redo").click();await checkTime(480);
  } else {
    await button("Undo").click();await checkTime(240);
    await button("Redo").click();await checkTime(480);
  }
  await seek(246);await expect.poll(frame).toBe(123);
  await snap("speed");
  await expect.poll(async()=> (await state()).clips.filter(c=>c.speed===.5&&c.duration===480).length).toBe(2);
  await page.reload();await room.waitFor();await checkTime(480);await editor();
  await expect(speed).toHaveValue("0.5");
  await seek(0);
  await page.evaluate(()=>window.seeks={});
  const started=Date.now();
  await button("Play").click();
  await expect.poll(()=>frame(),{timeout:10000}).toBeGreaterThan(5);
  await page.waitForFunction(()=>window.testPlayers.filter(e=>e.dataset.url&&!e.paused).length===2);
  const playing=await page.evaluate(()=>window.testPlayers.filter(e=>e.dataset.url&&!e.paused).map(e=>
    [e.tagName,e.playbackRate,e.preservesPitch,e.currentTime]));
  console.log(playing);
  assert(playing.some(([tag,rate,pitch])=>tag==="AUDIO"&&rate===.5&&pitch!==false));
  assert(playing.some(([tag,rate])=>tag==="VIDEO"&&rate===.5));
  receipt.playing=playing;
  await expect(button("Play")).toBeVisible({timeout:35000});
  receipt.playbackMs=Date.now()-started;
  receipt.seeks=await page.evaluate(()=>window.seeks);
  console.log(receipt.playbackMs, receipt.seeks);
  assert(receipt.playbackMs>=19500&&receipt.playbackMs<27000);
  await expect.poll(frame).toBe(239);
  await button("Export MP4").click();
  await button("Queue MP4",page).click();
  await expect(page.locator(".cut-export")).toBeHidden();
  await editor();await seek(192);
  await button("Split").click();await checkTime(480);
  await speed.selectOption("2");await checkTime(264);
  await seek(191);await expect.poll(frame).toBe(95);
  await seek(192);await expect.poll(frame).toBe(96);
  await seek(263);await expect.poll(frame).toBe(239);
  await button("Undo").click();await checkTime(480);
  await button("Undo").click();await checkTime(480);
  await seek(0);await button("Duplicate").click();await checkTime(960);
  await page.locator('.cut-lane[data-track=video] [data-clip]').first().click();
  await speed.selectOption("2");await checkTime(600);
  await expect.poll(async()=>{
    const clips=(await state()).clips;
    return clips.filter(c=>c.at===120&&c.duration===480).length;
  }).toBe(2);
  await seek(119);await expect.poll(frame).toBe(239);
  await seek(120);await expect.poll(frame).toBe(0);
  await snap("join");
  // The playhead is on the other shot. The export must follow the actual selection.
  await button("Export MP4").click();
  const scope=page.getByLabel("Export range",{exact:true});
  await scope.selectOption("choose");
  const checks=page.locator(".cut-export-picks input");
  await expect(checks).toHaveCount(2);
  await checks.nth(1).check();
  await expect(page.locator(".delivery-summary")).toContainText("00:25.00");
  await scope.selectOption("selected");
  await expect(page.locator(".delivery-summary")).toContainText("00:05.00");
  await page.getByLabel("Include sound",{exact:true}).uncheck();
  await snap("selection");
  await button("Queue MP4",page).click();
  await expect(page.locator(".cut-export")).toBeHidden();
  await editor();
  await button("Undo").click();await button("Undo").click();
  await checkTime(480);
  await add(/lagoon/i);
  await speed.selectOption("0.75");
  await seek(555);await snap("coast");
  await tool("Assets");
  const clockCard=room.locator(".cut-bin .cut-asset").filter({hasText:"clock.mp4"}).filter({hasText:"Add to timeline"}).first();
  await clockCard.locator("summary").filter({hasText:"Clip options"}).click();
  await button("Replace with sound",clockCard).click();
  await checkTime(641);
  await editor();await expect(speed).toHaveValue("0.75");
  await seek(640);await expect.poll(frame).toBe(120);
  await expect.poll(async()=>{
    const clips=(await state()).clips;
    const clip=clips.find(c=>c.at===480&&c.track==="video");
    const sound=clips.find(a=>a.linkedTo===clip?.id&&a.track==="audio");
    return [clip?.speed,clip?.duration,sound?.at,sound?.duration,sound?.speed];
  }).toEqual([.75,161,480,161,.75]);
  await button("Undo").click();await checkTime(641);
  await seek(555);
  receipt.replacement={rate:.75,duration:161,linked:true,undo:true};
  await room.locator(".cut-reframe summary").click();
  await room.getByLabel("Digital move",{exact:true}).selectOption("right");
  await room.getByLabel("Pace",{exact:true}).selectOption("decelerate");
  await expect.poll(async()=> (await state()).clips.find(c=>c.at===480)?.reframe?.ease).toBe("decelerate");
  for(const index of [0,80,160]){
    await seek(index+480);
    const data=await page.locator(".cut-picture").evaluate(c=>c.toDataURL("image/png").split(",")[1]);
    writeFileSync(join(dir,"canvas-"+index+".png"),Buffer.from(data,"base64"));
  }
  await seek(560);await snap("framing");
  await button("Split").click();await checkTime(641);
  await expect.poll(async()=>{
    const halves=(await state()).clips.filter(c=>c.track==="video"&&c.at>=480);
    return [halves[0]?.reframe?.end,halves[1]?.reframe?.start];
  }).toEqual([79/160,80/160]);
  await button("Undo").click();
  await button("Export MP4").click();
  await scope.selectOption("selected");
  await expect(page.locator(".delivery-summary")).toContainText("00:06.71");
  await button("Queue MP4",page).click();
  await expect(page.locator(".cut-export")).toBeHidden();
  await seek(555);
  await tool("Generate");await snap("studio");
  await room.getByLabel("Creation",{exact:true}).selectOption("motion");
  const camera=room.locator(".cut-generate .cut-camera");
  await button("Orbit",camera).click();
  await camera.getByLabel("Movement",{exact:true}).selectOption("decelerate");
  await room.getByLabel("Prompt",{exact:true}).first().fill("An amber perfume bottle on limestone.");
  await expect(camera).toContainText("arc clockwise");
  await expect(camera).toContainText("slowing to a gentle stop");
  await snap("direction");
  // Exercise the real submission path but stop before any inference in this CPU fixture.
  let sent;
  await page.route("**/api/creator/jobs",route=>{
    if(route.request().method()!=="POST")return route.continue();
    sent=route.request().postDataJSON();
    return route.fulfill({status:409,json:{error:"Offline inspection. No job submitted."}});
  });
  await button("Generate continuous shot").click();
  await expect.poll(()=>sent?.prompt).toContain("arc clockwise");
  assert.match(sent.prompt,/slowing to a gentle stop/);
  assert.match(sent.prompt,/amber perfume bottle/);
  receipt.cameraInstruction=sent.prompt;
  assert.deepEqual(errors,[]);
  writeFileSync(join(dir,"browser.json"),JSON.stringify(receipt,null,2)+"\n");
} catch(e) {
  console.error(errors,await page.evaluate(()=>[document.querySelector(".cut-detail")?.textContent,
    document.querySelector(".cut-buffer")?.textContent,document.querySelector('.cut input[type="range"]')?.value,window.seeks,window.testPlayers?.slice(-5).map(x=>[x.tagName,x.currentTime,x.paused,x.seeking,x.readyState,x.error?.message])]));
  await page.screenshot({path:join(dir,"diagnostic.png"),fullPage:true});throw e;
} finally {
  await context.close();
  await page.video().saveAs(join(dir,"session.webm"));
  await browser.close();
}
