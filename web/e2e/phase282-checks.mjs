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
