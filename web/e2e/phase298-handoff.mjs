import {chromium,expect} from "@playwright/test";
import {join} from "node:path";
import assert from "node:assert/strict";
const [, , port, file, out]=process.argv;
const browser=await chromium.launch({channel:"chrome",args:["--disable-gpu"]});
const context=await browser.newContext({viewport:{width:1440,height:960},recordVideo:{dir:out,size:{width:1440,height:960}}});
const page=await context.newPage(),errors=[];
const snap=name=>page.screenshot({path:join(out,name+".png"),fullPage:true});
page.on("pageerror",error=>errors.push(error.message));
page.setDefaultTimeout(10000);
try{
  await page.goto("http://127.0.0.1:"+port+"/app/");
  await page.locator(".cut-nav").getByRole("button",{name:"Assets"}).click();
  const panel=page.locator(".cut-image-transfer");
  await panel.locator("summary").click();
  await panel.locator("input[type=file]").setInputFiles(file);
  await expect(panel).toContainText("2 eligible",{timeout:12000});
  await panel.getByRole("checkbox").first().check();
  await snap("choose");
  await panel.getByRole("button",{name:/Import selected/}).click();
  await expect(panel).toContainText("1 imported");
  const cards=page.locator(".cut-bin .cut-asset");
  await expect(cards).toHaveCount(1);
  await cards.getByRole("button",{name:"Use as reference"}).scrollIntoViewIfNeeded();
  await snap("imported");
  await cards.getByRole("button",{name:"Use as reference"}).click();
  await expect(page.locator(".cut-generate")).toBeVisible();
  await page.waitForTimeout(600);
  await snap("animate");
  assert.deepEqual(errors,[]);
}catch(e){
  console.error(errors,await page.locator(".cut-image-transfer").textContent({timeout:2000}).catch(()=>"missing"));
  await snap("diagnostic");
  throw e;
}finally{
  await context.close();
  await page.video().saveAs(join(out,"session.webm"));
  await browser.close();
}
