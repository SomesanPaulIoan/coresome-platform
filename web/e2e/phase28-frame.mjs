// Decode the final displayed frame from the verified Creator Studio browser download.
// This is an offline file conversion. It does not call a generation or workspace API.
import {chromium} from "@playwright/test";
import {readFileSync,writeFileSync} from "node:fs";
import {createHash} from "node:crypto";
import {resolve,join} from "node:path";
import assert from "node:assert/strict";
const root=resolve(process.argv[2]);
const read=name=>JSON.parse(readFileSync(join(root,name),"utf8"));
const receipt=read("receipt.json"),decoded=read("decode.json");
const source=join(root,"caribbean.mp4"),sha=b=>createHash("sha256").update(b).digest("hex");
assert(receipt.first_frame_verified&&receipt.final_state==="TERMINATED"&&receipt.logout);
assert(receipt.files.some(f=>f.name==="caribbean.mp4"&&f.sha256===sha(readFileSync(source))));
const browser=await chromium.launch({channel:"chrome",args:["--disable-gpu"]});
try{
  const page=await browser.newPage();
  await page.route("**/*",route=>route.abort());
  await page.setContent('<input type=file><video muted playsinline></video>');
  await page.locator("input").setInputFiles(source);
  const png=await page.evaluate(async d=>{
    const v=document.querySelector("video");
    v.src=URL.createObjectURL(document.querySelector("input").files[0]);
    await new Promise((ok,fail)=>{v.onloadedmetadata=ok;v.onerror=fail});
    if(v.videoWidth!==d.width||v.videoHeight!==d.height||Math.abs(v.duration-d.seconds)>.01)
      throw Error("Source metadata mismatch");
    const time=(d.frames-.5)*d.seconds/d.frames;
    await new Promise((ok,fail)=>{v.onseeked=ok;v.onerror=fail;v.currentTime=time});
    const c=document.createElement("canvas");
    c.width=v.videoWidth;c.height=v.videoHeight;
    c.getContext("2d").drawImage(v,0,0);
    URL.revokeObjectURL(v.src);
    return c.toDataURL("image/png").split(",")[1];
  },decoded);
  const bytes=Buffer.from(png,"base64");
  assert(bytes.length>10000&&bytes.readUInt32BE(16)===decoded.width&&bytes.readUInt32BE(20)===decoded.height);
  writeFileSync(join(root,"last-frame.png"),bytes,{flag:"wx",mode:0o600});
  console.log("Frame",decoded.frames,decoded.width,decoded.height,sha(bytes));
}finally{await browser.close()}
