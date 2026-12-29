// Two ordinary QA users and their own signed, active trials. No customer identifiers in output.
import {chromium} from "@playwright/test";
import {customer, logout, get} from "./phase24-3-customer.mjs";
import assert from "node:assert/strict";

assert(process.argv.includes("--approved-qa"));
const browser=await chromium.launch({channel:"chrome",args:["--disable-gpu"]});
const clients=[];
const results=[];
try{
  for(const [letter,card] of [["a","RTX 4080 SUPER"],["b","RTX 5080"]]){
    const context=await browser.newContext();
    const page=await context.newPage();
    await customer(page,letter);
    const client={page,context};
    clients.push(client);
    const active=(await get(page,"instances")).instances.filter(x=>!["FAILED","TERMINATED"].includes(x.status));
    assert.equal(active.length,1);
    const row=active[0];
    assert(row.status==="READY"&&/^qa252-[a-f0-9]{8}-[a-f0-9]{3}$/.test(row.name));
    assert(row.gpu.count===1&&row.gpu.model.endsWith(card));
    client.id=row.id;
  }
  assert(clients[0].id!==clients[1].id);
  for(const {page,id} of clients){
    const status=async (target,suffix="")=>{
      const response=await page.request.get("https://coresome.eu/api/v1/instances/"+encodeURIComponent(target)+suffix,{maxRedirects:0});
      try{return response.status();}finally{await response.dispose();}
    };
    const other=clients.find(x=>x.id!==id).id;
    const checks={own:await status(id),other:await status(other),other_metrics:await status(other,"/metrics")};
    assert.deepEqual(checks,{own:200,other:404,other_metrics:404});
    results.push(checks);
  }
}finally{
  try {
    for(const {page,context} of clients){
      await logout(page);
      await context.close();
    }
  }finally{await browser.close();}
}
console.log(JSON.stringify({utc:new Date().toISOString(),production:true,authenticated:true,
  scope:"QA instance detail and metrics",checks:results,logout:true},null,2));
