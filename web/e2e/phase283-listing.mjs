// Run from the repository root. All modes prohibit creating instances. "live" requires
// an already entitled QA account. "replay" uses production assets and public quotes
// with an isolated session and the read-only, account-free catalog projection.
import {chromium, firefox, webkit, expect} from "@playwright/test";
import {customer, logout} from "./phase24-3-customer.mjs";
import {mkdirSync, readFileSync, writeFileSync} from "node:fs";
import {join, resolve} from "node:path";
import assert from "node:assert/strict";

const [, , mode, engine, catalogFile, out] = process.argv;
assert(["candidate", "live", "replay"].includes(mode));
assert(["chrome", "firefox", "webkit"].includes(engine));
const site = "https://coresome.eu", live = mode === "live", candidate = mode === "candidate";
const origin = live ? site : "https://listing.test";
const catalog = JSON.parse(readFileSync(catalogFile));
const hierarchy = mode === "replay" && !!catalog.models;
const role = hierarchy ? (process.argv[6] ?? "admin") : "admin";
assert(["admin","customer"].includes(role));
const expected = (hierarchy ? catalog.models.flatMap(m=>m.configurations.filter(r=>r.image_workspace)) : catalog).sort((a,b) =>
  a.hourly_usd-b.hourly_usd || b.included_storage_gib-a.included_storage_gib);
let rows = structuredClone(expected);
const families = [...new Set(rows.map(r => r.gpu_model))];
assert.equal(families.length, 4);
assert.equal(rows.length, 5);
mkdirSync(out, {mode:0o700});
const browser = engine === "chrome" ? await chromium.launch({channel:"chrome", args:["--disable-gpu"]}) :
  await ({firefox, webkit})[engine].launch();
const page = await browser.newPage({viewport:{width:1440, height:980}});
page.setDefaultTimeout(45000);
const report = {mode, engine, version:browser.version(), packages:[], views:[], scans:[], errors:[], provisionRequests:0};
const save = () => writeFileSync(join(out, "result.json"), JSON.stringify(report,null,2));
const root = resolve("web/dist");
const picker = page.getByRole("combobox",{name:"Hardware",exact:true});
const card = page.locator(".is-product");
const launch = card.getByRole("link",{name:"Launch Image Studio",exact:true});
const review = page.locator(".image-review");
const accept = review.locator(".image-terms input");
const confirm = review.locator(".review-total button.button").filter({hasText:"Launch Image Studio"});
const price = n => new Intl.NumberFormat("en-US",{style:"currency",currency:"USD",maximumFractionDigits:4}).format(n);
const gpu = r => "1 × "+r.gpu_model.replace(/^NVIDIA GeForce /,"");
if (hierarchy) report.projection = {role, models:catalog.models.length,
  configurations:catalog.models.reduce((count,m)=>count+m.configurations.length,0)};
const user = {role,status:"APPROVED",email_verified:true,can_deploy:true,display_name:"Layout test"};
let fault = "", loggedIn = false;
const signed = new Map();
// The signed resources can change after the catalog read, even for the same placement.
function resources(row) {
  if (candidate) return row;
  const q = signed.get(row.configuration_id);
  assert(q && q.offer === row.offer_id && q.gpu === row.gpu_model && q.count === row.gpu_count && q.fresh);
  return {...row, included_vcpus:q.vcpus, included_memory_gib:q.ram, included_storage_gib:q.ssd, hourly_usd:q.rate};
}
function observeQuote(q) {
  signed.set(q.model_configuration_id, {offer:q.offer_id, gpu:q.gpu_model, count:q.configuration.gpu_count,
    fresh:!!q.quote_signature && q.signature_expires_at>Date.now()/1000 && q.template_id==="comfyui-image",
    rate:q.totals.per_hour_usd, vcpus:q.configuration.vcpus, ram:q.configuration.memory_gib, ssd:q.configuration.storage_gib});
}
function quote(row) {
  return {...row, model_configuration_id:row.configuration_id, quote_signature:"fixture",
    signature_expires_at:Date.now()/1000+120,
    configuration:{gpu_count:1,vcpus:row.included_vcpus,memory_gib:row.included_memory_gib,
      memory_mb:row.included_memory_gib*1024,storage_gib:row.included_storage_gib},
    totals:{per_hour_usd:row.hourly_usd},stopped_totals:{per_hour_usd:0}};
}
async function isolated(route) {
  const request = route.request(), url = new URL(request.url()), path = url.pathname;
  if (url.origin !== origin) return route.abort();
  if (path === "/api/v1/auth/session") return route.fulfill({json:{authenticated:true,user}});
  if (path === "/api/v1/instance-names") return route.fulfill({json:{name:"image-studio",reservation_token:"fixture"}});
  if (request.method() !== "GET") return route.fulfill({json:{}});
  if (hierarchy && path === "/api/v1/public/apps") return route.fulfill({response:await page.request.get(site+path)});
  if (hierarchy && path.endsWith("/models")) {
    assert.equal(path,"/api/v1/workspace/models");
    return route.fulfill({json:catalog});
  }
  if (path.endsWith("/apps")) return route.fulfill({json:{apps:[{id:"comfyui-image"}]}});
  if (path.endsWith("/models")) return route.fulfill({json:{models:[{
    id:"comfyui-image-flux2-klein-4b",template_id:"comfyui-image",compatibility_status:"available",
    configurations:rows,
  }]}});
  if (path.endsWith("/pricing/quote")) {
    const row = rows.find(r => r.configuration_id === url.searchParams.get("model_configuration_id"));
    assert(row && row.offer_id === url.searchParams.get("offer_id") && url.searchParams.get("gpu_count")==="1" &&
      url.searchParams.get("template_id")===row.template_id && Number(url.searchParams.get("storage_gb"))===row.included_storage_gib);
    if (!candidate) {
      const response=await page.request.get(site+path+url.search);
      if (response.ok()) observeQuote(await response.json());
      return route.fulfill({response});
    }
    const q = quote(row), inject = fault;
    fault = "";
    if (inject==="conflict") return route.fulfill({status:409,json:{error:"NO_CAPACITY",message:"Capacity changed."}});
    if (inject==="price") q.totals.per_hour_usd+=.01;
    if (inject==="unsigned") delete q.quote_signature;
    if (inject==="expired") q.signature_expires_at=1;
    if (inject==="mismatch") q.model_configuration_id="other";
    if (inject==="delay") await new Promise(resolve=>setTimeout(resolve,750));
    return route.fulfill({json:q});
  }
  if (path.startsWith("/api/")) return route.fulfill({status:404,json:{}});
  if (!candidate) return route.fulfill({response:await page.request.get(site+path)});
  const file = resolve(root, path.startsWith("/apps/") ? "index.html" : "."+path);
  assert(file.startsWith(root+"/"));
  return route.fulfill({path:file});
}
async function theme(value) {
  if (await page.evaluate(()=>document.documentElement.dataset.theme)!==value)
    await page.locator(".app-header .theme-toggle").click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", value);
  await page.waitForTimeout(260);
}
async function capture(name, element=card) {
  await element.evaluate(async e=>{
    await document.fonts.ready;
    await Promise.all([...e.querySelectorAll("img")].map(i=>i.decode()));
  });
  const clip = await element.evaluate(e=>{
    const {x,y,width,height}=e.getBoundingClientRect();
    return {x:x+scrollX,y:y+scrollY,width,height};
  });
  await page.screenshot({path:join(out,name+".png"),clip,fullPage:true,animations:"disabled",
    style:".app-header,.app-sidebar{visibility:hidden!important}"});
}
async function layouts(el, where) {
  for (const width of [1600,1366,1120,1024,820,768,600,390,320]) {
    await page.setViewportSize({width,height:width>900?980:880});
    for (const value of ["light","dark"]) {
      await theme(value);
      const issues=await el.evaluate(e=>{
        const clips=[...e.querySelectorAll("h1,h2,dd,li,button,a,p,label,.is-picker>div")].filter(n=>
          n.clientWidth && n.scrollWidth > n.clientWidth+2).map(n=>n.className||n.tagName);
        if (document.documentElement.scrollWidth>innerWidth+1 || e.scrollWidth>e.clientWidth+2) clips.push("overflow");
        return clips;
      });
      report.views.push({where,width,theme:value,issues});
      assert.deepEqual(issues,[]);
      if ([1600,390].includes(width)) {
        const violations=await el.evaluate(async e=>(await window.axe.run(e,{runOnly:{type:"tag",
          values:["wcag2a","wcag2aa","wcag21a","wcag21aa"]}})).violations.map(v=>v.id));
        report.scans.push({where,width,theme:value,violations});
        assert.deepEqual(violations,[]);
        await capture(where+"-"+value+"-"+width,el);
      }
    }
  }
  await page.setViewportSize({width:1440,height:980});
}
async function choose(row) {
  await picker.selectOption(row.gpu_model);
  const variants = expected.filter(r=>r.gpu_model===row.gpu_model);
  await expect(card.locator(".is-package select")).toHaveCount(variants.length>1?1:0);
  if (variants.length>1) await card.locator(".is-package select").selectOption(row.id);
  await expect(launch).toBeVisible({timeout:40000});
  const url = new URL(await launch.getAttribute("href"),origin);
  assert.equal(url.pathname,"/apps/deploy");
  assert.equal(url.searchParams.get("selection"),row.id);
  assert.equal(url.searchParams.get("imageStudio"),row.image_workspace.release);
  assert.equal(url.searchParams.get("app"),row.template_id);
  row=resources(row);
  await expect(card.locator(".is-price")).toHaveText(price(row.hourly_usd)+"/hr");
  await expect(card.locator(".is-summary dd")).toHaveText([row.vram_per_gpu_gb+" GiB",String(row.included_vcpus),
    row.included_memory_gib+" GiB",row.included_storage_gib+" GiB"]);
  await expect(card.locator(".is-location")).toHaveText(row.location);
  await expect(card.locator(".is-included")).toHaveText("Included AI models"+row.image_workspace.models.join(" · "));
  await expect(card.getByRole("status")).toHaveText("Available");
  return row;
}
async function refresh() {
  const done=page.waitForResponse(r=>r.url().endsWith("/workspace/models"));
  await page.evaluate(()=>document.dispatchEvent(new Event("visibilitychange")));
  await done;
}
async function failures() {
  const [a,b]=expected;
  await choose(a);
  for (const test of ["unsigned","expired","mismatch","conflict"]) {
    fault=test;
    await picker.selectOption(b.gpu_model);
    await expect(card.getByText("Quote unavailable")).toBeVisible();
    await expect(launch).toHaveCount(0);
    await expect(card.getByRole("button",{name:"Launch Image Studio"})).toBeDisabled();
    await choose(a);
  }
  fault="delay";
  const request=page.waitForRequest(r=>r.url().includes("/pricing/quote?"));
  await picker.selectOption(b.gpu_model);await request;
  await expect(launch).toHaveCount(0);
  await choose(a);
  await page.waitForTimeout(850);
  await expect(picker).toHaveValue(a.gpu_model);
  rows[0].available=false;
  rows[0].included_storage_gib=0;
  await refresh();
  await expect(card.getByRole("status")).toHaveText("At capacity");
  await expect(launch).toHaveCount(0);
  await expect(card.locator(".is-summary dd").last()).toHaveText("Unavailable");
  rows[0].available=true;
  rows[0].included_storage_gib=a.included_storage_gib;
  await refresh();
  await expect(launch).toBeVisible();
  rows.shift();
  await refresh();
  await expect(card.getByRole("status")).toHaveText("Package changed");
  await expect(launch).toHaveCount(0);
  await choose(b);
  rows=structuredClone(expected);
  rows[1].hourly_usd+=.03;
  rows[1].included_vcpus+=1;
  rows[1].image_workspace.features=[];
  rows[1].image_workspace.models=["Fixture A","Fixture B"];
  await refresh();
  await expect(card.locator(".is-price strong")).toHaveText(price(rows[1].hourly_usd));
  await expect(card.locator(".is-tools")).not.toContainText("8K");
  await choose(rows[1]);
  await launch.click();
  await accept.check();
  fault="price";
  await confirm.click();
  await expect(accept).not.toBeChecked();
  await expect(confirm).toBeDisabled();
  await expect(page.getByText(/package changed.*refreshed/i)).toBeVisible();
  await accept.check();
  fault="conflict";
  await confirm.click();
  await expect(accept).not.toBeChecked();
  await expect(confirm).toBeDisabled();
  report.guards=["unsigned","expired","mismatch","conflict","out-of-order responses","capacity loss and recovery",
    "withdrawn package","price, features and resources updated","price and capacity changes at confirmation"];
}
try {
  page.on("pageerror",error=>report.errors.push(error.name));
  if (live) {
    await customer(page,"a");loggedIn=true;
    page.on("response",async response=>{
      if (response.ok() && response.url().startsWith(site+"/api/v1/public/pricing/quote?"))
        await response.json().then(observeQuote).catch(()=>{});
    });
  }
  else await page.route("**/*",isolated);
  await page.route("**/api/v1/instances**",r=>{
    if (r.request().method()==="POST"){report.provisionRequests++;return r.abort();}
    return r.fallback();
  });
  await page.addInitScript({path:process.env.AXE_CORE});
  await page.goto(origin+"/apps/image");
  await expect(picker).toBeVisible({timeout:45000});
  await expect(card).toHaveCount(1);
  await expect(card.getByRole("heading",{level:1})).toHaveText("Coresome Image Studio");
  await expect(card.locator(".is-tools li")).toHaveCount(7);
  await expect(page.locator(".apps-models,.image-hardware,.is-catalog,.is-specialists,.model-gallery")).toHaveCount(0);
  await expect(picker.locator("option")).toHaveCount(families.length);
  for (const name of families) {
    const row=expected.find(r=>r.gpu_model===name);
    await expect(picker.locator('option[value="'+name+'"]')).toHaveText(gpu(row)+" — "+price(row.hourly_usd)+"/hr");
  }
  await choose(expected[0]);
  await layouts(card,"listing");
  await picker.focus();
  if (engine==="chrome") {
    await picker.press("Space");
    await page.waitForTimeout(320);
    assert(await picker.evaluate(e=>e.matches(":open")));
    await capture("hardware-open");
    await page.keyboard.press("ArrowDown");await page.keyboard.press("Enter");
    await expect(picker).toHaveValue(families[1]);
    await picker.press("Space");await page.keyboard.press("ArrowDown");await page.keyboard.press("Escape");
    await expect(picker).toHaveValue(families[1]);
    report.keyboard=true;
  }
  for(const [i,offer] of expected.entries()) {
    const listing=await choose(offer);
    await theme(i%2?"dark":"light");
    await capture("package-"+(i+1));
    await launch.click();
    await expect(accept).toBeVisible({timeout:40000});
    const row=resources(offer);
    assert.equal(new URL(page.url()).searchParams.get("selection"),row.id);
    await expect(review.locator(".review-summary h2")).toHaveText("Coresome Image Studio");
    await expect(review.locator(".review-summary>h3")).toHaveText(gpu(row));
    await expect(review.locator(".is-review-tools span")).toHaveText(row.image_workspace.models);
    await expect(review.locator(".apps-review-price>strong")).toHaveText(price(row.hourly_usd)+"/hr");
    await expect(review.locator(".apps-specs").first().locator("dd")).toHaveText([row.vram_per_gpu_gb+" GiB",
      String(row.included_vcpus),row.included_memory_gib+" GiB",row.included_storage_gib+" GiB"]);
    await expect(review.locator(".apps-location")).toHaveText(row.location);
    await expect(accept).not.toBeChecked();
    await expect(confirm).toBeDisabled();
    await expect(review.locator(".image-terms a")).toHaveAttribute("href","/licenses/sdxl-base-1.0.txt");
    await expect(review.locator(".apps-review-price")).toContainText("Provisioning is free");
    await expect(review.locator(".apps-review-price")).toContainText("when stopped");
    await expect(review.locator(".apps-review-price")).toContainText("Terminate permanently deletes");
    await accept.check();
    await expect(confirm).toBeEnabled({timeout:35000});
    await accept.uncheck();
    await expect(confirm).toBeDisabled();
    report.packages.push({gpu:gpu(row),location:row.location,rate:row.hourly_usd,vcpus:row.included_vcpus,
      ram:row.included_memory_gib,storage:row.included_storage_gib,vram:row.vram_per_gpu_gb,models:row.image_workspace.models,
      listingVcpus:listing.included_vcpus,listingSsd:listing.included_storage_gib,
      exactSelection:true,licenseRequired:true});
    if (i===expected.length-1) await layouts(review,"confirmation");
    if (candidate || i<expected.length-1) await review.locator('a[href="/apps/image"]').first().click();
  }
  if(candidate) {
    // Synthetic projection only. Never change a real deployment or signed price.
    const pro=card.getByRole("radio",{name:/^Pro/});
    await expect(pro).toBeDisabled();
    await expect(card).not.toContainText("Coresome Assets");
    const trial=structuredClone(expected.find(r=>r.gpu_model.endsWith("4090")));
    Object.assign(trial,{id:"pro-test",configuration_id:"mc-image281-pro-test"});
    trial.image_workspace.tier="Pro";
    trial.image_workspace.features.push("creative","qwen-edit");
    trial.image_workspace.models.push("Qwen-Image-Edit-2511");
    rows.push(trial);
    await refresh();
    await pro.check();
    await expect(card.locator(".is-tools")).toContainText("Coresome Assets");
    await expect(picker.locator("option")).toHaveCount(1);
    await expect(launch).toHaveAttribute("href",/selection=pro-test/);
    await expect(card.locator(".is-price")).toHaveText(price(trial.hourly_usd)+"/hr");
    await capture("pro-fixture");
    trial.available=false;
    await refresh();
    await expect(card.getByText("No RTX 4090 is available for Pro right now.")).toBeVisible();
    await expect(launch).toHaveCount(0);
    trial.available=true;
    await refresh();
    await expect(launch).toHaveAttribute("href",/selection=pro-test/);
    await card.getByRole("radio",{name:/^Essential/}).check();
    await expect(card.locator(".is-tools")).not.toContainText("Coresome Assets");
    rows.pop();
    await refresh();
    await expect(pro).toBeDisabled();
    await failures();
  }
  assert.equal(report.provisionRequests,0);
  assert.deepEqual(report.errors,[]);
  report.success=true;
} catch(error) {
  console.error(error.name,error.stack?.split("\n").filter(l=>l.includes("phase283-listing")).map(l=>l.slice(-14)));
  if (!live) console.error(error.message.slice(0,420));
  process.exitCode=1;
} finally {
  if (loggedIn) await logout(page);
  if (!live) await page.unrouteAll({behavior:"wait"});
  save();
  await browser.close();
}
