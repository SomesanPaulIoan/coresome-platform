// The ordinary hardware wizard. This path confers no editor grant.
import assert from "node:assert/strict";
import {expect} from "@playwright/test";

// These are the exact published templates. The 16 GB engineering machines
// can have different runtime images from the gated Creator Studio configurations.
export function target(gpu,count) {
  const match={
    "RTX 4090/1":["Wan 2.2 TI2V 5B","comfyui-video-wan22-ti2v-5b","comfyui-video"],
    "RTX 4090/4":["Wan 2.2 T2V-A14B FP8","comfyui-video-wan22-t2v-a14b-fp8","comfyui-video"],
    "RTX 5080/5":["Wan 2.2 T2V-A14B FP8","comfyui-video-wan22-t2v-a14b-fp8","comfyui-video"],
    "RTX 5080/1":["Stable Diffusion 1.5","comfyui-image-sd15","comfyui-image"],
    "RTX 4080 SUPER/1":["FLUX.2 Klein 4B FP8","comfyui-image-flux2-klein-4b","comfyui-image"],
  }[gpu+"/"+count];
  assert(match,"Unsupported QA configuration");
  const [title,model,template]=match;
  return {title,model,template};
}

export async function review(page, gpu, count, rate) {
  let {title,model,template}=target(gpu,count);
  const label=gpu==="RTX 4080 SUPER"?"RTX 4080 Series":gpu;
  const catalog=await page.request.get("https://coresome.eu/api/v1/public/models",{maxRedirects:0});
  assert(catalog.ok());
  let offer=(await catalog.json()).models.find(x=>x.id===model)?.configurations.find(
    x=>x.gpu_count===count&&x.gpu_model.endsWith(gpu)&&x.available);
  assert(offer,"No current matching application offer");
  const params=new URLSearchParams({offer:offer.offer_id,count,model});
  if(offer.configuration_id)params.set("configuration",offer.configuration_id);
  await page.goto("https://coresome.eu/deploy?"+params);
  const ctl=page.getByLabel("GPU count for "+label,{exact:true});
  await expect(ctl).toBeEnabled({timeout:30000});
  const location=page.getByLabel("Location for "+label,{exact:true});
  if(await location.count())await location.selectOption(offer.offer_id);
  await page.locator(".deployment-gpu-select").filter({has:page.getByText(label,{exact:true})}).click();
  await ctl.selectOption(String(count));
  await expect(ctl).toHaveValue(String(count));
  await expect(page.locator(".deployment-gpu.is-selected")).toContainText(label);
  const catalogEvent=page.waitForResponse(r=>new URL(r.url()).pathname==="/api/v1/public/models");
  await page.getByRole("button",{name:"Choose environment"}).click();
  const live=await catalogEvent;
  assert(live.ok());
  const options=(await live.json()).models;
  // This offer can have either of two preinstalled ComfyUI environments.
  // Read only the wizard's current availability. Require the exact signed
  // offer, selected configuration, template, price and model on submission.
  const allowed=[model];
  if(gpu==="RTX 5080"&&count===1)allowed.unshift("comfyui-video-wan21-1.3b");
  const candidates=allowed.map(id=>options.find(item=>item.id===id)).filter(Boolean);
  const selected=candidates.find(item=>item.configurations.some(c=>c.offer_id===offer.offer_id&&
    c.gpu_count===count&&c.gpu_model.endsWith(gpu)&&c.available));
  assert(selected,"No approved application on the selected offer");
  if(selected.id!==model){
    assert(selected.id==="comfyui-video-wan21-1.3b"&&selected.template_id==="comfyui-video");
    title="Wan 2.1 T2V 1.3B";model=selected.id;template=selected.template_id;
  }
  offer=selected.configurations.find(c=>c.offer_id===offer.offer_id&&c.gpu_count===count&&
    c.gpu_model.endsWith(gpu)&&c.available);
  if(!offer.configuration_id)assert(gpu==="RTX 5080"&&count===1&&["comfyui-video-wan21-1.3b","comfyui-image-sd15"].includes(model));
  const choice=page.locator(".deployment-environment").filter({has:page.getByText(title,{exact:true})});
  await expect(choice).toHaveCount(1,{timeout:25000});
  await choice.click();
  const event=page.waitForResponse(r=>r.url().includes("/api/v1/public/pricing/quote?")&&r.request().method()==="GET");
  await page.getByRole("button",{name:"Review deployment"}).click();
  const response=await event;
  assert(response.ok());
  const q=await response.json();
  assert(q.quote_signature&&q.signature_expires_at>Date.now()/1000+15);
  if(offer.configuration_id)assert(q.gpu_model.endsWith(gpu));
  else if(q.gpu_breakdown.length===0){
    // Single-family offers carry the SKU on the signed pricing snapshot.
    // Only mixed offers require the itemized per-card list.
    assert.equal(q.model,"NVIDIA GeForce "+gpu);
  }else{
    assert.equal(q.gpu_breakdown.length,count);
    assert(q.gpu_breakdown.every(card=>card.model==="NVIDIA GeForce "+gpu&&card.gpu_hour_usd===rate));
  }
  assert.equal(q.totals.per_hour_usd,rate);
  assert.equal(q.configuration.gpu_count,count);
  assert.equal(q.template_id,template);
  assert(q.offer_id===offer.offer_id&&(q.model_configuration_id??null)===(offer.configuration_id??null));
  const summary=page.locator(".deployment-summary");
  await expect(summary).toContainText(count+" × "+label);
  await expect(summary).toContainText("Signed quote");
  await expect(summary).toContainText(title);
  await expect(page.getByLabel("Access",{exact:true})).toHaveValue("");
  return {...q,reviewedModel:model};
}
