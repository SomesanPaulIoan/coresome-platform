// Isolated UI and the real file-backed chat implementation, with a fixed model response.
import {chromium, expect} from "@playwright/test";
import {execFileSync} from "node:child_process";
import {mkdtempSync, rmSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";
import assert from "node:assert/strict";

const root = "https://workspace.test/workspace/" + "a".repeat(32) + "/";
const model = "qwen2.5:0.5b";
const browser = await chromium.launch({channel:"chrome",args:["--disable-gpu"]});
const result = [];
const py = `
import json, sys
from pathlib import Path
from coresome import application_server as app
app.WORKSPACE = Path(sys.argv[1])
body = json.load(sys.stdin)
model = body.pop("model")
if "messages" in body:
    print(json.dumps(app._remember_playground({"model":model, "messages":body["messages"]}, "A blue sky", body["history_version"])))
elif "action" in body:
    print(json.dumps(app._chat_mutation(model,body)))
else:
    print(json.dumps(app._chat_view(app._chat_book(app._playground_history(),model))))
`;
try {
  for (const [width,theme] of [[390,"light"], [1440,"dark"]]) {
    const directory = mkdtempSync(join(tmpdir(),"coresome-history-"));
    const page = await browser.newPage({viewport:{width,height:950}});
    const errors = [];
    const creates = [];
    page.on("pageerror", e => errors.push(e.name));
    await page.addInitScript(t => {
      localStorage.setItem("coresome-theme-preference", t);
      document.cookie = "coresome_csrf_fixture=browser-fixture; path=/";
    },theme);
    await page.route("**/*", async route => {
      const request = route.request();
      if (!request.url().startsWith(root)) return route.abort();
      const path = request.url().slice(root.length).split("?")[0];
      if (!path || /^[a-z-]+\.js$/.test(path) || /^brand\/[a-z.-]+\.svg$/.test(path))
        return route.fulfill({path:"gateway/static/"+(path||"application.html")});
      if (path === "proxy/api/meta") return route.fulfill({json:{kind:"ollama", name:"Playground", upstream_healthy:true,
        models:[{id:model, name:model, state:"ready", readiness:"pre_downloaded"}], selected_model_id:model,
        workflows:[], streaming_chat:true, chat_history:true, named_conversations:true}});
      if (!["proxy/api/chat/history","proxy/api/chat/stream"].includes(path)) return route.fulfill({status:404});
      if (request.method()==="POST") assert.equal(request.headers()["x-coresome-csrf"],"browser-fixture");
      if (path.endsWith("history") && request.method()==="POST" && request.postDataJSON().action==="create") {
        creates.push(request.postData());
        if (creates.length===1) return route.fulfill({status:409,json:{error:"Stop the active response before changing conversations."}});
        if (creates.length===3) return route.fulfill({status:409,json:{error:"Conversation changed. Reload before editing."}});
      }
      const data = JSON.parse(execFileSync("python3",["-c",py,directory], {input:request.postData() || JSON.stringify({model})}));
      if (path.endsWith("stream")) return route.fulfill({contentType:"application/x-ndjson",
        body:[{type:"delta",text:"A blue sky"},{type:"done",history_version:data}].map(s=>JSON.stringify(s)+"\n").join("")});
      return route.fulfill({json:data});
    });
    try {
      page.setDefaultTimeout(9000);
      await page.goto(root);
      const picker = page.locator("#chat-picker");
      await expect(picker).toHaveValue("main");
      await page.fill("#ollama-prompt","What is overhead?");
      await page.click("#ollama-run");
      await expect(page.locator("#chat-new")).toBeEnabled();
      for (const [id,label] of [["chat-new","Flight"],["chat-rename","Travel"]]) {
        page.once("dialog", dialog=>dialog.accept(label));
        await page.click("#"+id);
        await expect(picker.locator("option:checked")).toHaveText(label);
      }
      await page.reload();
      await expect(picker.locator("option:checked")).toHaveText("Travel");
      page.once("dialog", dialog=>dialog.accept());
      await page.click("#chat-delete");
      await expect(picker).toHaveValue("main");
      await expect(page.locator("#result-panel")).toContainText("A blue sky");
      assert.equal(creates.length,2);
      assert.equal(creates[0],creates[1]);
      page.once("dialog", dialog=>dialog.accept("Stale change"));
      await page.click("#chat-new");
      await expect(page.locator("#message")).toHaveText("Conversation changed. Reload before editing.");
      assert.equal(creates.length,3);
      await expect(picker).toHaveValue("main");
      assert(await page.evaluate(()=>document.documentElement.scrollWidth <= innerWidth+1));
      assert.deepEqual(errors,[]);
      result.push({width,theme,create_rename_reload_delete_restore:true,lock_retry:true,stale_rejected:true,overflow:false});
    } finally {
      await page.close();
      rmSync(directory,{recursive:true});
    }
  }
  console.log(JSON.stringify({fixture:"local history with fixed text generation",result},null,2));
} finally { await browser.close(); }
