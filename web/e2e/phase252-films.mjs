// Test-owned, original creative briefs. No customer assets or generation services outside the rental.
import {expect} from "@playwright/test";
import {createHash} from "node:crypto";
import {readFileSync} from "node:fs";
import {join} from "node:path";
import assert from "node:assert/strict";

const wide="wan22-t2v-a14b-fp8", still="wan22-i2v-a14b-fp8", wan="wan22-ti2v-5b";
const alps=[
  "Aerial tracking shot approaching a single snow covered pyramid mountain in the Alps at dawn. The snowy peak glows coral pink above a sea of slow rolling clouds in the valley. Dark craggy rock in the foreground slides beneath the camera. One continuous smooth forward flight, long blue shadows, soft peach light, fine textures of rock and ice.",
  "Continue the same slow flight forward. The dark ridge drops away below the camera as soft clouds curl across the base of the luminous, pink snow peak. Stable level horizon.",
  "Glide across the same illuminated bank of clouds as a shaft of amber morning light breaks through. Preserve the peak, its scale and the direction of the light.",
  "Close tracking shot of a ridge of deep untouched snow catching the first salmon light in the Alps. Fine crystals of windblown snow lift from the crest and drift to the right against a dark blue background.",
  "Follow the same delicate trail of snow crystals blowing over the ridge in the warm sunrise. Long blue shadows.",
  "Medium telephoto alpine wildlife landscape, a dark pine tree on the left covered in fresh frost, ethereal golden fog glowing between still trees on a snow covered mountainside. Slow lateral track.",
  "Continue tracking behind the same frosted pine in the mist. Golden sunbeams filter between the branches.",
  "Aerial view looking straight down into a blue glacial crevasse curving like a ribbon through a pristine ivory snowfield. Slow glide along its edge. Fine cracks in the ice, late sunrise.",
  "Continue drifting above the same winding crevasse. Glints of sunlight dance on crystalline pale blue glacial ice.",
  "Low, slow forward dolly along a clear alpine stream tumbling over rounded dark rocks in a pristine snowy valley. Transparent eddies, ribbons of pale gold light in blue water.",
  "Continue gliding low along the same alpine stream past the dark rocks, rippling silver reflections catching the warm morning light.",
  "Travel film, quiet deep blue alpine lake reflecting a sharp snow white mountain range. Frosted pines frame the edge. A thin layer of luminous fog floats over the water. Gentle push towards the reflection.",
  "The camera floats steadily forward over the same reflective lake. A few faint ripples cross the reflection of the snowy peaks.",
  "High wide view over a dramatic blue alpine valley, radiant snow capped mountains along the upper third, dark cool blue ridgelines layered across the lower two thirds, soft golden sky, slow pull back into shadow.",
  "Pull further back, the same blue valley stretches below. A dark pine ridge fills the foreground beneath a brilliant distant line of white peaks. Slow and steady.",
];
const shore=[
  "Travel film on the Italian Mediterranean coast. Smooth morning aerial approach to a tiny village of ochre and pink houses on a steep green headland. Brilliant deep blue sea fills the foreground, crisp early light.",
  "Continue along this same headland, revealing the terracotta village and the sheltered bay, matching the morning light.",
  "Sunlight filters through a lemon tree overlooking the Mediterranean sea. A cluster of ripe yellow lemons and glossy green leaves in sharp focus sways in a light sea breeze. Soft blue horizon behind. Slow push in.",
  "Continue through the same swaying leaves to reveal sparkling deep blue sea beyond.",
  "Slow dolly down a narrow stone stairway between whitewashed coastal villas, a terracotta pot of magenta bougainvillea, rough stucco and a window of brilliant blue Mediterranean water in the distance.",
  "Descend a few more steps between the same sunlit walls, the flowers move in the breeze, more of the sparkling blue bay becomes visible.",
  "Sunlit closeup of a cobalt blue wooden fishing boat rocking gently next to the stone wharf. Turquoise reflections dance on its weathered painted hull. Camera moves parallel to the boat.",
  "Follow the edge of the same wooden boat down to the shimmering surface of the clear blue water.",
  "Aerial glide along the Italian coast at golden hour, ochre cliffs to the right, white foam breaking on smooth dark rocks and a long ribbon of glittering honey light across open water on the left.",
  "Continue smoothly forward as the same shoreline curves away into the golden light. Warm evening atmosphere.",
  "Cinematic long shot of a tiny white sail in the upper left crossing a vast expanse of dark blue sea beneath a warm apricot Mediterranean sunset. Low orange sun, distant rocky headland, minimal composition.",
  "Pull back slowly from the same distant white sail, dark blue sea fills most of the picture, apricot light shimmers at the horizon."
];
export const campaigns={
  cross:{title:"AMBER LIGHT",gpu:"RTX 5080",count:5,rate:1.35,qa:"a",cross:true,seed:925401,
    shots:["Drift forwards over the teal water toward the amber glass lighthouse, gentle waves in the foreground.",
      "Continue gliding forward as the warm amber light glints off the soft ripples below the basalt island."],
    music:"Original short instrumental felt piano theme for a miniature seaside diorama, delicate sustained bells, quiet atmospheric ending.",
    genre:"ambient",effect:"Gentle shoreline water lapping against dark rocks"},
  snow:{title:"LIGHT OVER THE RIDGE",gpu:"RTX 4090",count:4,rate:1.40,qa:"b",chain:true,seed:825407,
    shots:[
      "A quiet aerial landscape at sunrise high in the Alps. The camera glides steadily forward just above the crest of a rugged snow-covered ridge, heading towards a sunlit pyramid peak in the distance. Blue shadowed rocks and white snow pass gently below the lower edge. The summit catches pale rose sunlight from the right, with a soft peach horizon above a sea of clouds. Full frame pristine mountain panorama, steady level horizon, constant gentle speed, no equipment in view.",
      "Glide continuously forward along the same snowy ridge. The close blue rock and powder snow flow beneath the lower edge. Keep the distant pink summit steady as more of the valley opens at the right.",
      "Carry on straight forward above this ridge at a steady altitude. The next snow cornice slides by beneath the camera. The distant mountain peak remains centered in the warm sunrise, long cool shadows on the snow.",
      "The same gentle forward glide clears the crest. A faint thread of cloud hugs the lower slopes while the glowing summit grows slightly larger. Constant camera speed, clear air and detailed snow.",
      "Continue the smooth forward movement along the same alpine skyline. The foreground ridge falls away slowly to reveal the cloud-filled valley, warm pink light on the distant summit.",
      "Glide farther towards the luminous snow-covered mountain ahead. Cool blue rock passes below, with the same soft dawn sky and motionless distant peaks. Hold the horizon level to the end."
    ],music:"Original instrumental alpine sunrise film score. Sparse felt piano with spacious pauses over soft warm sustained chamber strings and delicate high harmonics. A gentle swell into a peaceful resolution, meditative and luminous, no vocals or drums.",
    genre:"cinematic ambient",effect:"Soft continuous mountain wind across a wide open snowy ridge, smooth distant breeze"},

  summit:{title:"ABOVE THE CLOUDS",gpu:"RTX 4090",count:4,rate:1.40,qa:"b",shots:alps,seed:802375,
    music:"An original emotional orchestral score for a mountain film. A low cello pulse and a lyrical felt piano open into a widescreen crescendo of soaring warm strings. Spacious, uplifting and restrained, instrumental.",
    genre:"cinematic orchestral",effect:"Gentle mountain wind blowing through a high alpine valley",voice:"Above the clouds."},
  tide:{title:"SALT AND SUN",gpu:"RTX 4080 SUPER",count:1,rate:.20,qa:"a",shots:shore,seed:271420,
    music:"Original luxury travel advertisement. Elegant plucked nylon guitar, light syncopated brushed percussion and round warm bass. Bright, airy and relaxed instrumental for a sunny day on the Mediterranean.",
    genre:"Mediterranean acoustic",effect:"Soft ocean surf on a rocky coast"},
  glass:{title:"A quieter shore",gpu:"RTX 5080",count:1,rate:.27,qa:"a",shots:shore.slice(0,2),seed:358021,
    music:"Original atmospheric music for a quiet coast, glassy soft mallet sounds and a slowly evolving wash of warm chords, no voices.",genre:"ambient",effect:"Waves and distant seabirds"},
  ember:{title:"Ember",gpu:"RTX 4090",count:1,rate:.35,qa:"a",shots:alps.slice(3,5),seed:678231,
    music:"Bright original motivational corporate instrumental with muted acoustic strumming, light drums, optimistic piano and an uplifting ending.",genre:"corporate",effect:"A gentle gust of wind"},
  arc:{title:"Arc",gpu:"RTX 5080",count:5,rate:1.35,qa:"b",shots:alps.slice(0,3),seed:485802,
    music:"Original melodic electronic instrumental, soft analog arpeggio with a rounded bass pulse and tight rim percussion, building steadily.",genre:"electronic",effect:"Sweeping cinematic whoosh"},
};
export const takes=film=>film.shots.map((line,i)=>[
  film.chain&&i?still:film.count===1 || i>1?wan:i?still:wide+(film.count===5?"-5gpu":""),
  film.chain?i>0:film.count===1?i%2===1:i===1||i%2===0&&i!==0,
  line+" Photorealistic location cinematography, smooth stabilized camera, natural detail and delicate color grading."
]);

const hash=bytes=>createHash("sha256").update(bytes).digest("hex");
export function inspectArchive(bytes) {
  assert.equal(bytes.subarray(0,8).toString(),"CORESP01");
  const end=140+bytes.readUInt32BE(136);
  const manifest=bytes.subarray(140,end);
  assert.equal(hash(manifest),bytes.subarray(8,72).toString());
  const m=JSON.parse(manifest);
  let at=end;
  for(const entry of m.files){
    assert.equal(hash(bytes.subarray(at,at+entry.size)),entry.sha256);
    at+=entry.size;
  }
  assert.equal(at,bytes.length);
  assert.equal(m.version,2);
  return m;
}
export async function pack(studio,out,report,record) {
  record("save signed project");
  await studio.locator(".cut-nav").getByRole("button",{name:"Storyboard",exact:true}).click();
  const panel=studio.locator("#creator-transfer");
  await expect(panel).toBeVisible({timeout:20000});
  if(!await studio.locator("#creator-transfer-export").isVisible())await panel.locator("summary").click();
  await studio.locator("#creator-transfer-export").click();
  const link=studio.locator("#creator-transfer-status a");
  await expect(link).toBeVisible({timeout:65000});
  const [file]=await Promise.all([studio.waitForEvent("download",{timeout:90000}),link.click()]);
  const path=join(out,"Edit.csproject");
  await file.saveAs(path);
  const raw=readFileSync(path),m=inspectArchive(raw);
  assert(m.project.composition.videos.length>=report.jobs.filter(j=>j.file.startsWith("scene")).length);
  assert(report.jobs.filter(j=>j.file.startsWith("scene")||["score.wav","surf.wav"].includes(j.file))
    .every(j=>m.files.some(x=>x.sha256===j.sha256)));
  report.archive={bytes:raw.length,sha256:hash(raw),files:m.files.length,
    audio_recipes:m.project.export_options?.generated_audio?.length??0,
    delivery:m.project.delivery?m.files[m.project.delivery.file].sha256:null,items:m.project.composition.edit.clips.length};
  await studio.screenshot({path:join(out,"portable.png")});
  record("verified project hashes");
}

// Upload through the same file picker as a customer. A valid signature from
// another QA account must fail before the import confirmation can be used.
export async function transfer(studio,out,report,record,source,foreign=false) {
  const raw=readFileSync(source), expected=inspectArchive(raw);
  const control=id=>studio.locator("#creator-transfer"+id);
  await studio.locator(".cut-nav").getByRole("button",{name:"Storyboard",exact:true}).click();
  await expect(control("")).toBeVisible({timeout:15000});
  if(!await control("-file").isVisible())await control("").locator("summary").click();
  const post=action=>studio.waitForResponse(r=>r.request().method()==="POST"&&
      new URL(r.url()).pathname.endsWith("/portable/"+action),{timeout:140000});
  record(foreign?"check foreign archive denial":"inspect same-owner archive");
  const [check]=await Promise.all([post("inspect"),control("-file").setInputFiles({
    name:"project-"+hash(raw).slice(0,12)+".csproject",mimeType:"application/octet-stream",buffer:raw})]);
  await expect(control("-file")).toBeEnabled({timeout:30000});
  if(foreign){
    assert([400,403,404,409,422].includes(check.status()));
    await expect(control("-confirm")).not.toBeVisible();
    report.rejected_foreign=check.status();
    const denial=await check.json().catch(()=>({}));
    report.foreign_receipt_mismatch=denial.error==="Project header does not match the reviewed manifest.";
    record("foreign archive rejected");
    return;
  }
  report.inspect_status=check.status();
  assert(check.ok());
  await expect(control("-confirm")).toBeVisible();
  await studio.screenshot({path:join(out,"import-review.png")});
  record("import full project");
  const [result]=await Promise.all([post("import"),control("-confirm").click()]);
  report.import_status=result.status();
  assert(result.ok()&&!(await result.json()).existing);
  const name=studio.getByLabel("Project name",{exact:true});
  await expect(name).toHaveValue(expected.project.title,{timeout:35000});
  await expect(control("-file")).toBeEnabled({timeout:30000});
  await expect(studio.locator('[data-track="video"] [data-clip]').first()).toBeVisible();
  await studio.screenshot({path:join(out,"imported.png")});
  await control("-export").click();
  const link=control("-status").locator("a");
  await expect(link).toBeVisible({timeout:80000});
  const [file]=await Promise.all([studio.waitForEvent("download",{timeout:90000}),link.click()]);
  const path=join(out,"Restored.csproject");
  await file.saveAs(path);
  const after=inspectArchive(readFileSync(path));
  assert.deepEqual(after.files,expected.files);
  assert.deepEqual(after.project.composition,expected.project.composition);
  assert.deepEqual(after.project.delivery,expected.project.delivery);
  assert.deepEqual(after.project.export_options?.generated_audio,expected.project.export_options?.generated_audio);
  await name.fill(expected.project.title+" · Reopened");await name.blur();
  await expect(studio.locator("#creator-save-state")).toHaveText("Saved",{timeout:20000});
  report.transfer={source:hash(raw),from:expected.profile.gpu,to:after.profile.gpu,
    files:after.files.length,items:after.project.composition.edit.clips.length,
    identical_media:true,identical_edit:true,editable:true,
    audio_recipes:after.project.export_options?.generated_audio?.length??0,
    delivery:after.project.delivery?after.files[after.project.delivery.file].sha256:null};
  record("verified restored media and edit decisions");
}
