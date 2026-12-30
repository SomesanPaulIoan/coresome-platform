import {chromium,expect} from "@playwright/test";
import {join} from "node:path";
import {mkdirSync} from "node:fs";
const [, , port, out, kind, mode] = process.argv;
mkdirSync(out,{recursive:true});
const browser = await chromium.launch({channel:"chrome",args:["--disable-gpu"]});
const title={image:"Coresome Image Studio",video:"Coresome Creator Studio",standalone:"ComfyUI"}[kind];
try{
  for(const theme of ["light","dark"]){
    const page=await browser.newPage({viewport:{width:1440,height:940}});
    page.on("pageerror",err=>console.error(err.message));
    await page.addInitScript(value=>localStorage.setItem("coresome-theme-preference",value),theme);
    await page.goto("http://127.0.0.1:"+port+"/app/");
    const heading=page.locator(kind==="image"?".top h1":"#app-name");
    await expect(heading).toBeVisible();
    if(mode==="after"){
      await expect(heading).toHaveText(title);
      await expect(page).toHaveTitle(title);
      if(kind==="video") await expect(page.locator("body")).toHaveClass(/creator-active/);
    }
    await page.evaluate(()=>document.fonts.ready);
    await page.screenshot({path:join(out,mode+"-workspace-"+kind+"-"+theme+".png"),animations:"disabled"});
    console.log(kind,theme,await page.title(),await heading.textContent());
    await page.close();
  }
}finally{await browser.close();}
