import {chromium,expect} from "@playwright/test";
const [,,port,mode,out]=process.argv;
const browser=await chromium.launch({channel:"chrome",args:["--disable-gpu"]});
const studio=await browser.newPage({viewport:{width:1440,height:950},acceptDownloads:true});
studio.setDefaultTimeout(75000);
const screen=studio.locator(".screen"),ctl=name=>screen.getByRole("button",{name,exact:true});
const input=name=>screen.getByLabel(name,{exact:true});
try{
  await studio.goto("http://127.0.0.1:"+Number(port)+"/app/");
  if(mode==='fresh'){
    await ctl('Coresome Assets').click();
    await input("Import Coresome Assets").setInputFiles(out+'/original.zip');
    await expect(ctl("Open restored project")).toBeVisible({timeout:240000});
    await screen.getByLabel(/I have the rights/).first().check();
    await ctl("Open restored project").click();
  }
  await expect(input("Project name")).toHaveValue("Gallery QA",{timeout:240000});
  await ctl('Gallery').click();
  await expect(screen.locator('.tile')).toHaveCount(100);
  await input('Collection filter').selectOption('Set 04');await expect(screen.locator('.tile')).toHaveCount(10);
  await input('Collection filter').selectOption('');await expect(screen.locator('.tile')).toHaveCount(100);
  await studio.screenshot({path:out+'/'+mode+'.png'});
  await ctl('Coresome Assets').click();await screen.getByText('Export ZIP',{exact:true}).click();
  const [download]=await Promise.all([studio.waitForEvent('download',{timeout:240000}),ctl('Entire creative project').click()]);
  await download.saveAs(out+'/'+mode+'.zip');console.log(mode,'100 frames');
}finally{await browser.close()}
