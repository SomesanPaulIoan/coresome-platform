// Test the real monitor. Recordings and sample logs stay in a private directory.
import {chromium, firefox, webkit, expect} from "@playwright/test";
import {writeFileSync} from "node:fs";
import {join} from "node:path";
import assert from "node:assert/strict";
const [port, out, ids, selection] = process.argv.slice(2);
assert(/^\d+$/.test(port));
const projects=JSON.parse(ids), origin="http://127.0.0.1:"+port+"/app/";
const engine=process.env.STUDIO_BROWSER||"chrome";
const browser=engine==="chrome"?await chromium.launch({channel:"chrome",args:["--disable-gpu"]}):
  await ({firefox,webkit})[engine].launch({executablePath:process.env.STUDIO_BROWSER_PATH});
const results={browser:browser.version(), cases:{}};

// Exercise the live ruler repeatedly and collect weak references only between
// passes. Forcing GC inside playback would change the timing under test.
async function stress(page,play,clips) {
  const cdp=await page.context().newCDPSession(page);
  const metrics=[];
  const measure=async(label,expectedTick)=>{
    await expect.poll(()=>page.locator(".cut-head").evaluate(e=>(parseFloat(e.style.left)-100)/4)).toBe(expectedTick);
    await expect(page.locator(".cut-buffer")).toBeHidden();
    await page.waitForTimeout(150);
    await cdp.send("HeapProfiler.collectGarbage");
    const counts=await page.evaluate(()=>({
      videoPlayers:window.media().filter(el=>el.tagName==="VIDEO").length,
      audioPlayers:window.media().filter(el=>el.tagName==="AUDIO").length,
      retainedMedia:window.retainedMedia()
    }));
    const heap=await cdp.send("Runtime.getHeapUsage");
    metrics.push({label,tick:expectedTick,...counts,heapUsedBytes:heap.usedSize});
    assert(counts.videoPlayers<=3&&counts.audioPlayers===1&&counts.retainedMedia<=4);
  };
  await measure("initial",0);
  const ruler=page.locator(".cut-ruler");
  for(let block=0;block<5;block++){
    const box=await ruler.boundingBox();
    await page.mouse.move(box.x+116,box.y+10);
    await page.mouse.down();
    let tick;
    for(let i=0;i<60;i++){
      tick=clips[(i*17+block*13)%clips.length].at+3;
      await page.mouse.move(box.x+100+4*tick,box.y+10);
    }
    // Let the browser dispatch the last coalesced pointermove before release.
    await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
    await page.mouse.up();
    await measure("seek-"+(block+1)*60,tick);
  }
  await ruler.click({position:{x:100,y:10}});
  await expect(page.locator(".cut-buffer")).toBeHidden();
  for(let run=1;run<=2;run++){
    await play.click();
    await expect(play).toBeVisible({timeout:30000});
    await measure("replay-"+run,clips.at(-1).at+clips.at(-1).duration);
  }
  return metrics;
}

async function controls(page, play) {
  const pause=page.locator(".cut-transport").getByRole("button",{name:"Pause",exact:true});
  const ruler=page.locator(".cut-ruler"), box=await ruler.boundingBox();
  const head=()=>page.locator(".cut-head").evaluate(e=>(parseFloat(e.style.left)-100)/4);
  const still=async tick=>{
    await expect.poll(head).toBe(tick);
    await expect(page.locator(".cut-buffer")).toBeHidden();
    return page.locator(".cut-picture").evaluate(c=>c.toDataURL());
  };
  await play.click();
  await expect.poll(head).toBeGreaterThan(3);
  await pause.click();
  const stopped=await head();
  await page.waitForTimeout(180);
  assert.equal(await head(),stopped);
  await play.click();
  await expect.poll(head).toBeGreaterThan(25);
  await pause.click();
  await page.mouse.click(box.x+100+4*24,box.y+10);
  const target=await still(24);
  await page.mouse.move(box.x+104,box.y+10);
  await page.mouse.down();
  for(const frame of [44,7,43,9,38,12,24])await page.mouse.move(box.x+100+4*frame,box.y+10);
  await page.mouse.up();
  assert.equal((await still(24))===target,true,"Scrub returned a different frame");
  const frameButton=page.locator(".cut-transport").getByRole("button",{name:"+1 frame",exact:true});
  await frameButton.click();
  assert.equal((await still(25))!==target,true,"Frame step failed");
  await play.click();
  await expect(play).toBeVisible({timeout:5000});
  assert.equal(await head(),48);
  await play.click();
  await expect.poll(head).toBeLessThan(12);
  await expect(play).toBeVisible({timeout:6000});
  assert.equal(await head(),48);
}

async function exercise(name) {
  const page=await browser.newPage({viewport:{width:name==="stress"?1920:1440,height:960}});
  const errors=[];
  page.on("pageerror",e=>errors.push(e.message));
  const id=name==="stress"?projects.thirty:
    ["baseline","controls","slow","stall","bandwidth"].includes(name)?projects.two:projects[name];
  assert(id,"Unknown playback case");
  const {timeline}=await (await page.request.get(origin+"proxy/api/creator/projects/"+id)).json();
  const clips=timeline.clips.filter(c=>c.track==="video");
  if(name==="bandwidth"){
    const cdp=await page.context().newCDPSession(page);
    await cdp.send("Network.enable");
    await cdp.send("Network.emulateNetworkConditions",{
      offline:false,latency:120,downloadThroughput:625000,uploadThroughput:125000
    });
  }
  const delay=({baseline:900,slow:900,stall:2300})[name]||0;
  if(delay)await page.route("**/media/"+clips[1].asset+"/video",async route=>{
    await new Promise(resolve=>setTimeout(resolve,delay));
    await route.continue().catch(()=>{});
  });
  await page.addInitScript(id=>{
    sessionStorage.setItem("creator:/app:project",id);
    const create=document.createElement.bind(document);
    const refs=[];
    window.retainedMedia=()=>refs.filter(r=>r.deref()?.dataset.url).length;
    window.media=()=>refs.map(r=>r.deref()).filter(p=>p?.dataset.url&&p.hasAttribute("src"));
    document.createElement=function(...args){
      const element=create(...args);
      if(["video","audio"].includes(args[0]))refs.push(new WeakRef(element));
      return element;
    };
  },id);
  await page.goto(origin);
  const play=page.locator(".cut-transport").getByRole("button",{name:"Play",exact:true});
  await expect(page.locator(".cut-lane[data-track=video] [data-clip]").first()).toBeVisible();
  await page.waitForFunction(()=>["VIDEO","AUDIO"].every(tag=>{
    const first=window.media().find(p=>p.tagName===tag);
    return first?.readyState>=3&&!first.seeking;
  })&&!document.querySelector(".cut-buffer:not([hidden])"),null,{timeout:20000}).catch(async error=>{
    console.error(await page.evaluate(()=>window.media().map(p=>[p.tagName,p.readyState,p.networkState,p.error?.code,p.error?.message,p.canPlayType("video/mp4")])));
    throw error;
  });
  if(name==="stress"){
    const metrics=await stress(page,play,clips);
    await page.close();
    assert.deepEqual(errors,[]);
    writeFileSync(join(out,"stress.json"),JSON.stringify({engine,browser:browser.version(),metrics},null,2)+"\n");
    return;
  }
  if(name==="controls"){
    try { await controls(page,play); }
    catch(error) {
      console.log(await page.evaluate(()=>({
        feedback:document.querySelector(".cut-buffer").textContent,
        media:window.media().map(p=>[p.tagName,p.readyState,p.paused,p.seeking,p.currentTime,p.playbackRate,p.error?.code,p.error?.message,p.dataset.failed])
      })),errors);
      throw error;
    }
    assert.deepEqual(errors,[]);
    await page.close();
    writeFileSync(join(out,"controls.json"),JSON.stringify({engine,browser:browser.version(),passed:true})+"\n");
    return;
  }
  await page.evaluate(()=>{
    const canvas=document.querySelector(".cut-picture");
    const small=document.createElement("canvas");
    small.width=64;small.height=36;
    const ctx=small.getContext("2d",{willReadFrequently:true});
    const capture=canvas.captureStream(60);
    const music=window.media().find(p=>p.dataset.url&&p.tagName==="AUDIO");
    const ac=new AudioContext(), bus=ac.createMediaStreamDestination();
    ac.createMediaElementSource(music).connect(bus);
    capture.addTrack(bus.stream.getAudioTracks()[0]);
    const recorder=new MediaRecorder(capture,{mimeType:"video/webm;codecs=vp8,opus"});
    const chunks=[];
    recorder.ondataavailable=e=>chunks.push(e.data);
    window.samples=[];
    const button=[...document.querySelectorAll(".cut-transport button")].find(b=>b.textContent==="Play");
    let start;
    function observe(){
      const ms=performance.now()-start, audio=music.currentTime, tick=Math.round((parseFloat(document.querySelector(".cut-time").textContent.slice(3,8)))*16);
      ctx.drawImage(canvas,0,0,64,36);
      const data=ctx.getImageData(0,0,64,36).data;
      let total=0,hash=0;
      for(let i=0;i<data.length;i+=4){
        total+=data[i]+data[i+1]+data[i+2];
        hash=(Math.imul(hash,31)+data[i+1])|0;
      }
      const media=window.media();
      window.samples.push({ms,tick,hash,light:total/(64*36*3),audio,paused:music.paused,
        videos:media.filter(p=>p.tagName==="VIDEO").length,waiting:!!document.querySelector(".cut-buffer:not([hidden])")});
      if(button.textContent==="Pause")requestAnimationFrame(observe);
      else recorder.stop();
    }
    window.recording=new Promise(resolve=>{
      recorder.onstop=()=>{
        const reader=new FileReader();
        reader.onload=()=>resolve(reader.result.split(",")[1]);
        reader.readAsDataURL(new Blob(chunks));
      };
    });
    button.addEventListener("click",()=>{
      void ac.resume();recorder.start();start=performance.now();requestAnimationFrame(observe);
    },{once:true});
  });
  await play.click();
  await expect(play).toBeVisible({timeout:45000});
  const data=await page.evaluate(()=>window.recording);
  writeFileSync(join(out,name+".webm"),Buffer.from(data,"base64"));
  const samples=await page.evaluate(()=>window.samples);
  writeFileSync(join(out,name+".json"),JSON.stringify(samples));
  if(name==="two")await controls(page,play);
  await page.close();
  assert.deepEqual(errors,[]);
  const black=samples.filter(s=>s.light<2&&!(name==="edit"&&s.tick>=58&&s.tick<66));
  const times=samples.filter(s=>s.waiting);
  let since=0,longest=0,changes=0;
  for(const [i,s] of samples.entries()){
    if(!i||s.hash!==samples[i-1].hash){since=s.ms;changes++;}
    const current=clips.filter(c=>c.at<=s.tick&&s.tick<c.at+c.duration);
    if(!current.length||current.some(c=>c.speed===0)||s.waiting){since=s.ms;continue;}
    longest=Math.max(longest,(s.ms-since)*Math.min(1,current.at(-1).speed));
  }
  const report={placements:clips.length,changes,maxHoldMsAtNormalSpeed:Math.round(longest),
    maxAudioSkewMs:name==="stall"?null:Math.round(Math.max(...samples.map(s=>Math.abs(s.ms-s.audio*1000)))),
    samples:samples.length,ms:Math.round(samples.at(-1).ms),black:black.length,
    blackMs:Math.round((black.at(-1)?.ms||0)-(black[0]?.ms||0)),
    bufferingMs:Math.round((times.at(-1)?.ms||0)-(times[0]?.ms||0)),
    maxVideos:Math.max(...samples.map(s=>s.videos))};
  console.log(name,report);
  results.cases[name]=report;
  writeFileSync(join(out,"report.json"),JSON.stringify(results,null,2)+"\n");
  if(name==="baseline")assert(report.blackMs>700);
  else {
    assert.equal(black.length,0);
    assert(report.maxVideos<=(name==="edit"?5:3));
    const duration=Math.max(...clips.map(c=>c.at+c.duration))*1000/timeline.fps;
    if(["two","five","thirty","slow","stall","bandwidth"].includes(name)){
      for(const c of clips) {
        const pictures=samples.filter(s=>s.tick>=c.at&&s.tick<c.at+c.duration&&!s.waiting);
        assert.equal(new Set(pictures.map(s=>s.hash)).size,c.duration,"Missing or extra picture in a trimmed shot");
      }
    }
    if(name==="stall"){
      assert(report.bufferingMs>250&&times.every(s=>s.paused&&s.tick===24));
      assert(Math.abs(report.ms-report.bufferingMs-duration)<85);
    } else {
      assert(!times.length&&Math.abs(report.ms-duration)<65);
      assert(report.maxAudioSkewMs<65&&!samples.slice(0,-1).some(s=>s.paused));
      assert(longest<100,"Unexpected hold in moving footage");
      if(name==="edit"){
        assert(samples.filter(s=>s.tick>=58&&s.tick<66).every(s=>s.light<2));
        assert.equal(new Set(samples.filter(s=>s.tick>=66&&s.tick<82).map(s=>s.hash)).size,1);
      }
    }
  }
}
try {
  for(const name of selection?selection.split(","):[...Object.keys(projects),"slow","stall","bandwidth"])await exercise(name);
} finally { await browser.close(); }
