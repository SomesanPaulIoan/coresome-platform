import {chromium,expect} from "@playwright/test";
import {join,resolve} from "node:path";
import {pathToFileURL} from "node:url";
import {mkdirSync,readFileSync,writeFileSync} from "node:fs";
import assert from "node:assert/strict";
const [, , room, out, ...targets]=process.argv;
mkdirSync(out,{recursive:true});
const seat=process.env.STUDIO_REVIEWER;
if(seat)assert(["A","B"].includes(seat));
const browser=await chromium.launch({channel:"chrome",args:["--disable-gpu"]});
const context=await browser.newContext({offline:true,viewport:{width:1440,height:950},acceptDownloads:true});
const page=await context.newPage(),errors=[];
const stats=[];
page.on("pageerror", e=>errors.push(e.message));
page.on("request",r=>{if(/^https?:/.test(r.url()))errors.push("Network access attempted");});
const ready=()=>page.waitForFunction(()=>readers().every(p=>!p.seeking&&p.readyState>=2),null,{timeout:15000});
const snap=name=>page.screenshot({path:join(out,name+".jpg"),quality:90});
try{
  await page.goto(pathToFileURL(resolve(room,seat?"Review-"+seat+".html":"index.html")).href);
  await ready();
  await snap("first");
  const items=await page.evaluate(()=>films.map(f=>f.title));
  if(seat){
    assert.equal(items.length,45);
    assert(items.every((name,i)=>name==="Take "+String(i+1).padStart(2,"0")));
    assert.equal(await page.locator("#links a").count(),0);
    await page.locator("#search").fill("rig4");
    assert.equal(await page.locator(".item").count(),0);
    await page.locator("#search").fill("");
    assert.equal(await page.locator("#feedback").count(),1);
  }
  assert(targets.every(t=>items.includes(t)),"Unknown screening title");
  for(let i=0;i<items.length;i++){
    const name=items[i];
    if(targets.length&&!targets.includes(name))continue;
    await page.locator(".item").nth(i).click();
    await ready();
    assert.equal(await page.locator("h1").textContent(),name);
    const check=await page.evaluate(()=>({seconds:current.duration,count:readers().length,
      clocks:readers().map(p=>p.duration),speed:current.speed,fps:current.fps}));
    assert(check.clocks.every(Number.isFinite));
    const full=process.env.STUDIO_SEEK_ONLY!=="1"&&(targets.length||/Soleil|^4K|Half speed|^1080p|Just the right boat|^Azure|^Néroli|^Azul|^Casa Marea|^Ambre|Editing reel| · Temporal model| · Spatial model| · Reconstruction| · Texture blend/.test(name));
    if(full){
      await page.evaluate(()=>{
        left.muted=true;window.gaps=[];window.displayGaps=[];
        const token=serial,recent=[];
        if(paired&&left.requestVideoFrameCallback)readers().forEach((p,k)=>{
          const watch=(_,meta)=>{
            if(serial!==token)return;
            if(wants&&!p.seeking){
              recent[k]=[meta.expectedDisplayTime,meta.mediaTime*1000/(k?1:current.speed)];
              if(recent[1-k]&&Math.abs(meta.expectedDisplayTime-recent[1-k][0])<100){
                // Compare both presented timestamps on the same display clock.
                const delta=recent.map(([wall,pts])=>wall-pts);
                window.displayGaps.push(Math.abs(delta[0]-delta[1]));
              }
            }
            p.requestVideoFrameCallback(watch);
          };
          p.requestVideoFrameCallback(watch);
        });
        window.timer=setInterval(()=>{
        if(wants&&paired)window.gaps.push(Math.abs(left.currentTime/current.speed-right.currentTime));
      },50);});
      await page.locator("#play").click();
      await page.waitForFunction(()=>left.currentTime>.14||!wants,null,{timeout:12000});
      if(check.count===2)await page.locator("#divider").evaluate(e=>{e.value="42";e.dispatchEvent(new Event("input"));});
      await page.waitForTimeout(380);
      await snap("view-"+i);
      await page.waitForFunction(()=>!wants,null,{timeout:Math.ceil(check.seconds*1500)+25000});
      const data=await page.evaluate(()=>{
        clearInterval(window.timer);
        const all=window.gaps.sort((a,b)=>a-b);
        const presented=window.displayGaps.sort((a,b)=>a-b);
        return {position:+pos.value,status:el("status").textContent,samples:all.length,
          drift95ms:Math.round((all[Math.floor(all.length*.95)]||0)*1000),
          presented:presented.length,display95ms:presented.length?Math.round(presented[Math.floor(presented.length*.95)]):null,
          decode:readers().map(e=>{const q=e.getVideoPlaybackQuality();return [q.totalVideoFrames,q.droppedVideoFrames];})};
      });
      assert(!data.status&&Math.abs(data.position-check.seconds)<.01,JSON.stringify(data));
      Object.assign(check,data);
    }
    await page.evaluate(()=>seek(current.duration*.53));
    await ready();
    if(check.count===2){
      await page.locator("[data-p='0']").click();await page.locator("[data-p='50']").click();
      assert(await page.evaluate(()=>Math.abs(left.currentTime/current.speed-right.currentTime)<.025));
    }
    await page.locator("#next").click();await ready();
    await page.locator("#prev").click();await ready();
    if(seat){
      const buttons=page.locator("#chapters button");
      assert.equal(await buttons.count(),3);
      for(let j=0;j<3;j++){
        await buttons.nth(j).click();await ready();
        assert(await page.evaluate(i=>Math.abs(left.currentTime-current.chapters[i].at)<.002,j));
      }
      assert.equal(await page.locator("#links a").count(),0);
    }
    stats.push({name,full:!!full,...check});
    writeFileSync(join(out,"screen.json"),JSON.stringify(stats,null,2)+"\n");
    console.log(i,name,check.drift95ms??"seek",check.decode??"");
  }
  if(!seat)await page.locator("summary").click();
  await page.locator("#verdict").selectOption("Hold");
  await page.locator("#stamp").click();
  assert((await page.locator("textarea").inputValue()).length>4);
  const download=page.waitForEvent("download");
  await page.locator("#save").click();
  const feedback=await download;
  assert.equal(feedback.suggestedFilename(),seat?"Coresome-review-"+seat+".json":"Coresome-feedback.json");
  const votes=JSON.parse(readFileSync(await feedback.path(),"utf8")).votes;
  if(seat)assert.match(votes[0].source,/^[0-9a-f]{64}$/);
  assert.equal(votes.length,1);
  assert.equal(votes[0].verdict,"Hold");
  assert(votes[0].notes.length>4);
  const search=page.locator("#search"),file=page.locator("#feedback");
  await search.fill("missing-test-asset-1829");
  assert.equal(await page.locator(".item").count(),0);
  await search.fill(votes[0].title);
  assert((await page.locator(".item").count())>=1);
  await search.fill("");
  await page.locator("textarea").fill("");
  await page.locator("#verdict").selectOption("");
  await file.setInputFiles(await feedback.path());
  await page.locator("#notesResult").filter({hasText:"Restored 1"}).waitFor();
  assert.equal(await page.locator("#verdict").inputValue(),"Hold");
  assert.equal(await page.locator("textarea").inputValue(),votes[0].notes);
  await page.locator("textarea").fill("Preserve current edits");
  await file.setInputFiles(await feedback.path());
  await page.locator("#notesResult").filter({hasText:"Restored 0"}).waitFor();
  await file.setInputFiles({name:"invalid.json",mimeType:"application/json",buffer:Buffer.from("{}")});
  await page.locator("#notesResult").filter({hasText:"Check the notes"}).waitFor();
  assert.equal(await page.locator("textarea").inputValue(),"Preserve current edits");
  await page.setViewportSize({width:390,height:844});
  await page.locator(".item").first().click();await ready();
  await page.evaluate(()=>scrollTo(0,0));await snap("phone");
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  assert.deepEqual(errors,[]);
}finally{
  await context.close();await browser.close();
}
