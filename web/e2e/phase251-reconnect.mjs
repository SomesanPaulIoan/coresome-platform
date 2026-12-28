// Drop one status read in this test browser only. Never submit a deployment action.
import {chromium,expect} from "@playwright/test";
import {customer,logout,get} from "./phase24-3-customer.mjs";
import {statSync,existsSync} from "node:fs";
import {resolve,sep} from "node:path";
import assert from "node:assert/strict";
assert(process.argv.includes("--approved-qa"));
const root=resolve("web/dist"), origin="https://coresome.eu",live=process.argv.includes("--live");
const browser=await chromium.launch({channel:"chrome",args:["--disable-gpu"]});
const context=await browser.newContext({serviceWorkers:"block"});
const page=await context.newPage();
let dropped=0,retained=0,mutations=0,phase="authentication";
try {
  await customer(page,"b");
  const target=(await get(page,"instances")).instances.find(i=>/^qa251-[a-f0-9]{8}-[a-f0-9]{3}$/.test(i.name)
    &&["READY","TERMINATED"].includes(i.status));
  assert(target);
  const api="/api/v1/instances/"+encodeURIComponent(target.id);
  await page.route("**/*",route=>{
    const req=route.request(), url=new URL(req.url()), path=url.pathname;
    if(url.origin!==origin)return route.abort();
    if(path.startsWith("/api/")){
      if(req.method()!=="GET"&&path!=="/api/v1/auth/logout"){mutations++;return route.abort();}
      if(path===api&&!dropped){dropped++;return route.abort("connectionreset");}
      return route.continue();
    }
    if(live)return route.continue();
    const file=resolve(root,path.slice(1));
    if(file.startsWith(root+sep)&&existsSync(file)&&statSync(file).isFile())return route.fulfill({path:file});
    return route.fulfill({path:root+"/index.html"});
  });
  page.on("response",response=>{
    if(new URL(response.url()).pathname===api&&response.ok())retained++;
  });
  phase="read recovery";
  await page.goto(origin+"/dashboard/instances/"+encodeURIComponent(target.id),{waitUntil:"commit"});
  phase="interrupted GET";
  await expect.poll(()=>dropped).toBe(1);
  phase="reconnected detail";
  await expect(page.locator("main h1")).toHaveText(target.name,{timeout:24000});
  assert.equal(dropped,1);assert(retained>0);assert.equal(mutations,0);
  phase="logout";
  await logout(page);
  console.log(JSON.stringify({live,authenticated:true,dropped,successful_status_reads:retained,mutations,logout:true}));
} catch {
  console.error("Verify "+phase, {dropped,retained,mutations});
  await logout(page).catch(()=>{});
  process.exitCode=1;
} finally {
  await browser.close();
}
