import {readFileSync} from "node:fs";
import assert from "node:assert/strict";
const mod=readFileSync(new URL("../../gateway/static/coresome-assets.js",import.meta.url));
const {routePipeline:route}=await import("data:text/javascript;base64,"+mod.toString("base64"));
const fast="flux2-klein-4b",base="flux2-klein-base-4b",edit="qwen-image-edit-2511-fp8mixed";
const models=[fast,base,edit].map(id=>({id,state:"ready"}));
for(const [prompt,n,expected] of [["a portrait",0,fast],["change the light",1,fast],["replace the sofa",1,edit],
  ["@Mira in a swimsuit",1,edit],["@Mira în rochie",1,edit],["@Mira full-length",1,edit],
  ["new hairstyle",1,edit],["schimbă unghiul",1,edit],["two people",2,edit],["one room",3,edit],["four people",4,fast],["overflow",5,null]]){
  assert.equal(route(models,prompt,n),expected);
}
assert.equal(route(models,"two",2,true,fast),fast);
assert.equal(route(models,"two",2,true,base),base);
assert.equal(route(models,"two",2,false,base),null);
assert.equal(route(models,"four",4,false,edit),null);
assert.equal(route(models,"plain",0,false,edit),null);
assert.equal(route(models,"face",1,true,"",false),fast);
assert.equal(route(models,"face",1,true,edit,false),null);
models[2].state="unavailable";
assert.equal(route(models,"pose",1),fast);
assert.equal(route(models,"pose",1,false,edit),null);
assert.equal(route([],"pose",1),null);

assert.equal(route(models.map(m=>({...m,state:"ready"})),"@Mira and @Leo at @CasaMarea",3),fast);
assert.equal(route(models.map(m=>({...m,state:"ready"})),"@Mira with three views",3),fast);
assert.equal(route(models.map(m=>({...m,state:"ready"})),"@Mira @Leo @CasaMarea",3,false,edit),edit);
assert.equal(route(models.map(m=>({...m,state:"ready"})),"@Mira @Mira",2),fast);
assert.equal(route(models.map(m=>({...m,state:"ready"})),"@Mira",2,false,edit),edit);
