// All authoring operations use visible controls. Read-only requests capture outputs, job times and digests.
import {takes} from "./phase252-films.mjs";
import {expect} from "@playwright/test";
import assert from "node:assert/strict";
import {join,resolve} from "node:path";
import {writeFileSync} from "node:fs";
import {createHash} from "node:crypto";
const large="wan22-t2v-a14b-fp8",reference="wan22-i2v-a14b-fp8",compact="wan22-ti2v-5b";
const opening="Photorealistic aerial travel cinematography. One smooth unbroken forward glide above a crystal clear turquoise lagoon toward the tip of a lush tropical island at sunrise. On the right, a crescent of pristine white sand curves into the distance below dense green coconut palms. On the left, tiny ripples in the transparent water catch warm gold reflections. Fine white surf washes gently ashore. Low peach sunlight from the right grazes the palm canopy. Stable level horizon in the upper third, constant speed, natural parallax, fine realistic ocean textures, subtle film color.";
const avoid="aircraft, quadcopters, drones, propellers, wings, camera equipment, shadows of equipment, people, boats, buildings, letters, text, watermarks, logos, jitter, cuts, roll, time lapse, underwater, flicker, morphing coastline, oversaturated colors, illustration";
const coast=[
  [large,false,opening],
  [reference,true,"Continue flying forward past the same crescent of palms, gradually descending toward the turquoise water. The shoreline gently curves to the right."],
  [compact,true,"Glide forward just above the clear lagoon, wavelets sliding across the foreground, the same island on the right, the sun just above the horizon."],
  [compact,false,"Macro shot of tiny wavelets at the edge of a tropical lagoon. Warm sunrise backlight through translucent aquamarine water, crisp detail on a single line of white foam, fine sand, very shallow focus. Camera glides low along the shore."],
  [compact,true,"The wave recedes, leaving tiny rivulets and sparkling reflections on the wet sand. Smooth lateral tracking camera."],
  [compact,false,"Photorealistic tropical travel film. Camera slowly rises through lush palm fronds with morning dew. Warm light shines between the leaves revealing a turquoise lagoon in the distance. Gentle breeze. Natural detail."],
  [compact,true,"Continue rising through the gently moving palm canopy, opening onto the sunlit aquamarine lagoon. Preserve natural colors."],
  [compact,false,"Vertical overhead aerial film shot looking straight down at an empty white sand beach on the right and a clear turquoise sea on the left. The slow curling surf paints a delicate lace edge. Stable dolly gently moves forward, early golden light."],
  [compact,true,"Fly forward at constant altitude along the edge of the surf as the foam washes up the sand."],
  [compact,false,"Low aerial pass across translucent blue water, rippled pale sand and dark coral silhouettes visible through the shallow lagoon. A warm streak of morning sun glitters on the surface, slight ocean swell, no land in frame. Photorealistic, steady tracking."],
  [compact,true,"Glide across the same shimmering shallow water toward the reef, slight waves move in from the left."],
  [compact,false,"Cinematic wide view from the shade of coconut palms framing an empty island beach. Slow push toward the luminous turquoise water and pale gold morning sky. Leaves sway in the warm breeze. Natural tropical colors."],
  [compact,true,"Move forward out of the shade, holding the same horizon and pale gold light as gentle waves break."],
  [compact,false,"A tranquil aerial sunrise, the camera slowly pulls away from a tiny island covered in palms, curved white sand in the distance, open calm turquoise lagoon fills the foreground. Pale apricot sky. Clear natural textures, cinematic travel photography."],
  [compact,true,"Continue pulling back steadily, revealing the glowing coastline in the distance and a wide expanse of still blue water in the foreground."],
];
export async function create({studio:s,out,report,title,record,wait,pending,film}){
  const quick=film?film.shots.length<10:["blackwell","essential","recovery"].includes(report.mode);
  const shots=report.thermalProbe?[[report.count===4?large:compact,false,opening]]:film?takes(film):report.mode==="blackwell"?[[large+"-5gpu",false,opening],...coast.slice(1,3)]:
    quick?coast.slice(3,5):coast;
  const room=s.locator(".cut"), inspect=room.locator(".cut-inspector");
  const button=(name,root=room)=>root.getByRole("button",{name,exact:true}).first();
  const click=(name,root)=>button(name,root).click();
  const field=(name,root=room)=>root.getByLabel(name,{exact:true}).first();
  const select=(name,root=room)=>root.getByRole("combobox",{name,exact:true}).first();
  const set=async(name,value,root=inspect)=>{
    const f=root.getByLabel(name).first();
    await f.fill(String(value));await f.blur();await wait(160);
  };
  const nav=room.locator(".cut-nav");
  const base=s.url().split(/[?#]/)[0].replace(/\/$/,"");
  const url=path=>base+"/proxy/api/creator/"+path;
  const read=async path=>{
    const response=await s.request.get(url(path),{maxRedirects:0,timeout:30000});
    assert(response.ok());return response.json();
  };
  const saveMedia=async(href,file)=>{
    const target=new URL(href);
    assert(target.origin===new URL(base).origin&&target.href.startsWith(base+"/"));
    const response=await s.request.get(href,{maxRedirects:0,timeout:120000});
    assert(response.ok());
    const content=await response.body();
    assert(content.length>256);
    writeFileSync(join(out,file),content);
    return createHash("sha256").update(content).digest("hex");
  };
  async function submit(route,action,file) {
    if (!pending.id) {
      const [answer]=await Promise.all([s.waitForResponse(r=>new URL(r.url()).pathname.endsWith("/api/creator/"+route)
        &&r.request().method()==="POST",{timeout:30000}),action()]);
      if(!answer.ok()){report.response_status=answer.status();throw Error("Submission rejected");}
      const initial=await answer.json();
      assert(initial.id);
      Object.assign(pending,{id:initial.id,file,start:Date.now(),phases:[]});
    }
    assert.equal(pending.file,file);
    report.pending=true;
    await click("Queue",nav);
    const {start,phases}=pending;
    let job=await read("jobs/"+pending.id);
    while(Date.now()-start<(report.thermalProbe?360000:1000000)) {
      const phase=job.operation||job.state;
      if(phases.at(-1)?.name!==phase){
        phases.push({name:phase,observed_s:(Date.now()-start)/1000});
        record(file+" · "+phase);
      }
      if(job.state==="completed")break;
      assert(!["cancelled","failed"].includes(job.state));
      await wait(2400);
      job=await read("jobs/"+pending.id);
    }
    assert.equal(job.state,"completed");
    const {renderer,seed,steps,prompt,width,height,length,fps,seconds,revision,intensity,negative_prompt}=job.settings;
    const asset={file,renderer,seed,steps,prompt,width,height,length,fps,seconds,revision,intensity,negative_prompt,
      conditioned:!!job.settings.continue_from,handoff:job.settings.handoff,duplicate:job.settings.duplicate_boundary,phases,created:job.created_at,started:job.started_at,finished:job.finished_at,
      elapsed_seconds:job.finished_at-job.started_at,output_frames:job.output.frames,output_fps:job.output.fps,
      output_width:job.output.width,output_height:job.output.height};
    if(job.output.url)asset.sha256=await saveMedia(base+"/proxy/"+job.output.url+"?download=1",file);
    else {
      await click("Media",nav);
      const cards=room.locator(".cut-asset");
      const box=cards.filter({hasText:job.output.file}).or(cards.and(room.getByTitle(job.output.file)));
      const link=box.getByRole("link",{name:"Download"}).first();
      await expect(link).toBeVisible({timeout:26000});
      asset.sha256=await saveMedia(await link.evaluate(a=>a.href),file);
    }
    report.jobs.push(asset);report.pending=false;delete pending.id;
    record("retained "+file);
    return job;
  }
  await expect(room).toBeVisible();
  const name=field("Project name");
  if(!report.named) {
    record("save new project");
    await name.fill(title);await name.blur();
    await expect(s.locator("#creator-save-state")).toHaveText("Saved",{timeout:20000});
    report.named=true;
  }
  const clips=room.locator('[data-track="video"] [data-clip]');
  if(film?.cross){
    // Use the existing signed-run native 720p source. Deliberately shorten it
    // before sampling so the raw file's last frame cannot pass this check.
    if(!report.uploader){
      record("upload, replace, remove and recall a reference");
      await click("Generate",nav);
      await select("Creation").selectOption("image");
      await select("Generation model").selectOption(reference);
      const left=room.locator(".cut-left"),image=left.locator(".cut-ref .creator-reference");
      await room.locator(".grip-left").press("Home");
      await s.screenshot({path:join(out,"uploader.png")});
      const pick=async file=>{
        const [response]=await Promise.all([
          s.waitForResponse(r=>r.request().method()==="POST"&&new URL(r.url()).pathname.endsWith("/creator/references/import")),
          image.locator('input[type="file"]').setInputFiles(resolve("web/public/brand/"+file))
        ]);
        assert(response.ok());const result=await response.json();
        await expect(image.locator("figcaption")).toContainText(result.width+" × "+result.height);
        return result;
      };
      if(!await button("Replace",image).isVisible())await pick("coresome-horizontal-dark.png");
      await expect(button("Replace",image)).toBeVisible();
      const last=await pick("coresome-horizontal-light.png");
      await s.screenshot({path:join(out,"uploader-filled.png")});
      await click("Remove image",image);
      await click("Saved images",image);
      await select("Workspace references").selectOption(last.id);
      await expect(button("Remove image",image)).toBeVisible();
      await room.locator(".grip-left").press("Enter");
      report.uploader=true;
    }
    if(!report.imported){
      record("import qualified 720p source");
      await click("Media",nav);
      const source=resolve("docs/evidence/phase22/wan-native/1280x720-49/sample.mp4");
      await field("Import media").setInputFiles(source);
      await expect(button("Add to timeline")).toBeVisible({timeout:60000});
      await click("Add to timeline");
      await expect(clips).toHaveCount(1);
      await set("Length (frames)",44);
      await expect(s.locator("#creator-save-state")).toHaveText("Saved",{timeout:20000});
      report.imported=true;
    }
    if(!report.jobs.some(j=>j.file==="scene-02.mp4")){
      record("confirm conversion at trimmed frame 44");
      await clips.first().click();
      await click("Continue this shot",room.locator(".cut-monitor"));
      await expect(select("Generation model")).toHaveValue(reference);
      await expect(room.locator(".cut-source small")).toContainText("Frame 44");
      await field("Prompt").fill(film.shots[0]);
      const confirm=field("Fit entire frame");
      await expect(confirm).not.toBeChecked();
      await expect(room.locator(".cut-adapt")).toContainText("1280 × 720");
      await confirm.check();
      await s.screenshot({path:join(out,"converted.png")});
      const result=await submit("jobs",()=>click("Generate continuation",room.locator(".cut-left")),"scene-02.mp4");
      assert(result.settings.handoff.converted&&result.settings.handoff.index===43&&result.settings.continue_from);
      const parent=await read("jobs/"+result.settings.continue_from);
      assert.equal(parent.output.width,1280);
      assert.equal(parent.output.frames,49);
      await saveMedia(base+"/proxy/"+parent.output.url,"imported.mp4");
      await saveMedia(base+"/proxy/api/creator/media/"+result.id+"/prepared","prepared.png");
      await saveMedia(base+"/proxy/api/creator/media/"+parent.id+"/frame-43","visible.png");
      await expect(clips).toHaveCount(2,{timeout:25000});
      report.converted=true;
    }
    if(!report.jobs.some(j=>j.file==="scene-03.mp4")){
      record("continue through TI2V on the same timeline");
      await clips.nth(1).click();
      await click("Continue this shot",room.locator(".cut-monitor"));
      await select("Generation model").selectOption(compact);
      await expect(room.locator(".cut-source small")).toContainText("Frame 49");
      await field("Prompt").fill(film.shots[1]);
      const result=await submit("jobs",()=>click("Generate continuation",room.locator(".cut-left")),"scene-03.mp4");
      assert(result.settings.handoff&&!result.settings.handoff.converted&&result.settings.continue_from);
      await expect(clips).toHaveCount(3,{timeout:25000});
      report.switched=true;
    }
    shots.length=0;
    report.edited=true;
  }
  if(report.mode==="recovery"&&!report.cancelled) {
    record("verify cancellation and memory recovery");
    await click("Generate",nav);
    await select("Generation model").selectOption(large);
    await select("Creation").selectOption("text");
    await field("Prompt").fill(opening);
    await select("Aspect & native resolution").selectOption("16:9");
    await select("Native duration").selectOption("49");
    await select("When complete").selectOption("library");
    const [submission]=await Promise.all([
      s.waitForResponse(r=>new URL(r.url()).pathname.endsWith("/api/creator/jobs")&&r.request().method()==="POST"),
      click("Generate clip",room.locator(".cut-left"))
    ]);
    assert(submission.ok());
    const {id}=await submission.json();
    assert(/^[a-f0-9-]{36}$/.test(id));
    await click("Queue",nav);
    const path="jobs/"+id;
    await expect.poll(async()=>(await read(path)).operation,{timeout:55000}).toMatch(/Loading weights|distributed|Generating motion/);
    await s.screenshot({path:join(out,"cancellation.png")});
    const [cancel]=await Promise.all([
      s.waitForResponse(r=>new URL(r.url()).pathname.endsWith("/api/creator/"+path+"/cancel")),
      s.locator('[data-queue-action="'+id+':Cancel"]').click()
    ]);
    assert(cancel.ok());
    await expect.poll(async()=>(await read(path)).state,{timeout:70000}).toBe("cancelled");
    const stopped=await read(path);
    assert(!stopped.output && stopped.started_at && stopped.finished_at);
    report.cancelled={renderer:stopped.settings.renderer,elapsed:stopped.finished_at-stopped.started_at};
    record("cancellation confirmed");
    await s.screenshot({path:join(out,"cancelled.png")});
  }
  for(let n=0;n<shots.length;n++){
    const file="scene-"+String(n+1).padStart(2,"0")+".mp4";
    if(report.jobs.some(x=>x.file===file))continue;
    const [model,follow,prompt]=shots[n];
    // On ambiguous POST delivery, reconcile the visible queue before touching
    // Generate again. Only one matching take on this exact test project can resume.
    if(film&&report.errors.some(e=>e.stage==="compose "+file||e.stage.startsWith(file+" · "))){
      const queue=await read("queue");
      const project=queue.projects.find(p=>p.title===title);
      assert(project);
      const found=queue.jobs.filter(j=>j.settings.project_id===project.id&&j.settings.seed===film.seed+n
        &&j.settings.renderer===model&&j.kind==="video");
      if(found.length){
        assert.equal(found.length,1);
        const j=found[0];
        if(!pending.id)Object.assign(pending,{id:j.id,file,start:j.created_at*1000,phases:[]});
        assert.equal(pending.id,j.id);
        record("resume existing take "+file);
        await submit("jobs",()=>{throw Error("Never replay an accepted take");},file);
        await expect(room.locator(".cut-detail")).toContainText("/ "+(n+1)+" clips",{timeout:30000});
        await clips.nth(n).click();
        continue;
      }
    }
    record("compose "+file);
    await click("Generate",nav);
    if(follow){
      await clips.nth(n-1).click();
      await click("Continue this shot",room.locator(".cut-monitor"));
      await expect(select("Creation")).toHaveValue("next");
      await expect(select("Reference frame")).toHaveValue("last");
      await expect(room.locator(".cut-source small")).toContainText("Frame ");
      if(film?.chain)await expect(select("Generation model")).toHaveValue(reference);
      await s.screenshot({path:join(out,"reference-"+n+".png")});
    }else await select("Creation").selectOption("text");
    report.models=[...new Set([...(report.models||[]),...await select("Generation model").locator("option").evaluateAll(items=>items.map(item=>item.value))])];
    if(await select("Generation model").inputValue()!==model)await select("Generation model").selectOption(model);
    await field("Prompt").fill(prompt);
    await select("Aspect & native resolution").selectOption("16:9");
    await select("Native duration").selectOption("49");
    const advanced=room.locator("details").filter({hasText:"Advanced settings"}).filter({visible:true}).first();
    if(!await field("Seed (optional)").isVisible())await advanced.locator("summary").click();
    await field("Seed (optional)").fill(String((film?.seed??614275)+n));
    await field("Avoid").fill(film?"watermarks, people, letters, text, aircraft, propellers, drones, wings, camera shadows, handheld shake, cuts, flicker, artifacts, morphing, low quality, oversaturated, illustration":avoid);
    if(!follow)await select("When complete").selectOption("insert");
    else await expect(room.locator(".cut-source small")).toContainText("Frame ");
    await s.screenshot({path:join(out,"prompt-"+n+".png")});
    const result=await submit("jobs",()=>click(follow?"Generate continuation":"Generate clip",room.locator(".cut-left")),file);
    assert.equal(result.settings.renderer,model);
    if(follow){
      assert(result.settings.continue_from&&result.settings.handoff.point==="last");
      const parent=await read("jobs/"+result.settings.continue_from);
      assert.equal(parent.settings.seed,(film?.seed??614275)+n-1);
      assert.equal(result.settings.handoff.index,parent.output.frames-1);
      assert.equal(result.settings.handoff.converted,false);
      const prepared=await saveMedia(base+"/proxy/api/creator/media/"+result.id+"/prepared","condition-"+n+".png");
      const source=await saveMedia(base+"/proxy/"+parent.output.last_frame_url,"end-"+n+".png");
      Object.assign(report.jobs.at(-1),{prepared,source,source_seed:parent.settings.seed});
    }
    await expect(clips.first()).toBeVisible({timeout:20000});
    await expect(room.locator(".cut-detail")).toContainText("/ "+(n+1)+" clips",{timeout:25000});
    if(n===0)await clips.first().click();
    await wait(800);
    if(n===1||n===8)await s.screenshot({path:join(out,"next-"+n+".png")});
  }
  if(report.thermalProbe)return;
  if(report.mode==="recovery"&&!report.mediaDrop) {
    record("drag source, cut, paste and ripple delete");
    await click("Media",nav);
    await expect(clips).toHaveCount(2);
    const source=room.locator(".cut-asset").filter({hasText:"Add to timeline"}).first();
    await source.dragTo(room.locator('[data-track="video"]'),{targetPosition:{x:101,y:25}});
    await expect(clips).toHaveCount(3);
    await s.screenshot({path:join(out,"media-drop.png")});
    await click("Cut");await expect(clips).toHaveCount(2);
    await click("Paste");await expect(clips).toHaveCount(3);
    await click("Undo");await expect(clips).toHaveCount(2);
    await click("Undo");await expect(clips).toHaveCount(3);
    await click("Undo");await expect(clips).toHaveCount(2);
    await clips.nth(1).click();
    await click("Duplicate");await expect(clips).toHaveCount(3);
    await click("Ripple delete");await expect(clips).toHaveCount(2);
    report.mediaDrop=true;
  }
  if(film?.chain&&!report.edited){
    record("trim and split on timeline");
    await clips.first().click();
    await s.locator("body").click({position:{x:6,y:6}});
    for(let i=0;i<18;i++)await s.keyboard.press("ArrowRight");
    await click("Split");await expect(clips).toHaveCount(shots.length+1);
    await click("Undo");await expect(clips).toHaveCount(shots.length);
    await click("Redo");await expect(clips).toHaveCount(shots.length+1);
    // A split creates a new clip. Verify the last clip by time before
    // applying a closing fade, regardless of insertion order or focus.
    const lastId=await clips.evaluateAll(list=>list.sort((a,b)=>parseFloat(b.style.left)-parseFloat(a.style.left))[0].dataset.clip);
    await room.locator('[data-clip="'+lastId+'"]').click();
    await expect(inspect.getByLabel("Start frame").first()).toHaveValue(String((shots.length-1)*49));
    const length=inspect.getByLabel("Length (frames)");
    await set("Length (frames)",Number(await length.inputValue())-2);
    await set("Fade out",9);
    await expect(s.locator("#creator-save-state")).toHaveText("Saved",{timeout:20000});
    report.edited=true;
    await s.screenshot({path:join(out,"trim.png")});
  }
  if(quick&&!report.edited) {
    await clips.first().click();
    await set("Trim start",1);
    await clips.nth(1).click();
    await set("Cross dissolve",4);
    report.edited=true;
  }
  if(!report.edited) {
    record("cut, trim and reorder");
    const zoom=field("Timeline zoom");
    await zoom.focus();await zoom.press("Home");await zoom.blur();await wait(550);
    await expect(clips).toHaveCount(shots.length);
    await clips.first().click();
    await s.locator("body").click({position:{x:6,y:6}});
    for(let i=0;i<18;i++)await s.keyboard.press("ArrowRight");
    await click("Split");await expect(clips).toHaveCount(shots.length+1);
    await click("Undo");await expect(clips).toHaveCount(shots.length);
    await click("Redo");await expect(clips).toHaveCount(shots.length+1);
    await clips.first().click();await set("Trim start",1);
    await wait(1200);
    const from=await clips.nth(6).boundingBox(),to=await clips.nth(9).boundingBox();
    await s.mouse.move(from.x+from.width/2,from.y+18);
    await s.mouse.down();await s.mouse.move(to.x+to.width/2,to.y+18,{steps:18});await s.mouse.up();
    await wait(500);await click("Undo");
    await clips.nth(4).click();await set("Cross dissolve",6);
    await clips.nth(8).click();await set("Cross dissolve",4);
    await wait(1800);report.edited=true;
  }
  if(!report.jobs.some(j=>j.file==="score.wav")){
    record("compose soundtrack");
    await click("Audio",nav);
    await field("Music prompt").fill(film?.music??"Original instrumental score for sunrise over a tropical island. Airy resonant piano, warm analogue pads, soft strings building to an expansive gentle swell, no vocals.");
    await field("Mood").fill("peaceful, hopeful");await field("Genre").fill(film?.genre??"cinematic ambient");
    await select("When adding to timeline").selectOption("project");
    await select("Music duration").selectOption(film?.chain?"30":quick?"10":report.mode==="tide"?"30":"60");
    await field("Music seed (optional)").fill(String(film?film.seed+200:618401));
    await submit("projects/soundtrack",()=>click("Generate soundtrack"),"score.wav");
  }
  if(!report.music) {
    await click("Media",nav);
    const box=room.locator(".cut-asset").filter({hasText:/Soundtrack(?:-| · )/}).first();
    await click("Add audio",box);
    await expect(room.locator('[data-track="music"] .cut-wave')).toBeAttached({timeout:25000});
    await set("Trim start",report.mode==="tide"?24:48);await set("Clip gain",.65);await set("Fade in",18);await set("Fade out",44);
    report.music=true;
  }
  if(!report.jobs.some(j=>j.file==="surf.wav")){
    record("generate ambience");
    await click("Audio",nav);await field("Sound description").fill(film?.effect??"Gentle ocean surf rolling onto warm sand");
    await field("Effect duration (seconds)").fill(film?.chain?"20":quick?"10":report.mode==="tide"?"25":"34");await field("Effect seed (optional)").fill(String(film?film.seed+400:614279));
    await submit("projects/effect",()=>click("Generate sound effect"),"surf.wav");
  }
  if(!report.ambience){
    await click("Media",nav);
    await click("Add as ambience",room.locator(".cut-asset").filter({hasText:/Effect(?:-| · )/}).first());
    await expect(room.locator('[data-track="ambience"] .cut-wave')).toBeAttached({timeout:25000});
    await set("Start frame",0);await set("Clip gain",.3);await set("Length (frames)",film?.chain?285:quick?(film?.count===1?90:76):report.mode==="tide"?570:510);
    await set("Fade in",22);await set("Fade out",44);report.ambience=true;
  }
  if(["essential","glass"].includes(report.mode)){
    for(const [kind,route,source] of [["Soundtrack","soundtrack","score.wav"],["Effect","effect","surf.wav"]]){
      const file="alternate-"+source;
      if(report.jobs.some(job=>job.file===file))continue;
      record("regenerate "+kind);
      await click("Media",nav);
      const take=room.locator(".cut-asset").filter({hasText:new RegExp(kind+"(?:-| · )")}).first();
      await submit("projects/"+route,()=>click("Regenerate",take),file);
      const previous=report.jobs.find(job=>job.file===source),next=report.jobs.find(job=>job.file===file);
      assert(previous.seed!==next.seed && previous.sha256!==next.sha256);
      await click("Media",nav);
      await expect(room.locator(".cut-asset").filter({hasText:new RegExp(kind+"(?:-| · )")})).toHaveCount(2,{timeout:25000});
    }
  }
  if(!film?.chain&&!film?.cross&&(report.mode==="essential"||film)&&!report.voice&&!report.previewed_languages) {
    await click("Audio",nav);
    const voices=s.locator("#creator-narration-voice");
    const available=await voices.locator("option").evaluateAll(options=>options.map(o=>o.value));
    assert.equal(available.length,5);
    report.voices??=[];
    for(const voice of available){
      if(report.voices.includes(voice))continue;
      record("preview "+voice);
      await voices.selectOption(voice);
      const [preview]=await Promise.all([
        s.waitForResponse(r=>r.request().method()==="POST"&&new URL(r.url()).pathname.endsWith("/api/creator/narration")),
        click("Preview voice")
      ]);
      assert(preview.ok());
      const player=s.locator("#creator-narration-player");
      await expect(player).toBeVisible();
      await expect.poll(()=>player.evaluate(p=>p.duration>0&&p.readyState>=2)).toBe(true);
      report.voices.push(voice);
      await wait(3400);
    }
    if(report.mode==="tide"){
      report.previewed_languages=true;
    }else{
      await voices.selectOption(available.find(v=>v.startsWith("en_")));
      await s.locator("#creator-narration-text").fill(film?.voice??"First light.");
      await s.locator("#creator-narration-captions").check();
      await click("Generate scene narration");
      await expect(room.locator('[data-track="voice"] [data-clip]').first()).toBeVisible({timeout:30000});
      await expect(room.locator('[data-track="caption"] [data-clip]').first()).toBeVisible();
      report.voice=true;
      await s.screenshot({path:join(out,"voice.png")});
    }
  }
  if(report.mode==="recovery"&&!report.mixer) {
    record("verify mixer controls");
    for (const name of ["Music","Solo Music","Ambience","Solo Ambience"]) {
      const control=button(name,room.locator(".cut-timeline"));
      await control.click();
      await expect(control).toHaveAttribute("aria-pressed","true");
      await control.click();
      await expect(control).toHaveAttribute("aria-pressed","false");
    }
    report.mixer=true;
  }
  if(!quick&&!report.branded) {
    record("closing title and logo");
    await click("Media",nav);
    await field("Import media").setInputFiles(resolve("web/public/brand/coresome-horizontal-dark.png"));
    await expect(button("Add logo")).toBeVisible({timeout:24000});
    await click("+ Title");
    const text=inspect.locator("textarea");await text.fill(film?.title??"FIRST LIGHT");await text.blur();
    await set("Length (frames)",48);await set("Start frame",report.mode==="tide"?522:463);
    await set("Y · %",43);await set("Fade in",10);await set("Fade out",10);
    await click("Add logo");
    await set("Length (frames)",48);await set("Start frame",report.mode==="tide"?522:463);
    await set("X · %",50);await set("Y · %",63);await set("Fade in",10);await set("Fade out",10);
    await wait(2200);report.branded=true;
  }
  if(!report.previewed){
    record("preview complete timeline");
    await click("Generate",nav);
    await clips.first().click();await click("Play");await wait(film?.chain?19800:quick?11000:34200);
    await s.screenshot({path:join(out,"composition.png")});
    report.previewed=true;
  }
  if(!report.final_export) {
    record("export synchronized 1080p");
    await click("Export MP4");
    const dialog=s.locator(".cut-export");
    await select("Resolution",dialog).selectOption("1080");
    await select("Frame rate",dialog).selectOption("24");
    await field("Output name",dialog).fill(film?.title??"First Light");
    const result=await submit("projects/export-timeline",()=>click("Queue MP4",dialog),film?"Film.mp4":"First-Light.mp4");
    assert(result.output.width===1920&&result.output.height===1080&&result.output.exported_audio);
    assert(result.output.frames/result.output.fps>=(film?.chain?15:quick?3:report.mode==="tide"?20:30)&&result.output.frames/result.output.fps<=(film?.chain?25:60));
    report.final_export=true;
    await wait(5000);
    await s.screenshot({path:join(out,"delivery.png")});
  }
}
