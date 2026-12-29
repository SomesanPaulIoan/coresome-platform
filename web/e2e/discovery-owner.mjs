// Only called by scripts/phase26_1/verify_owner.py. Never target a real mailbox or account.
import {chromium} from "@playwright/test";
import fs from "node:fs";
import assert from "node:assert/strict";
const base=process.argv[2], t=process.argv[3]+"/";
assert.match(base,/^http:\/\/127\.0\.0\.1:\d+$/);
const out=(process.env.OWNER_EVIDENCE||t+"workflow")+"/";
fs.mkdirSync(out,{recursive:true});
(async()=>{
const browser=await chromium.launch({channel:'chrome',args:['--disable-gpu']});
let stage='start';
try {
const ctx=await browser.newContext({viewport:{width:1440,height:960},recordVideo:{dir:t+'video',size:{width:1440,height:960}}});
let p=await ctx.newPage(); p.setDefaultTimeout(5000);
const btn=name=>p.getByRole('button',{name,exact:true}).click();
const shot=async n=>{await p.waitForTimeout(500);await p.evaluate(()=>scrollTo({top:0,behavior:'instant'}));await p.waitForTimeout(280);await p.screenshot({path:out+n+'.png',fullPage:true})};
const wait=async s=>{stage=s;await p.getByText(s,{exact:true}).first().waitFor();console.log(s)};
async function apply(invalid){
await p.goto(base+'/early-access',{waitUntil:'networkidle'});
const optional=p.locator('.early-details summary');
assert.equal(await p.locator('form :is(input,textarea,select):visible').count(),3);
await p.waitForTimeout(1000);
await p.locator('[name=name]').pressSequentially('Internal QA',{delay:65});
await p.locator('[name=email]').pressSequentially('qa-owner@example.test',{delay:48});
await p.locator('[name=purpose]').selectOption('development');
await p.waitForTimeout(650);
await optional.focus();await p.keyboard.press('Enter');
await p.waitForTimeout(750);
await p.locator('[name=profile]').selectOption('startup');
await p.locator('[name=source]').selectOption('linkedin');
await p.locator('[name=requirements]').fill('Four RTX 4090 GPUs');
await p.waitForTimeout(1100);
if(invalid){
 await p.locator('[name=project]').fill('https://example.test');
 await p.locator('form .home-button').click();
 await p.locator('form [role=alert]').waitFor();await shot('validation');await p.waitForTimeout(1200);
}
await p.locator('[name=project]').fill('Test a distributed PyTorch workload.');
await p.waitForTimeout(900);await p.locator('form .home-button').click();await wait('Check your inbox.');await shot('confirmation');
}
await apply(true);await p.waitForTimeout(1000);
const v=p.video();await ctx.close();await v.saveAs(out+'request.webm');
const c=await browser.newContext({viewport:{width:1440,height:960}});p=await c.newPage();p.setDefaultTimeout(5000);await apply(false);
stage='verify';await p.goto('about:blank');await p.goto(base+'/early-access#verify='+fs.readFileSync(t+'fixture-verify','utf8'),{waitUntil:'networkidle'});
assert(!new URL(p.url()).hash);await btn('Verify email');await wait('Email verified.');await shot('verified');
await c.addCookies(Object.entries(JSON.parse(fs.readFileSync(t+'fixture-auth'))).map(([name,value])=>({name,value,url:base+'/'})));
const admin=async tab=>{stage=tab;await p.goto(base+'/admin?tab='+tab,{waitUntil:'networkidle'})};
await admin('early-access');await p.getByLabel('Search requests').fill('qa-owner');await p.route('**/early-access/search',async route=>{
  await new Promise(resolve=>setTimeout(resolve,450));await route.continue();
});
await btn('Search');
await p.locator('fieldset[aria-busy=true]').waitFor();
assert(await p.getByLabel('Internal review notes').isDisabled());
await p.locator('fieldset[aria-busy=false]').waitFor();
await wait('Start review');
await p.getByLabel('Internal review notes').fill('Internal workflow demonstration.');await btn('Save notes');await wait('Request updated.');await p.locator('fieldset[aria-busy=false]').waitFor();
assert.equal(await p.getByLabel('Internal review notes').inputValue(),'Internal workflow demonstration.');
await btn('Start review');
await wait('Approve request');await shot('owner-review');await btn('Approve request');await btn('Confirm action');await wait('Issue invitation');
await p.getByLabel('Invitation campaign').selectOption({index:1});await btn('Issue invitation');await shot('owner-authorize');await btn('Confirm action');await wait('Invitation created and queued for delivery.');await shot('owner-invited');
await admin('conversions');await wait('Request conversions');await shot('owner-conversions');
await admin('early-access');await btn('Mark withdrawn');await btn('Confirm action');await wait('Withdrawn request');await btn('Delete request');await btn('Confirm action');await wait('0 requests');
await admin('showcase');await p.locator('button.owner-item').filter({hasText:'First Light'}).click();await btn('Save draft');await wait('Draft saved privately.');await shot('owner-gallery');await btn('Preview draft');await p.locator('.owner-preview').waitFor();await shot('owner-preview');await btn('Close preview');await btn('Unpublish');await wait('Project removed from the gallery.');
assert.equal((await p.request.get(base+'/showcase/first-light')).status(),404);
await p.locator('.owner-rights input').check();await btn('Publish project');await wait('Project published.');assert.equal((await p.request.get(base+'/showcase/first-light')).status(),200);
console.log('PASS');
}catch(e){console.error(stage,e.name);process.exitCode=1}finally{await browser.close()}
})()
