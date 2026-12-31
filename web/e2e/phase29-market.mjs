// Replay account-free catalog metadata locally. No remote browser access or instance writes.
import {chromium,expect} from "@playwright/test";
import {readFileSync} from "node:fs";
import {join,resolve} from "node:path";
const [, , catalogPath,out,rootDir,mode]=process.argv;
const root=resolve(rootDir),origin="https://video.test";
const catalog=JSON.parse(readFileSync(catalogPath));
const browser=await chromium.launch({channel:"chrome",args:["--disable-gpu"]});
const errors=[];
try {
  for(const width of [1440,390]){
    const context=await browser.newContext({viewport:{width,height:970},colorScheme:width===1440?"dark":"light"});
    const page=await context.newPage();
    page.setDefaultTimeout(7500);
    page.on("pageerror",error=>errors.push(error.message));
    await page.route("**/*",route=>{
      const req=route.request(),url=new URL(req.url()),path=url.pathname;
      if(url.origin!==origin||req.method()!=="GET")return route.abort();
      if(path.endsWith("/auth/session"))return route.fulfill({json:{authenticated:false}});
      if(path.endsWith("/apps"))return route.fulfill({json:{apps:[{id:"comfyui-video",name:"Coresome Video Studio"}]}});
      if(path.endsWith("/models"))return route.fulfill({json:catalog});
      if(path.startsWith("/api/"))return route.fulfill({status:404,json:{}});
      const file=resolve(root,path.startsWith("/apps/")?"index.html":"."+path);
      if(!file.startsWith(root+"/"))return route.abort();
      return route.fulfill({path:file});
    });
    await page.goto(origin+"/apps/video");
    const snap=async label=>{
      await page.evaluate(async()=>document.fonts.ready);
      await page.waitForTimeout(330);
      await page.screenshot({path:join(out,mode+"-"+width+"-market-"+label+".png"),fullPage:true,animations:"disabled"});
      expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
    };
    if(mode==="before"){
      await page.getByText(/Essential/).first().waitFor();
      await snap("original");
    }else{
      const card=page.locator(".video-listing");
      await expect(card).toHaveCount(1);
      const radios=card.getByRole("radio");
      await expect(radios).toHaveCount(2);
      const picker=card.getByLabel("Hardware",{exact:true});
      await expect(picker.locator("option")).toHaveCount(3);
      await snap("essential");
      await radios.last().check();
      await expect(picker.locator("option")).toHaveCount(2);
      const options=await picker.locator("option").allTextContents();
      expect(options.every(v=>/^(4 × RTX 4090|5 × RTX 5080) /.test(v))).toBeTruthy();
      await picker.selectOption({index:1});
      await expect(card.locator(".is-price")).toContainText("$1.40");
      await snap("pro");
      await radios.first().check();
      await expect(picker.locator("option")).toHaveCount(3);
      await expect(card.getByRole("link",{name:/Sign in to launch/})).toBeVisible();
    }
    await context.close();
  }
  if(mode==="after"){
    // A separate, isolated contract test. No test grant, quotes or synthetic rows enter screenshots.
    const page=await browser.newPage({viewport:{width:1440,height:940}});
    page.setDefaultTimeout(7500);
    page.on("pageerror",error=>errors.push(error.message));
    const data=structuredClone(catalog);
    data.models=data.models.filter(m=>m.template_id==="comfyui-video");
    const rows=data.models.flatMap(m=>m.configurations);
    for(const m of data.models){
      m.compatibility_status="available";
      for(const row of m.configurations){
        row.available=true;
        row.included_storage_gib ||= 100;
        Object.assign(row.creative_workspace,{editor:"unit-test",hardware_available:true});
      }
    }
    const pro=data.models.find(m=>m.configurations[0].creative_workspace.tier==="Pro");
    const bad=structuredClone(pro.configurations.find(r=>r.gpu_count===4));
    bad.gpu_count=5;
    pro.configurations.push(bad);
    let fail="", writes=0;
    await page.route("**/*",route=>{
      const req=route.request(),url=new URL(req.url()),path=url.pathname;
      const reply=json=>route.fulfill({json});
      if(url.origin!==origin)return route.abort();
      if(req.method()!=="GET") {writes++;return route.abort();}
      if(path.endsWith("/auth/session"))return reply({authenticated:true,user:{
        role:"customer",status:"APPROVED",can_deploy:true,email_verified:true,display_name:"Test"}});
      if(path.endsWith("/apps"))return reply({apps:[{id:"comfyui-video",name:"Coresome Video Studio"}]});
      if(path.endsWith("/models"))return reply(data);
      if(path.endsWith("/pricing/quote")){
        const row=rows.find(r=>r.configuration_id===url.searchParams.get("model_configuration_id"));
        const q={...row,model_configuration_id:row.configuration_id,quote_signature:"test",
          signature_expires_at:Date.now()/1000+120,configuration:{gpu_count:row.gpu_count,vcpus:row.included_vcpus,
          memory_gib:row.included_memory_gib,storage_gib:row.included_storage_gib},totals:{per_hour_usd:row.hourly_usd},
          stopped_totals:{per_hour_usd:0}};
        if(fail==="expired")q.signature_expires_at=1;
        if(fail==="mismatch")q.configuration.gpu_count=99;
        if(fail==="unsigned")delete q.quote_signature;
        return reply(q);
      }
      if(path.startsWith("/api/"))return reply({});
      const file=resolve(root,path.startsWith("/apps/")?"index.html":"."+path);
      return file.startsWith(root+"/")?route.fulfill({path:file}):route.abort();
    });
    await page.goto(origin+"/apps/video");
    const listing=page.locator(".video-listing");
    const launch=listing.getByRole("link",{name:/Launch Video Studio/});
    const picker=listing.getByLabel("Hardware",{exact:true});
    await expect(launch).toHaveAttribute("href",/view=studio/);
    await listing.getByRole("radio").last().check();
    await expect(picker.locator("option")).toHaveCount(2);
    await expect(launch).toHaveAttribute("href",/view=studio/);
    for(const [index,issue] of ["mismatch","expired","unsigned"].entries()){
      fail=issue;
      await picker.selectOption({index:index%2===0?1:0});
      await expect(listing).toContainText("A current signed rate is required.");
      await expect(launch).toHaveCount(0);
    }
    fail="";
    await listing.getByRole("button",{name:"Check again"}).click();
    await expect(launch).toHaveAttribute("href",/view=studio/);
    await launch.click();
    await expect(page.locator(".review-heading h2")).toHaveText("Coresome Video Studio");
    expect(writes).toBe(0);
    await page.close();
  }
  expect(errors).toEqual([]);
} finally {await browser.close();}
