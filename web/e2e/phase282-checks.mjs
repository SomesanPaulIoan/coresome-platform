// Only the designated Image Studio QA accounts. Excludes dashboard and authentication pages from evidence.
import {expect} from "@playwright/test";
import assert from "node:assert/strict";
export const villa="Editorial architectural photograph of a modern two-storey luxury villa with long white horizontal terraces, a warm cedar slat screen, black framed glass, a rectangular turquoise swimming pool and tropical palm landscaping. Sunlit pool-facing facade, whole building, straight verticals, realistic 35mm lens, no text.";
export async function inspectCanvas(page,selector){
  const area=page.locator(".screen");
  const button=area.locator(selector);
  await button.click();
  const id=await button.locator("img").getAttribute("src");
  await expect(area.locator(".stage")).not.toHaveAttribute("aria-busy","true",{timeout:60000});
  return area.locator(".plane canvas").nth(1).evaluate(async(c,href)=>{
    const hash=async b=>Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",b))).map(n=>n.toString(16).padStart(2,"0")).join("");
    const digest=k=>hash(k.getContext("2d").getImageData(0,0,k.width,k.height).data);
    const image=new Image();image.src=href.replace("/thumb/","/media/");await image.decode();
    const ref=document.createElement("canvas");ref.width=c.width;ref.height=c.height;
    const ctx=ref.getContext("2d");ctx.imageSmoothingQuality="high";
    ctx.drawImage(image,0,0,c.width,c.height);
    return {src:href.split("/").pop(),width:image.naturalWidth,height:image.naturalHeight,
      canvas:await digest(c),expected:await digest(ref)};
  },id);
}
export async function before({studio,screen,element,button,report,receipt,safe,capture}){
  await element("Project name").fill("Villa · four views");
  await element("Project name").press("Tab");
  await element("Prompt").fill(villa);
  await element("Images").fill("4");await element("Images").press("Tab");
  await screen().getByText("Advanced settings",{exact:true}).click();
  await element("Seed").fill("281090");await element("Seed").press("Tab");
  await expect(element("Prompt")).toHaveValue(villa);await expect(element("Images")).toHaveValue("4");
  const jobs=[];
  studio.on("request",r=>{if(r.method()==="POST"&&r.url().endsWith("/image/jobs"))jobs.push(r.postDataJSON());});
  await button("Generate · 1024 × 1024").click();
  await expect(screen().locator(".thumb")).toHaveCount(4,{timeout:195000});
  assert.equal(jobs.length,4);assert(jobs.every((r,i)=>r.prompt===villa&&r.seed===281090+i));
  report.seeds=jobs.map(r=>r.seed);report.pixels=[];
  for(const [surface,index] of [["strip",0],["assets",1],["assets",2],["strip",3]]){
    const sel=(surface==="assets"?".tile button":".thumb")+" >> nth="+index;
    const row=await inspectCanvas(studio,sel);
    row.inspector=await element("Image name").inputValue();
    report.pixels.push(row);
    await studio.screenshot({path:safe("old-"+surface+index+".png")});
    await capture("original-"+index+".png",()=>button("Download").click());
    receipt("baseline "+index);
  }
  assert.equal(new Set(report.pixels.map(x=>x.src)).size,4);
  assert.equal(new Set(report.pixels.map(x=>x.canvas)).size,1);
  assert.equal(report.pixels.filter(x=>x.canvas===x.expected).length,1);
  report.reproduced=true;
}

function trace({studio,report,screen,button,act}){
  studio.setDefaultTimeout(45000);
  const jobs=report.requests=[];
  studio.on("request",r=>{
    if(r.method()==="POST"&&r.url().endsWith("/image/jobs")){
      const {id,project,...settings}=r.postDataJSON();
      jobs.push(settings);
    }
  });
  const ready=async()=>expect(screen().locator(".stage")).toHaveAttribute("aria-busy","false",{timeout:90000});
  const waitImages=async (n,ms=200000)=>{
    await expect(screen().locator(".thumb")).toHaveCount(n,{timeout:ms});
    await ready();
  };
  const src=async i=>(await screen().locator(".thumb img").nth(i).getAttribute("src")).split("/").pop();
  const open=async i=>{await act(["thumb",i]);await ready()};
  const model=async()=>{
    await button("Generate").click();
    await act(["details","Explore included models"]);
    await act(["screen","models-in-rental"]);
  };
  return {jobs,ready,waitImages,src,open,model};
}
export async function tour(qa){
  const {studio,screen,element,button,report,receipt,capture,act}=qa;
  const {jobs,waitImages,ready,src,open,model}=trace(qa);
  await act(["field","Project name","Palm House · perspectives"]);
  await model();await act(["details","Explore included models"]);
  await act(["field","Prompt",villa]);await act(["field","Images",4]);
  await act(["details","Advanced settings"]);await act(["field","Seed",281090]);
  await expect(element("Prompt")).toHaveValue(villa);
  receipt("four villa views");
  await button("Generate · 1024 × 1024").click();
  await waitImages(4);
  assert.equal(jobs.length,4);assert(jobs.every((r,i)=>r.prompt===villa&&r.seed===281090+i));
  await act("Assets");
  report.villas=[];
  for(let i=0;i<4;i++){
    const row=await inspectCanvas(studio,(i%2?".tile button":".thumb")+" >> nth="+i);
    assert.equal(row.canvas,row.expected);
    report.villas.push(row);
    await capture("villa-"+(3-i)+".png",()=>button("Download original").click());
    assert.equal(report.files.at(-1).sha256,row.src);
    await act(["screen","villa-"+(3-i)+"-view"]);
  }
  const original=await src(3);
  assert.equal(original,report.villas.at(-1).src);
  await act("Edit with AI");await act(["field","Images",1]);
  const variants=["Left side","Right side","Street entrance","Drone view","Night lighting"];
  for(const [i,name] of variants.entries()){
    await act(["pick","Architecture study",name]);
    await act(["screen","reference-"+i]);
    receipt("reference "+name);
    await button("Create variation · 1024 × 1024").click();
    await waitImages(i+5);
    assert.equal(jobs.length,i+5);assert.equal(jobs.at(-1).source,original);assert.equal(jobs.at(-1).operation,"edit");
  }
  await act("Assets");
  for(let i=0;i<5;i++){
    const row=await inspectCanvas(studio,".tile button >> nth="+i);
    assert.equal(row.expected,row.canvas);
    report.villas.push({...row,angle:variants[4-i]});
    await capture(["night","drone","entrance","right","left"][i]+".png",()=>button("Download original").click());
    assert.equal(report.files.at(-1).sha256,row.src);
  }
  await act(["pick","Compare","Side by side"]);await studio.waitForTimeout(1400);
  await act(["screen","villa-comparison"]);
  await act(["pick","Compare","Split"]);await studio.waitForTimeout(440);
  await act(["screen","villa-slider"]);
  await act("Projects");await act(["saved"]);
  if(await button("Export editable project").isVisible()){
    await capture("palm-house.csproject",()=>button("Export editable project").click());
  }
  receipt("eleven authorized imports");
  const names=["alps","architecture","automotive","beach","fashion","night","packaging","perfume","portrait","typography","wildlife"];
  await element("Source images").setInputFiles(names.map(k=>process.env.IMAGE_STUDIO_FIXTURES+"/"+k+".png"));
  await waitImages(20,300000);await act("Assets");
  await expect(screen().locator(".tile")).toHaveCount(20,{timeout:30000});
  report.pixels=[];
  for(let i=0;i<20;i++){
    const sel=(i%2?".tile button":".thumb")+" >> nth="+i;
    const start=Date.now();
    const row=await inspectCanvas(studio,sel);
    assert.equal(row.canvas,row.expected);
    assert.equal(await screen().locator(".thumb.on").getAttribute("data-asset"),await screen().locator(".tile button.on").getAttribute("data-asset"));
    report.pixels.push({...row,elapsed_ms:Date.now()-start,name:await element("Image name").inputValue()});
    if([1,4,8,11,15,19].includes(i))await act(["screen","library-"+i]);
    receipt("verified selection "+(i+1));await studio.waitForTimeout(490);
  }
  assert.equal(new Set(report.pixels.map(x=>x.canvas)).size,20);
  assert.equal(report.pixels[19].src,original);
  for(const i of [1,11,18])await screen().locator(".tile input").nth(i).check();
  await capture("selected.zip",()=>button("ZIP selected").click());
  await capture("all.zip",()=>button("ZIP all").click());
  await act("Export");
  for(const format of ["png","jpeg","webp","tiff"]){
    await act(["pick","Format",format]);await capture("active."+format,()=>button("Download image").click());
  }
  receipt("four exports");
  await open(3);await act("Layers");await act("Text");await act(["field","Text","PALM HOUSE"]);
  await act(["screen","type-layer"]);await open(19);await expect(screen().locator(".layer")).toHaveCount(1);
  await open(3);await expect(element("Text")).toHaveValue("PALM HOUSE");await act("Undo");await ready();
  await open(4);await open(3);await act("Redo");await ready();await expect(element("Text")).toHaveValue("PALM HOUSE");
  await act(["saved"]);await act(["reload"]);await ready();await act("Layers");
  await expect(element("Text")).toHaveValue("PALM HOUSE");report.persisted=true;
}

export async function masters(qa){
  const {studio,element,screen,button,report,act,receipt,capture}=qa;
  const {jobs,waitImages,src,open}=trace(qa);
  await act(["field","Project name","Palm House · Resolve"]);
  await element("Source images").setInputFiles([process.env.IMAGE_STUDIO_FIXTURES+"/portrait.png",process.env.IMAGE_STUDIO_MASTERS+"/Villa-native.png"]);
  await waitImages(2);
  await open(0);
  const original=await src(0);
  report.original=original;
  for(const [i,edge] of [4096,8192].entries()){
    await act("Enhance");await act(["pick","AI scale",String(edge)]);
    await act(["screen","enhance-"+edge]);
    receipt("resolve "+edge);
    await act("Enhance composition");
    await expect.poll(()=>jobs.length,{timeout:35000}).toBe(i+1);
    assert.equal(jobs[i].source,original);assert.equal(jobs[i].edge,edge);
    await act(["jobs"]);
    await waitImages(i+3,300000);
    await act(["screen","queue-"+edge]);
    await open(0);await act("Export");
    await act(["screen","export-"+edge]);
    await capture("master-"+edge+".png",()=>button(edge===4096?"Download source PNG":"Download full PNG").click());
    assert.equal(report.files.at(-1).sha256,await src(0));
    assert.deepEqual(report.files.at(-1).size,[edge,edge]);
    if(edge===4096){
      await capture("composition-4096.png",()=>button("Download image").click());
    }else{
      await act("100%");
      await expect.poll(()=>screen().locator(".proof").evaluate(i=>i.naturalWidth),{timeout:100000}).toBe(edge);
      await expect(screen().locator(".proof")).toBeVisible({timeout:110000});
      await act(["screen","master-actual"]);
    }
    await open(i+1);
    assert.equal(await src(i+1),original);
  }
  await act(["saved"]);
  report.masterChecks=true;
}

export async function retouch(qa){
  const {studio,screen,element,report,act,receipt,capture,button}=qa;
  const {jobs,waitImages,src,ready,open}=trace(qa);
  await act(["field","Project name","Retouch · reference check"]);
  await element("Source images").setInputFiles(["beach","perfume"].map(x=>process.env.IMAGE_STUDIO_FIXTURES+"/"+x+".png"));
  await waitImages(2);await open(0);
  const original=await src(0);report.original=original;
  await act("Background");await act("Remove background");receipt("cutout");
  await waitImages(3);assert.equal(jobs[0].source,original);
  await open(0);await act("Assets");await act(["pick","Compare","Side by side"]);
  await studio.waitForTimeout(1000);await act(["screen","cutout"]);
  await capture("cutout.png",()=>button("Download original").click());
  await open(2);
  const beach=await src(2);report.beach=beach;
  await act("Retouch");await act(["pick","Brush","Rectangle"]);
  await act(["drag",.27,.38,.41,.54]);await act(["saved"]);await ready();
  await act(["screen","retouch"]);
  await open(0);await open(2);
  for(const [i,operation] of ["Remove object","Replace selection · 1024 × 1024"].entries()){
    await act(["field","Describe your change","A small wooden sailboat in the turquoise water, sunny daylight"]);
    receipt(operation);await act(operation);await waitImages(4+i);
    assert.equal(jobs[i+1].source,beach);assert(jobs[i+1].mask);
    await act(["jobs"]);await act(["job",0,"Compare"]);await ready();
    await studio.waitForTimeout(650);await act(["screen","inpaint-"+i]);
    await act("Assets");await capture(i?"paint.png":"removed.png",()=>button("Download original").click());
    await open(3+i);await act("Retouch");
  }
  assert.equal(jobs[1].mask,jobs[2].mask);
  await act("Canvas");await act(["field","Canvas width",768]);await act(["field","Canvas height",768]);
  await act("Scale all");await ready();await act(["field","Left",128]);await act(["field","Right",128]);
  await act("Prepare extension");
  await expect(element("Describe your change")).toBeVisible({timeout:45000});
  await act(["field","Describe your change","Continue the palm trees, sea and tropical beach."]);
  receipt("extend");await act("Extend image · 1024 × 768");await waitImages(6);
  assert(jobs[3].source!==beach&&jobs[3].mask!==jobs[2].mask);
  await open(0);await act("Assets");await act(["screen","expanded-view"]);
  await capture("expanded.png",()=>button("Download original").click());
  await act(["saved"]);report.retouchChecks=true;await gallery(qa);
}

export async function switchModels(qa){
  const {studio,screen,element,report,act,receipt,button,capture}=qa;
  const {jobs,waitImages,src,model}=trace(qa);
  await act(["field","Project name","Ice and light"]);
  const prompt="Architectural editorial photograph of a sculptural blue glass cabin glowing in the snowy Alps at twilight, clean lines, falling snow, warm wood.";
  await act(["field","Prompt",prompt]);await model();await act(["details","Explore included models"]);
  const ids=["flux2-klein-4b","sdxl-base-1.0",...(process.env.IMAGE_STUDIO_PACKAGE==="1"?["z-image-turbo-bf16","flux2-klein-base-4b"]:[]),"flux2-klein-4b"];
  for(const [i,id] of ids.entries()){
    if(i)await act(["pick","Model",id]);
    await expect(element("Model")).toHaveValue(id);
    await expect(element("Prompt")).toHaveValue(prompt);
    await act(["details","Advanced settings"]);await act(["field","Seed",28622]);
    await act(["screen","switch-"+i]);receipt("generate "+id);
    await act("Generate · 1024 × 1024");
    await waitImages(i+1,240000);
    assert.equal(jobs.at(-1).model,id);
    await act("Assets");
    const row=await inspectCanvas(studio,".thumb >> nth=0");
    assert.equal(row.canvas,row.expected);assert.equal(await src(0),row.src);
    await capture("model-"+i+".png",()=>button("Download original").click());
    await act("Generate");
  }
  report.modelChecks=true;
  if(process.env.IMAGE_STUDIO_PACKAGE==="1")await study(qa,{jobs,waitImages,src});
  if(process.env.IMAGE_STUDIO_PACKAGE==="0"){
    await element("Source images").setInputFiles(process.env.IMAGE_STUDIO_MASTERS+"/Villa-native.png");
    await waitImages(ids.length+1);const native=await src(0);
    await act("Enhance");await act(["pick","AI scale","8192"]);await act("Enhance composition");
    receipt("confirm actual size");await waitImages(ids.length+2,300000);
    assert.equal(jobs.at(-1).source,native);
    await act(["thumb",0]);await act("Export");await act("100%");
    const master=screen().locator(".proof");
    await expect(master).toBeVisible({timeout:120000});
    await expect.poll(()=>master.evaluate(i=>i.naturalWidth),{timeout:100000}).toBe(8192);
    await master.evaluate(i=>i.decode());await expect(screen().locator(".decoding")).toBeHidden({timeout:45000});
    report.fullSize=await master.evaluate(i=>({width:i.naturalWidth,height:i.naturalHeight,src:i.getAttribute("src").split("/").pop()}));
    assert.equal(report.fullSize.src,await src(0));
    await act(["screen","master-actual"]);
    await capture("verified-8192.png",()=>button("Download full PNG").click());
    assert.equal(report.files.at(-1).sha256,report.fullSize.src);
    await act(["thumb",2]);await expect(screen().locator(".stage")).toHaveAttribute("aria-busy","false",{timeout:30000});
    await act("Layers");await act("Text");await act(["field","Text","ICE AND LIGHT"]);
    await act(["saved"]);const active=await src(2);
    await act(["cycle"]);
    await act("Layers");await expect(element("Text")).toHaveValue("ICE AND LIGHT");
    assert.equal(await src(2),active);assert.equal(await screen().locator(".thumb.on img").getAttribute("src"),await screen().locator(".thumb img").nth(2).getAttribute("src"));await act(["screen","recovered"]);
  }
}

// Intentionally different subjects in addition to the similar architecture edits.
async function gallery(qa){
  const {studio,screen,element,act,receipt,report}=qa;
  const {readdirSync}=await import("node:fs");
  await act("Projects");await act("New project");
  await expect(element("Prompt")).toBeVisible({timeout:30000});
  await act(["field","Project name","Portfolio · 20 frames"]);
  const names=readdirSync(process.env.IMAGE_STUDIO_FIXTURES).filter(name=>name.endsWith(".png")&&!name.endsWith("-typography.png"));
  const files=names.map(n=>process.env.IMAGE_STUDIO_FIXTURES+"/"+n);
  files.push(...["villa-0","night"].map(n=>process.env.IMAGE_STUDIO_VIEWS+"/"+n+".png"));
  assert.equal(files.length,20);
  receipt("portfolio import");await element("Source images").setInputFiles(files);
  await expect(screen().locator(".tile")).toHaveCount(20,{timeout:210000});
  report.portfolio=[];
  for(let i=0;i<20;i++){
    const row=await inspectCanvas(studio,(i%2?".tile button":".thumb")+" >> nth="+i);
    assert.equal(row.canvas,row.expected);
    assert.equal(await screen().locator(".thumb.on").getAttribute("data-asset"),await screen().locator(".tile button.on").getAttribute("data-asset"));
    report.portfolio.push(row);
    if([0,5,10,14,19].includes(i))await act(["screen","portfolio-"+i]);
    receipt("portfolio "+(i+1));await studio.waitForTimeout(740);
  }
  assert.equal(new Set(report.portfolio.map(r=>r.canvas)).size,20);
  await act(["saved"]);
}

// A separate reference study tests stronger prompts where the initial output barely moved.
async function study(qa,traceInfo){
  const {screen,element,act,receipt,capture,button,report}=qa;
  const {jobs,waitImages,src}=traceInfo;
  await act("Projects");await act("New project");
  await expect(element("Prompt")).toBeVisible({timeout:30000});
  await act(["field","Project name","Palm House · alternate framing"]);
  await element("Source images").setInputFiles(process.env.IMAGE_STUDIO_VIEWS+"/villa-0.png");
  await waitImages(1);const original=await src(0);
  assert.equal(original,"32564b8c5ec78454771953d648efc6c7b74b4ed6a2d0c8ca1b7cbb816262f877");
  await act("Edit with AI");await act(["pick","Model","flux2-klein-4b"]);
  const pairs=[
    ["left","Rotate the camera 60 degrees to the left around the building. A dramatic oblique view down the left wall, with the corner at frame right, the pool receding diagonally into the distance. Wide establishing shot from the shaded side garden showing two perpendicular walls."],
    ["right","Change to an extreme three-quarter view from the right, camera orbit 65 degrees to the right, long right exterior wall and side passage dominate the foreground, pool on the left. Strong diagonal perspective. Wide-angle architectural photograph."],
    ["entrance","Show the opposite side of the house seen from the road. Replace the swimming pool with a cobblestone driveway, tropical front garden, large oak entry door and slatted garage. Photograph from across the street facing the entrance, architecture magazine."],
    ["drone","Transform into a high-altitude aerial photograph taken from 80 meters above. The camera looks straight down at the flat white roof. Top-down plan view, whole property is small in the center, rectangular turquoise pool, garden boundary and palm crowns visible from overhead. No horizon."],
    ["left-2","Show this villa from a new viewing angle, the far left corner. Rotate the building 45 degrees clockwise in the image. Diagonal pool, wide entire villa in three-quarter perspective centered in a landscaped garden."],
    ["right-2","Photograph the same villa from a different angle. Rotate the house 45 degrees counterclockwise. Look back across the length of the pool toward the building from its right-hand end. Wide corner view, two facades and a long side lawn."] ];
  const start=jobs.length;
  for(const [i,[name,prompt]] of pairs.entries()){
    if(i<4)await act(["pick","Architecture study",["Left side","Right side","Street entrance","Drone view"][i]]);
    else await act(["field","Describe your change",prompt]);
    await expect(element("Describe your change")).toHaveValue(prompt);
    if(!await element("Seed").isVisible())await act(["details","Advanced settings"]);
    await act(["field","Seed",40380+i]);
    receipt("alternate "+name);await act("Create variation · 1024 × 1024");
    await expect.poll(()=>jobs.length,{timeout:45000}).toBe(start+i+1);
    assert.equal(jobs.at(-1).source,original);
    await expect(button("Create variation · 1024 × 1024")).toBeEnabled({timeout:45000});
  }
  await waitImages(pairs.length+1,250000);await act("Assets");
  report.alternates=[];
  for(const [i,[name]] of pairs.entries()){
    const row=await inspectCanvas(qa.studio,".thumb >> nth="+(pairs.length-i-1));
    assert.equal(row.canvas,row.expected);report.alternates.push({...row,name});
    await capture("angle-"+name+".png",()=>button("Download original").click());
    assert.equal(report.files.at(-1).sha256,row.src);
    await act(["screen","angle-"+name+"-view"]);
  }
  await act(["saved"]);
}

// Exercise an owner-bound project exported from the 4090 in a different
// workspace. Compare both visible composited canvases AND downloaded files.
export async function reopen(qa){
  const {act,element,screen,report,button,capture,receipt}=qa;
  const {waitImages,open,ready}=trace(qa);
  const {readFileSync}=await import("node:fs");
  const {createHash}=await import("node:crypto");
  const path=process.env.IMAGE_STUDIO_VIEWS;
  const transfer=JSON.parse(readFileSync(path+"/receipt.json","utf8"));
  const file=path+"/palm-house.csproject";
  const archiveHash=createHash("sha256").update(readFileSync(file)).digest("hex");
  assert(transfer.logout&&transfer.final_state==="TERMINATED"&&transfer.files.some(f=>f.sha256===archiveHash));
  report.archiveHash=archiveHash;
  await act("Projects");receipt("inspect owner archive");
  await element("Import signed project").setInputFiles(file);
  await act(["confirmImport"]);
  await waitImages(9);
  const expected=transfer.villas.slice(4).concat(transfer.villas.slice(0,4)).map(r=>r.src);
  const listed=()=>screen().locator(".thumb img").evaluateAll(images=>images.map(i=>i.getAttribute("src").split("/").pop()));
  assert.deepEqual(await listed(),expected);
  report.transfer=true;receipt("imported nine originals");
  const text=["PALM HOUSE","AT DUSK"];
  const view=async(index,step)=>{
    await ready();
    await expect(screen().locator(".decoding")).toBeHidden({timeout:45000});
    const src=await screen().locator(".thumb.on img").getAttribute("src");
    assert.equal(src.split("/").pop(),expected[index]);
    await act("Layers");await expect(element("Text")).toHaveValue(text[index===8?0:1]);
    await ready();await expect(screen().locator(".plane")).toBeVisible();
    const rgba=await screen().locator(".plane canvas").nth(1).evaluate(async c=>{
      const bytes=c.getContext("2d").getImageData(0,0,c.width,c.height).data;
      return Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes))).map(n=>n.toString(16).padStart(2,"0")).join("");
    });
    await act(["screen",step+"-view"]);await act("Export");
    await capture(step+".png",()=>button("Download image").click());
    const exported=report.files.at(-1);
    assert.deepEqual(exported.size,[1024,1024]);
    assert.notEqual(exported.sha256,expected[index]);
    return {rgba,source:expected[index],file:exported.sha256};
  };
  report.beforeStop=[];
  for(const idx of [8,0]){
    await open(idx);await act("Layers");await act("Text");await act(["field","Text",text[idx===8?0:1]]);
    await act(["saved"]);
    report.beforeStop.push(await view(idx,"canvas-"+idx));
  }
  assert.notEqual(report.beforeStop[0].rgba,report.beforeStop[1].rgba);
  await act(["saved"]);await act(["cycle"]);
  await waitImages(9);
  assert.deepEqual(await listed(),expected);
  report.afterStart=[];
  for(const idx of [0,8]){
    if(idx===8)await open(idx);
    const proof=await view(idx,"restored-"+idx);
    assert.deepEqual(proof,report.beforeStop[idx===8?0:1]);
    report.afterStart.push(proof);
  }
  await act(["saved"]);receipt("matched two restored compositions");
}
