import {exportDialog} from "./image-export.js";
import {canvas, load, render, blob, clamp, point, backdrop, refine, adjustments} from "./image-render.js";

const uid = () => crypto.randomUUID().replaceAll("-","");
const copy = v => structuredClone(v);
const qwenEdit="qwen-image-edit-2511-fp8mixed", flux="flux2-klein-4b", xl="sdxl-base-1.0";
const fixedSteps={"z-image-turbo-bf16":9,"flux2-klein-base-4b":50};
const jobName=(s,name)=>s.model?name(s.model):s.operation==="segment"?"BiRefNet Lite":s.profile?"Resolve · "+s.profile:"Coresome Detail / Noise";
const shapes={"1:1":[1024,1024],"4:3":[1024,768],"3:2":[1152,768],"16:9":[1024,576],
  "9:16":[576,1024],"4:5":[768,960],"2:3":[768,1152]};
const styles={
  "Portrait":["Natural window light, subtle skin texture, catchlights, soft falloff, 85 mm portrait.","4:5"],
  "Landscape":["Early light across layered terrain, distant atmospheric haze, natural color and crisp foreground detail.","16:9"],
  "Architecture":["Architectural photograph at eye level, vertical lines kept straight, warm late afternoon shadows.","3:2"],
  "Interior":["Soft directional daylight, carefully balanced interior exposure, wide-angle composition, natural materials.","4:3"],
  "Real estate":["Bright inviting editorial property photograph, level horizon and realistic scale, daylight through windows.","3:2"],
  "Fashion":["Full-length fashion editorial, sculpted studio light, clean backdrop, realistic fabric texture.","2:3"],
  "White studio":["Unbranded product, centered on a seamless white cyclorama with a soft contact shadow and large softbox highlights.","1:1"],
  "Luxury campaign":["Empty dark marble tabletop beneath a warm spotlight, sweeping silk backdrop, fine gold reflections, space for a product.","4:5"],
  "Outdoor lifestyle":["Empty limestone plinth among olive leaves in warm morning light, dappled shadows and a soft green horizon.","4:3"],
  "Food":["Overhead food editorial, soft sidelight, fresh ingredients and subtle ceramic textures.","4:5"],
  "Social campaign":["Bold geometric composition with negative space for a headline, clean tonal contrast.","9:16"],
  "Illustration":["Hand-painted editorial illustration, layered gouache, expressive contours, restrained palette.","1:1"],
  "Concept art":["Cinematic environment painting, dramatic depth, rim light, atmospheric perspective, widescreen framing.","16:9"]
};
const tools = {
  Generate:"M12 2l2.8 7.2L22 12l-7.2 2.8L12 22l-2.8-7.2L2 12l7.2-2.8Z",
  "Edit with AI":"M3 17l12-12 4 4L7 21H3ZM12 8l4 4M19 1v5M16.5 3.5h5",
  Retouch:"M4 20c0-7 6-3 6-8L20 2l2 2-10 10c-4 0 0 7-8 6Z",
  Background:"M2 5h20v14H2ZM3 17l6-6 4 4 3-3 6 6M16 8h1",
  Enhance:"M3 10V3h7M14 3h7v7M21 14v7h-7M10 21H3v-7M8 12h8m-4-4v8",
  Layers:"M2 7l10-5 10 5-10 5ZM2 12l10 5 10-5M2 17l10 5 10-5",
  Canvas:"M6 2v16h16M2 6h16v16",
  Assets:"M3 3h7v7H3ZM14 3h7v7h-7ZM3 14h7v7H3ZM14 14h7v7h-7Z",
  Projects:"M2 6h8l2 2h10v12H2Z",
};
function layer(type, name, w, h, extra={}) {
  return {id:uid(),type,name,x:0,y:0,w,h,angle:0,opacity:1,blend:"source-over",adjust:{},...extra};
}
function fresh(model) {
  return {schema:1,id:uid(),version:0,title:"Untitled project",width:1024,height:1024,layers:[],assets:[],
    settings:{model,prompt:"",negative:"",cfg:7,steps:25,strength:.65,seed:"",count:1,width:1024,height:1024,
      quality:"Balanced",ratio:"1:1",variations:""},seen:[]};
}

export async function mount({base,meta,request,fileDownloadUrl,fileRequest,uploadFile,roots}) {
  const host=document.createElement("div"), root=host.attachShadow({mode:"open"});
  const link=document.createElement("link");
  link.rel="stylesheet";link.href=base+"/image-studio.css";
  root.append(link);
  const reflectTheme=()=>host.dataset.theme=document.documentElement.dataset.theme;
  reflectTheme();
  new MutationObserver(reflectTheme).observe(document.documentElement,{attributes:true,attributeFilter:["data-theme"]});
  const api="/api/creator/image/", get=path=>request(api+path);
  const post=(path,body,portable=false)=>request((portable?"/api/creator/portable/":api)+path,{
    method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
  const url=(src,thumb=false)=>base+"/proxy"+api+(thumb?"thumb/":"media/")+src;
  const feature=id=>meta.image_studio.features.includes(id);
  const master=a=>a&&Math.max(a.width,a.height)>4096;
  const pixels=(w,h)=>w+" × "+h+" px · "+(w*h/1e6).toFixed(2)+" MP";
  const imageCache=new Map();
  function image(src){
    if(!/^[a-f0-9]{64}$/.test(src))throw new Error("Missing image reference.");
    if(!imageCache.has(src)){
      while(imageCache.size>=2)imageCache.delete(imageCache.keys().next().value);
      const pending=load(url(src)).catch(e=>{if(imageCache.get(src)===pending)imageCache.delete(src);throw e;});
      imageCache.set(src,pending);
    }
    return imageCache.get(src);
  }
  const assetsModule=feature("creative")?await import("./coresome-assets.js"):null;
  const projects=(await get("projects")).projects;
  const initial=projects.find(p=>!p.damaged);
  let doc=initial?await get("projects/"+initial.id):fresh(meta.selected_model_id);
  let selected=doc.layers.at(-1)?.id, tool="Generate", view="After", fit=true, zoom=1, panX=0,panY=0,
    draft=0, saved=0, timer, saving, paintSeq=0, busy=false, original, savedJobs=[], selection=new Set(),
    mask, drag, brush="Paint", brushSize=65, softness=35, opacity=100, radius=4, tolerance=25, split=50,
    assetId, filter="", favorites=false, order="Newest", earlier=[],later=[],rate,canvasMode="Select",comparison,preview,queueStamp="";
  const stacks=new Map();
  let epoch=0, activation=0, previousId, maskWrite, loadingMask, resident, decoding=false, fileAsLayer=false;
  const byId=id=>doc.assets.find(a=>a.assetId===id);
  const identity=a=>a.assetId??=uid();
  const activeAsset=()=>preview||byId(assetId);
  const origin=a=>a.source||a.parent||a.src;
  const sheet=()=>copy({width:doc.width,height:doc.height,layers:doc.layers,mask:doc.mask||null,
    original:doc.original||null,selected:selected||null});
  const library=assetsModule?.createLibrary({el,row:parent=>row(parent),hint:(...args)=>hint(...args),field,pick:(...args)=>pick(...args),button,
    action,changed,save,post,get,upload,uploadFile,downloadFile,notify:(...args)=>notify(...args),activate,activeAsset,feature,
    url,film,panel,submit,switchProject,document:()=>doc,models:meta.models});
  function initialize(){
    library?.reset();
    if(library)doc.settings={...fresh(meta.selected_model_id).settings,...doc.settings};
    stacks.clear();previousId=undefined;selection.clear();imageCache.clear();
    earlier=[];later=[];epoch++;doc.views??={};
    for(const a of doc.assets)identity(a);
    // Older projects saved only the visible composition. Keep it intact.
    const top=doc.layers.findLast(l=>l.src&&!l.hidden);
    assetId=byId(doc.activeAsset)?.assetId||doc.assets.find(a=>a.src===top?.src)?.assetId;
    doc.activeAsset=assetId??null;
    selected=doc.layers.at(-1)?.id;
    preview=byId(doc.inspectAsset);if(!master(preview))preview=null;
    comparison=preview?origin(preview):null;
  }
  initialize();
  const current=()=>doc.layers.find(l=>l.id===selected);
  const notify=(message,error=false)=>{notice.textContent=message;notice.classList.toggle("error",error);};
  async function action(fn){try{await fn();}catch(e){notify(e.message||"Unable to complete the operation.",true);}}
  function el(tag,parent,text,cls){
    const n=document.createElement(tag); if(cls)n.className=cls;
    if(text!==undefined)n.textContent=text;parent.append(n);return n;
  }
  const row=parent=>el("div",parent,undefined,"row");
  const hint=(parent,text)=>el("p",parent,text,"hint");
  function button(parent,text,fn,cls=""){
    const b=el("button",parent,text,cls);b.type="button";b.onclick=()=>action(()=>fn(b));return b;
  }
  function field(parent,label,value,fn,options={}){
    const node=el("label",parent);el("span",node,label);
    const input=el(options.list?"select":options.area?"textarea":"input",node);
    if(options.list){
      for(const entry of options.list){
        const [id,title]=Array.isArray(entry)?entry:[entry,entry];
        const option=el("option",input,title);option.value=id;
      }
    }else if(!options.area)input.type=options.type||"text";
    for(const k of ["min","max","step","placeholder","maxLength","accept"])if(options[k]!=null)input[k]=options[k];
    input.setAttribute("aria-label",label);
    if(options.type==="checkbox"){input.checked=!!value;node.className="check";}
    else if(options.type!=="file")input.value=value??"";
    const valueOf=()=>options.type==="checkbox"?input.checked:options.type==="number"||options.type==="range"?
        clamp(Number(input.value),options.min??-32768,options.max??32768):input.value;
    input[options.live?"oninput":"onchange"]=()=>action(()=>fn(valueOf(),input));
    return input;
  }
  const number=(parent,title,value,fn,min=0,max=4096,step=1)=>field(parent,title,value,fn,{type:"number",min,max,step});
  const pick=(parent,title,value,list,fn)=>field(parent,title,value,fn,{list});
  function slider(parent,title,value,min,max,fn,live=false){
    const input=field(parent,title,value,fn,{type:"range",min,max,step:1,live});
    const label=input.parentElement.firstChild;
    const show=()=>label.textContent=title+"  "+input.value;
    input.addEventListener("input",show); show();
    return input;
  }
  function download(href,name){
    const a=el("a",root);a.href=href;a.download=name;a.click();a.remove();
  }
  const screen=el("main",root,undefined,"screen");
  const top=el("div",screen,undefined,"top");
  const mark=el("span",top,undefined,"mark");mark.setAttribute("aria-hidden","true");
  el("h1",top,"Coresome Image Studio");
  const title=el("input",top,undefined,"title");title.value=doc.title;title.maxLength=120;
  title.setAttribute("aria-label","Project name");title.oninput=()=>{doc.title=title.value.trim()||"Untitled project";changed();};
  title.onchange=()=>{title.value=doc.title;};
  const status=el("span",top,"Saved","save");status.role="status";
  const undo=button(top,"↶",()=>travel(earlier,later),"icon"),redo=button(top,"↷",()=>travel(later,earlier),"icon");
  undo.setAttribute("aria-label","Undo");redo.setAttribute("aria-label","Redo");
  button(top,"Save",()=>save(),"saveBtn");
  const theme=button(top,"◐",()=>document.getElementById("theme-toggle").click(),"icon");
  theme.setAttribute("aria-label","Switch color theme");
  button(top,"Export",openExport,"primary").setAttribute("aria-haspopup","dialog");
  const rail=el("nav",screen,undefined,"rail");rail.setAttribute("aria-label","Creative tools");
  const availableTools=library?{Generate:tools.Generate,"Coresome Assets":"M12 2l9 5v10l-9 5-9-5V7z M3 7l9 5 9-5 M12 12v10 M7.5 4.5l9 5",...tools}:tools;
  for(const [name,path] of Object.entries(availableTools)){
    const b=button(rail,"",()=>panel(name));
    const svg=document.createElementNS("http://www.w3.org/2000/svg","svg");
    svg.setAttribute("viewBox","0 0 24 24");svg.setAttribute("aria-hidden","true");
    const line=document.createElementNS(svg.namespaceURI,"path");line.setAttribute("d",path);
    svg.append(line);b.append(svg);el("span",b,library&&name==="Assets"?"Gallery":name);b.dataset.tool=name;
  }
  const work=el("section",screen,undefined,"work");work.setAttribute("aria-label","Image canvas");
  const bar=el("div",work,undefined,"bar");
  const mode=button(bar,"Pan",()=>{canvasMode=canvasMode==="Pan"?"Select":"Pan";mode.textContent=canvasMode==="Pan"?"Pan on":"Pan";});
  mode.title="Toggle pan tool. Hold Space to pan.";
  button(bar,"−",()=>magnify(.8)).setAttribute("aria-label","Zoom out");
  const scale=button(bar,"Fit",()=>reset());
  button(bar,"+",()=>magnify(1.25)).setAttribute("aria-label","Zoom in");
  button(bar,"1:1",()=>{fit=false;zoom=1;panX=panY=0;draw();}).title="Actual pixels";
  button(bar,"Grid",b=>{grid.hidden=!grid.hidden;b.setAttribute("aria-pressed",String(!grid.hidden));});
  const compare=pick(bar,"Compare",view,["After","Before","Split","Side by side"],value=>{view=value;draw();});
  const full=button(bar,"⛶",async()=>{if(document.fullscreenElement)await document.exitFullscreen();else await work.requestFullscreen();},"icon");
  full.setAttribute("aria-label","Fullscreen");
  full.textContent="⛶";
  full.style.fontSize="0";
  full.insertAdjacentHTML("beforeend",'<svg width="17" height="17" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true"><path d="M2 7V2H7M13 2H18V7M18 13V18H13M7 18H2V13"/></svg>');
  const stage=el("div",work,undefined,"stage");stage.tabIndex=0;stage.setAttribute("role","group");
  stage.setAttribute("aria-label","Canvas. Drag layers to position them or use arrow keys.");
  const plane=el("div",stage,undefined,"plane"), before=el("canvas",plane), after=el("canvas",plane),
    overlay=el("canvas",plane),grid=el("div",plane,undefined,"grid"),divider=el("div",plane,undefined,"divider");
  const proof=document.createElement("img");
  proof.alt="Enhanced original";proof.className="proof";proof.draggable=false;proof.hidden=true;
  proof.onerror=()=>notify("Preview unavailable. Download the original PNG from Assets.",true);
  plane.insertBefore(proof,overlay);
  grid.hidden=true;
  const empty=el("div",stage,undefined,"empty");
  el("div",empty,"✧","star");el("h2",empty,"Create. Edit. Imagine.");
  hint(empty,"Start with a prompt or bring in a photo.");
  const openFile=el("input",screen);
  openFile.type="file";openFile.accept="image/png,image/webp,image/jpeg";openFile.multiple=true;openFile.hidden=true;
  openFile.setAttribute("aria-label","Source images");
  button(empty,"Import images",()=>openFile.click(),"primary");
  const range=el("input",work,undefined,"compare");range.type="range";range.value=split;range.hidden=true;
  range.setAttribute("aria-label","Comparison divider");range.oninput=()=>{split=Number(range.value);position();};
  const loading=el("div",stage,"Opening image…","decoding");loading.role="status";loading.hidden=true;
  const dimensions=el("div",work,undefined,"dimensions");
  const strip=el("div",work,undefined,"strip");
  const inspector=el("aside",screen,undefined,"inspector");inspector.setAttribute("aria-label","Inspector");
  const foot=el("div",screen,undefined,"foot");
  const notice=el("span",foot,"","notice");notice.role="status";
  const budget=el("span",foot,"Ready time includes editing and idle time.");
  const queueBtn=button(foot,"Queue",()=>panel("Queue"));
  button(strip,"+ Import",()=>openFile.click());
  const history=el("div",strip,undefined,"history");
  function changed(){
    draft++;status.textContent="Unsaved";clearTimeout(timer);timer=setTimeout(()=>action(save),750);
  }
  async function save(){
    if(maskWrite)await maskWrite;
    clearTimeout(timer);
    while(saving)await saving;
    if(saved===draft && doc.version)return;
    const captured=draft,project=doc;
    status.textContent="Saving…";
    saving=post("projects/save",doc).then(result=>{
      if(project===doc){doc.version=result.version;saved=captured;status.textContent=saved===draft?"Saved":"Unsaved";}
    }).catch(e=>{status.textContent="Save failed";throw e;}).finally(()=>saving=null);
    await saving;
    if(saved!==draft)await save();
  }
  function checkpoint(){
    earlier.push(sheet());if(earlier.length>40)earlier.shift();later=[];
  }
  function edit(fn,refresh=true){
    if(preview)throw new Error("Open an editable source first.");
    if(view!=="After"){view="After";comparison=null;}
    checkpoint();fn();changed();draw();if(refresh)panel(tool);
  }
  function restore(state){
    const {selected:id,...data}=state;
    Object.assign(doc,data);selected=doc.layers.some(l=>l.id===id)?id:doc.layers.at(-1)?.id;
  }
  async function travel(from,to){
    if(!from.length||preview||maskWrite||drag)return;
    ++epoch;to.push(sheet());restore(from.pop());comparison=null;view="After";changed();
    clearPlane();loadMask();panel(tool);draw();film();
  }
  function reset(){const changed=!fit;fit=true;panX=panY=0;if(changed)draw();else position();}
  function magnify(ratio){const changed=fit;fit=false;zoom=clamp(zoom*ratio,.04,10);if(changed)draw();else position();}
  function clearPlane(){
    paintSeq++;original=null;decoding=true;loading.hidden=false;loading.textContent="Opening image…";
    plane.style.visibility="hidden";stage.setAttribute("aria-busy","true");
    proof.removeAttribute("src");
    for(const c of [after,before,overlay])c.width=c.height=1;
  }
  function endPreview(){
    if(!preview)return;
    loadMask();preview=null;doc.inspectAsset=null;comparison=null;view="After";epoch++;
    clearPlane();fit=true;panX=panY=0;changed();film();draw();
  }
  function park(){
    const id=assetId||"composition";
    stacks.set(id,{earlier,later});
    // A plain image can be restored directly, without 256 redundant layer stacks.
    const a=byId(assetId),l=doc.layers[0];
    const plain=a&&doc.layers.length===1&&l.src===a.src&&!doc.mask&&!l.mask&&!l.group&&!l.locked&&
      !l.hidden&&!l.flipX&&!l.flipY&&!l.shadow&&!l.angle&&!l.x&&!l.y&&l.blend==="source-over"&&
      l.opacity===1&&!Object.keys(l.adjust||{}).length&&l.w===doc.width&&l.h===doc.height&&
      a.width===doc.width&&a.height===doc.height&&l.name===a.name&&doc.original===origin(a);
    if(!plain&&(assetId||doc.layers.length||doc.mask))doc.views[id]=sheet();
    else delete doc.views[id];
  }
  async function activate(a,next,mode="After",baseline){
    if(!a||!doc.assets.includes(a)||drag)return;
    const project=doc,request=++activation;
    if(maskWrite){
      // A slow mask upload still belongs to the outgoing sheet. Mark the
      // transition busy immediately and let only the latest click commit.
      clearPlane();loading.textContent="Saving selection…";
      try{await maskWrite;}
      catch(e){if(project===doc&&request===activation)draw();throw e;}
    }
    if(project!==doc||request!==activation||!doc.assets.includes(a))return;
    next??=tool;
    const id=identity(a);
    if(!master(a)&&assetId!==id){
      park();previousId=assetId||"composition";
      assetId=doc.activeAsset=id;
      const savedView=doc.views[id];
      if(savedView)restore(savedView);
      else {
        const first=layer("image",a.name,a.width,a.height,{src:a.src});
        restore({width:a.width,height:a.height,layers:[first],mask:null,original:origin(a),selected:first.id});
      }
      delete doc.views[id];
      ({earlier=[],later=[]}=stacks.get(id)||{});
      stacks.delete(id);
    }
    preview=master(a)?a:null;doc.inspectAsset=preview?id:null;
    ++epoch;comparison=baseline||(preview?origin(a):null);view=mode;fit=true;panX=panY=0;
    clearPlane();if(!preview)loadMask();
    const scroll=inspector.scrollTop, offset=inspector.querySelector(".gallery")?.scrollTop||0;
    const same=tool===next;
    changed();film();draw();panel(next);
    if(same){
      inspector.scrollTop=scroll;
      const list=inspector.querySelector(".gallery");
      if(list){list.scrollTop=offset;list.querySelector(".on")?.scrollIntoView({block:"nearest"});}
    }
    notify(a.name+" · "+pixels(a.width,a.height));
  }
  function position(){
    const visible=preview||doc;
    const side=view==="Side by side",w=visible.width*(side?2:1),h=visible.height;
    if(fit)zoom=Math.max(.02,Math.min((stage.clientWidth-48)/w,(stage.clientHeight-48)/h));
    scale.textContent=Math.round(zoom*100)+"% · Fit";
    plane.style.width=w*zoom+"px";plane.style.height=h*zoom+"px";
    plane.style.transform="translate(calc(-50% + "+panX+"px),calc(-50% + "+panY+"px))";
    plane.classList.toggle("side",side);
    before.hidden=view==="After";after.hidden=view==="Before"||master(preview);
    proof.hidden=!master(preview)||view==="Before";
    after.style.clipPath=view==="Split"?"inset(0 0 0 "+split+"%)":"";
    proof.style.clipPath=after.style.clipPath;
    divider.hidden=range.hidden=view!=="Split";divider.style.left=split+"%";
    overlay.hidden=!!preview||!["Retouch","Background"].includes(tool)||view!=="After";
    dimensions.textContent=(view!=="After"&&original?"Before "+original.naturalWidth+" × "+original.naturalHeight+"   /   ":"")+
      (activeAsset()?(activeAsset().name+"  ·  "):"")+pixels(visible.width,visible.height)+(preview?" · AI master":"");
  }
  function draw(){
    const stamp=++paintSeq;
    undo.disabled=!!preview||!earlier.length;redo.disabled=!!preview||!later.length;
    empty.hidden=!!preview||!!doc.layers.length;plane.hidden=!empty.hidden;
    compare.disabled=!doc.original&&!comparison;
    if(compare.disabled)view="After";compare.value=view;
    position();
    requestAnimationFrame(()=>action(async()=>{
      if(stamp!==paintSeq)return;
      try{
      if(loadingMask)await loadingMask;
      if(stamp!==paintSeq)return;
      if(master(preview)){
        // Keep the 8K original out of the layer renderer. Load it directly only
        // during full-resolution inspection, with one shared pan and zoom.
        const href=fit?base+"/proxy"+api+"preview/"+preview.src:url(preview.src);
        if(proof.getAttribute("src")!==href){
          decoding=true;stage.setAttribute("aria-busy","true");
          plane.style.visibility="hidden";loading.hidden=false;loading.textContent="Decoding master…";
          proof.src=href;
        }
        await proof.decode();
        if(stamp!==paintSeq)return;
        if(!fit&&(proof.naturalWidth!==preview.width||proof.naturalHeight!==preview.height))
          throw new Error("Master dimensions changed. Reopen this image.");
        if(view!=="After"&&(comparison||doc.original)){
          const src=await image(comparison||doc.original);
          if(stamp!==paintSeq)return;
          original=src;before.width=src.width;before.height=src.height;
          before.getContext("2d").drawImage(src,0,0);
        }
        position();
      }else{
      proof.removeAttribute("src");
      const snapshot=sheet();
      const c=await render(snapshot,image,{scale:fit?Math.min(1,1536/Math.max(snapshot.width,snapshot.height)):1,stale:()=>stamp!==paintSeq});
      if(!c||stamp!==paintSeq)return;
      after.width=c.width;after.height=c.height;after.getContext("2d").drawImage(c,0,0);
      if(view!=="After"&&(comparison||doc.original)){
        const source=await image(comparison||doc.original);
        if(stamp!==paintSeq)return;
        original=source;before.width=c.width;before.height=c.height;
        const ratio=Math.min(c.width/source.width,c.height/source.height);
        before.getContext("2d").drawImage(source,(c.width-source.width*ratio)/2,(c.height-source.height*ratio)/2,
          source.width*ratio,source.height*ratio);
      }
      const ref=inspector.querySelector("canvas.reference");
      if(ref){ref.width=ref.width;ref.getContext("2d").drawImage(after,0,0,ref.width,ref.height);}
      }
      if(stamp!==paintSeq)return;
      position();decoding=false;loading.hidden=true;plane.style.visibility="";stage.setAttribute("aria-busy","false");
      }catch(e){
        if(stamp!==paintSeq)return;
        plane.style.visibility="hidden";loading.hidden=false;loading.textContent="Unable to display this image. Reopen or restore its source.";
        stage.setAttribute("aria-busy","false");throw e;
      }
    }));
  }
  function loadMask(){
    mask=canvas(doc.width,doc.height);
    const target=mask,src=doc.mask;
    showMask();
    loadingMask=src?image(src).then(img=>{
      if(target!==mask)return;
      target.getContext("2d").drawImage(img,0,0,target.width,target.height);showMask();
    }):null;
    return loadingMask;
  }
  function showMask(){
    overlay.width=doc.width;overlay.height=doc.height;
    const c=overlay.getContext("2d");
    c.drawImage(mask,0,0);c.globalCompositeOperation="source-in";c.fillStyle="#ff397d88";c.fillRect(0,0,doc.width,doc.height);
  }
  async function upload(file){
    if(file.size>16*1024**2)throw new Error("Choose a PNG, JPEG or WebP up to 16 MiB.");
    return request(api+"upload",{method:"POST",headers:{"Content-Type":"application/octet-stream"},body:file});
  }
  const storeCanvas=async c=>upload(await blob(c));
  function saveMask(){
    showMask();
    const target=mask,stamp=epoch;
    const task=storeCanvas(target).then(result=>{
      if(stamp===epoch&&target===mask&&task===maskWrite)edit(()=>doc.mask=result.src,false);
    }).finally(()=>{if(task===maskWrite)maskWrite=null;});
    return maskWrite=task;
  }
  function addImage(a,replace=false,below=false){
    if(master(a))throw new Error("Open this full-size output in Compare. Edit its source and enhance again to make changes.");
    const l=layer("image",a.name,a.width,a.height,{src:a.src});
    if(replace||!doc.layers.length){
      doc.layers=[];doc.width=a.width;doc.height=a.height;doc.original=a.parent||a.src;
      doc.mask=null;mask=canvas(doc.width,doc.height);showMask();reset();comparison=null;view="After";
    }else{
      const k=below?Math.max(doc.width/a.width,doc.height/a.height):Math.min(1,doc.width/a.width,doc.height/a.height);
      l.w*=k;l.h*=k;l.x=(doc.width-l.w)/2;l.y=(doc.height-l.h)/2;
    }
    if(below)doc.layers.unshift(l);else doc.layers.push(l);selected=l.id;
  }
  async function ingest(files,asLayer=false){
    if(busy)return;
    busy=true;
    try{
      const items=Array.from(files);
      if(items.length>24)throw new Error("Import up to 24 images at a time.");
      if(items.length+doc.assets.length>256)throw new Error("Project full. Import fewer images or start another project.");
      let count=0;
      const project=doc;

      for(const f of items){
        notify("Importing "+(count+1)+" of "+items.length);
        const a={...await upload(f),name:f.name.slice(0,120),created:Date.now()};
        if(doc!==project)throw new Error("Project changed. Import stopped.");
        identity(a);doc.assets.push(a);changed();
        if(count===0){
          if(asLayer&&doc.layers.length&&!preview)edit(()=>addImage(a),false);
          else await activate(a,"Assets");
        }
        film();count++;
      }
      notify(count+" imported");panel(items.length>1?"Assets":"Layers");
    }finally{busy=false;openFile.value="";}
  }
  openFile.onchange=()=>action(()=>{const add=fileAsLayer;fileAsLayer=false;return ingest(openFile.files,add);});
  openFile.oncancel=()=>fileAsLayer=false;
  stage.ondragover=e=>e.preventDefault();
  stage.ondrop=e=>{e.preventDefault();action(()=>ingest(e.dataTransfer.files));};
  function film(){
    const active=activeAsset();
    const x=history.scrollLeft;
    history.replaceChildren();
    for(const a of [...doc.assets].reverse()){
      const b=button(history,"",()=>activate(a),"thumb");
      const img=el("img",b);img.alt=a.name;img.loading="lazy";img.decoding="async";img.src=url(a.src,true);
      b.title=a.name+" · "+a.width+" × "+a.height;b.dataset.asset=identity(a);
      b.setAttribute("aria-pressed",String(a===active));b.classList.toggle("on",a===active);
    }
    history.scrollLeft=x;
    history.querySelector(".on")?.scrollIntoView({block:"nearest",inline:"nearest"});
  }
  function coordinates(e){
    const r=plane.getBoundingClientRect();
    return [(e.clientX-r.left)/zoom,(e.clientY-r.top)/zoom];
  }
  function dab(x,y){
    const ctx=mask.getContext("2d");
    ctx.globalCompositeOperation=brush==="Erase"?"destination-out":"source-over";
    ctx.globalAlpha=opacity/100;
    const r=brushSize/2,g=ctx.createRadialGradient(x,y,0,x,y,r);
    g.addColorStop(0,"#fff");g.addColorStop((100-softness)/100,"#fff");g.addColorStop(1,"#fff0");
    ctx.fillStyle=g;ctx.fillRect(x-r,y-r,2*r,2*r);
    ctx.globalAlpha=1;ctx.globalCompositeOperation="source-over";
  }
  let space=false;
  stage.onpointerdown=e=>{
    if(decoding || (!preview&&!doc.layers.length) || busy || e.target.closest("button"))return;
    const [x,y]=coordinates(e);stage.setPointerCapture(e.pointerId);
    drag={x,y,px:e.clientX,py:e.clientY,kind:"pan",panX,panY};
    if(e.target===divider){drag.kind="split";return;}
    if(space||preview||canvasMode==="Pan"||view!=="After")return;
    if(["Retouch","Background"].includes(tool)){
      drag.kind="mask";drag.last=[x,y];
      if(brush==="Rectangle")drag.base=mask.getContext("2d").getImageData(0,0,mask.width,mask.height);
      else dab(x,y);
      showMask();return;
    }
    const l=[...doc.layers].reverse().find(item=>{
      const [u,v]=point(item,x,y);
      return !item.hidden && !item.locked && u>=0&&v>=0&&u<=item.w&&v<=item.h;
    });
    if(!l)return;
    selected=l.id;drag.kind="move";
    drag.items=doc.layers.filter(i=>!i.locked&&(i===l||l.group&&l.group===i.group)).map(i=>[i,i.x,i.y]);
    if(tool==="Layers")panel("Layers");
  };
  stage.onpointermove=e=>{
    if(!drag)return;
    const [x,y]=coordinates(e);
    if(drag.kind==="split"){
      split=clamp(x/(preview||doc).width*100,0,100);range.value=split;position();
    }else if(drag.kind==="pan"){
      panX=drag.panX+e.clientX-drag.px;panY=drag.panY+e.clientY-drag.py;position();
    }else if(drag.kind==="move"){
      if(!drag.moved){checkpoint();drag.moved=true;}
      for(const [l,u,v] of drag.items){l.x=Math.round(u+x-drag.x);l.y=Math.round(v+y-drag.y);}
      draw();
    }else{
      if(drag.base){
        const ctx=mask.getContext("2d");ctx.putImageData(drag.base,0,0);ctx.globalAlpha=opacity/100;
        ctx.fillRect(drag.x,drag.y,x-drag.x,y-drag.y);ctx.globalAlpha=1;
      }else{
        const [a,b]=drag.last,n=Math.max(1,Math.ceil(Math.hypot(x-a,y-b)/Math.max(1,brushSize*.18)));
        for(let i=1;i<=n;i++)dab(a+(x-a)*i/n,b+(y-b)*i/n);
        drag.last=[x,y];
      }
      showMask();
    }
  };
  stage.onpointerup=stage.onpointercancel=()=>{
    if(drag?.kind==="mask")action(saveMask);
    if(drag?.moved){changed();panel(tool);}
    drag=null;
  };
  stage.addEventListener("wheel",e=>{e.preventDefault();magnify(e.deltaY<0?1.12:1/1.12);},{passive:false});
  window.addEventListener("resize",position);
  document.addEventListener("fullscreenchange",position);
  link.addEventListener("load",position);
  function modelName(id){return meta.models.find(m=>m.id===id)?.name||id;}
  function updateResident(){
    const node=inspector.querySelector(".residency");
    if(!node)return;
    const running=savedJobs.find(j=>j.settings.model===node.dataset.model&&j.state==="loading and sampling");
    node.textContent=meta.models.find(m=>m.id===node.dataset.model)?.state!=="ready"?"Unavailable · settings only":running?"Loading and sampling…":resident===node.dataset.model?"Loaded on this GPU":"Loads on next job";
  }
  function modelPicker(container,editing){
    const s=doc.settings;
    const choices=meta.models.filter(m=>editing||m.id!==qwenEdit);
    const auto=library&&editing&&choices.some(m=>m.id===qwenEdit&&m.state==="ready");
    const choose=id=>{
      if(auto){
        s.manualEdit=id!=="auto";
        if(!s.manualEdit)id=flux;
        changed();
      }
      if(!meta.models.some(m=>m.id===id))throw new Error("This model is unavailable on the current GPU.");
      if(id===s.model)return;
      s.model=id;
      if(id===qwenEdit||fixedSteps[id]||s.width*s.height>1024**2){s.width=s.height=1024;s.ratio="1:1";}
      changed();panel(tool);notify(modelName(id)+" · "+(id===resident?"Already loaded":"Loads on next job in this rental"));
    };
    const box=el("div",container,undefined,"model-picker");
    const automatic=auto&&!s.manualEdit&&s.model===flux;
    pick(box,"Model",automatic?"auto":s.model,[...(auto?[["auto","Automatic"]]:[]),...choices.map(m=>[m.id,m.name+(m.state==="ready"?"":" · unavailable")])],choose);
    if(automatic)hint(box,"Routes complex edits at 1024 × 1024 to Qwen. Other sizes use Klein.");
    const note=el("span",box,"","residency");note.dataset.model=s.model;updateResident();
    const menu=el("details",box);el("summary",menu,"Explore included models");
    const search=field(menu,"Find a model","",v=>list(v),{type:"search",live:true,placeholder:"Name or use"});
    const options=el("div",menu,undefined,"choices");
    function list(value){
      options.replaceChildren();
      for(const m of choices){
        const fixed=fixedSteps[m.id];
        const description=m.id===qwenEdit?"Advanced reference editing · 1024² · 40 steps":fixed?(fixed===9?"Photography and lettering":"Detailed compositions")+" · Generate · 1024² · "+fixed+" steps":
          m.id===flux?"Generate and edit · 4 steps · "+(feature("large")?"up to 2048² native":"up to 1 MP"):
          "Generate, edit and retouch · up to 1 MP · 4–40 steps";
        if(!(m.name+" "+description).toLowerCase().includes(value.toLowerCase()))continue;
        const b=button(options,m.name,()=>choose(m.id));
        b.setAttribute("aria-pressed",String(s.model===m.id));
        b.disabled=m.state!=="ready"||!!(editing&&fixed);
        el("small",b,b.disabled?(m.state!=="ready"?"Unavailable on this rental":"Generation only"):description);
      }
      if(!options.childElementCount)hint(options,"No included models match.");
    }
    list(search.value);
  }
  function generation(parent,operation){
    const s=doc.settings;
    const masked=["inpaint","expand"].includes(operation);
    if(operation==="generate"&&s.model===qwenEdit){s.model=flux;changed();}
    const model=masked?xl:s.model;
    if(!masked)modelPicker(parent,operation==="edit");
    else el("strong",parent,"SDXL Base 1.0 · masked editing");
    const fixed=model===qwenEdit?40:fixedSteps[model];
    const large=feature("large")&&model===flux&&operation==="generate";
    const modelRow=meta.models.find(m=>m.id===model);
    hint(parent,!modelRow||modelRow.state!=="ready"?"Unavailable here. Choose a mounted model.":
      model===qwenEdit?"Complex edits · 1024 square · 40 steps":(fixed?(fixed===9?"Z-Image · photography and type · 9 steps":"Undistilled Klein · 50 steps")+" · 1024 square · generation only":model===flux?"Fast concepts and instruction edits · FP8 · 4 steps":"Photographs and composition control · SDXL")+
      " · "+modelRow.required_vram_gb+" GB minimum");
    if(operation==="generate")pick(parent,"Creative starting point","",["",...Object.keys(styles)],v=>{
      if(!v)return;const [prompt,ratio]=styles[v];s.prompt=prompt;s.ratio=fixed?"1:1":ratio;[s.width,s.height]=shapes[s.ratio];changed();panel(tool);
    });
    if(operation==="edit"){
      if(s.width*s.height>1024**2){
        [s.width,s.height]=shapes[s.ratio=doc.width===doc.height?"1:1":doc.width>doc.height?"3:2":"2:3"];
        changed();
      }
      hint(parent,"Reference edits use up to 1 MP. The original keeps its full resolution.");
      const examples={
        "Left side":"Rotate the camera 60 degrees to the left around the building. A dramatic oblique view down the left wall, with the corner at frame right, the pool receding diagonally into the distance. Wide establishing shot from the shaded side garden showing two perpendicular walls.",
        "Right side":"Change to an extreme three-quarter view from the right, camera orbit 65 degrees to the right, long right exterior wall and side passage dominate the foreground, pool on the left. Strong diagonal perspective. Wide-angle architectural photograph.",
        "Street entrance":"Show the opposite side of the house seen from the road. Replace the swimming pool with a cobblestone driveway, tropical front garden, large oak entry door and slatted garage. Photograph from across the street facing the entrance, architecture magazine.",
        "Drone view":"Transform into a high-altitude aerial photograph taken from 80 meters above. The camera looks straight down at the flat white roof. Top-down plan view, whole property is small in the center, rectangular turquoise pool, garden boundary and palm crowns visible from overhead. No horizon.",
        "Night lighting":"Keep this exact viewpoint. Change to night, with warm interior lights and pool reflections.",
        "Materials":"Replace the exterior render with pale limestone. Keep the existing openings and layout."
      };
      pick(parent,"Architecture study","",["",...Object.keys(examples)],v=>{
        if(v){s.prompt=examples[v];changed();panel(tool);}
      });
      hint(parent,"The model can keep the original angle or invent unseen features. Check the roof, facade and surroundings.");
    }
    const directions=field(parent,operation==="generate"?"Prompt":"Describe your change",s.prompt,v=>{s.prompt=v;changed();},
      {area:true,live:true,maxLength:2000,placeholder:operation==="generate"?"Describe a subject, setting and light…":"What should change?"});
    if(operation==="generate")library?.controls(parent,()=>estimate());
    if(!masked){
      if(large&&s.width===s.height){
        const sizes={"Fast":768,"Balanced":1024,"High Quality":1536,"Maximum Quality":2048};
        const name=Object.keys(sizes).find(k=>sizes[k]===s.width)||"Custom";
        pick(parent,"Quality",name,[...Object.keys(sizes),...(name==="Custom"?[name]:[])],v=>{
          if(!sizes[v])return;
          s.width=s.height=sizes[v];s.ratio="1:1";changed();panel(tool);
        });
        hint(parent,"Four sampling steps at each native size. Large canvases can alter the composition.");
      }
      const shape=row(parent);
      if(!fixed)pick(shape,"Aspect ratio",s.ratio,[...Object.keys(shapes),"Custom"],v=>{
        s.ratio=v;if(shapes[v])[s.width,s.height]=shapes[v];changed();panel(tool);
      });
      number(shape,"Images",s.count,v=>{s.count=Math.round(v);changed();},1,8);
      if(!fixed&&s.ratio==="Custom"){
        const dims=row(parent);
        for(const [k,name] of [["width","Width"],["height","Height"]])number(dims,name,s[k],v=>{s[k]=v;changed();panel(tool);},512,1536,64);
      }
      if(model===xl)pick(parent,"Quality",s.quality,["Fast","Balanced","High Quality","Maximum Quality","Custom"],v=>{
        s.quality=v;s.steps=({"Fast":12,"Balanced":25,"High Quality":32,"Maximum Quality":40})[v]||s.steps;changed();panel(tool);
      });
      if(operation==="edit"&&model===xl){
        slider(parent,"Strength",Math.round(s.strength*100),10,100,v=>{s.strength=v/100;changed();});
        button(parent,"Preserve composition",()=>{s.strength=.32;changed();panel(tool);});
      }
    }
    if(fixed&&model!==qwenEdit&&operation==="edit")hint(parent,"Choose Klein 4B or SDXL for a reference edit. Your source and settings are saved.");
    if(!masked&&model===xl)hint(parent,s.steps+" steps · Euler · normal schedule. More steps take longer and may change details.");
    const advanced=el("details",parent);el("summary",advanced,"Advanced settings");
    field(advanced,"Seed",s.seed,v=>{s.seed=v;changed();},{placeholder:"Random",maxLength:10});
    if(model===xl){
      const controls=row(advanced);
      number(controls,"Sampling steps",s.steps,v=>{s.steps=v;s.quality="Custom";changed();},4,40);
      number(controls,"Guidance",s.cfg,v=>{s.cfg=v;changed();},1,15,.1);
      field(advanced,"Negative prompt",s.negative,v=>{s.negative=v;changed();},{area:true,maxLength:2000});
    }
    field(advanced,"Prompt variations, one per line",s.variations,v=>{s.variations=v;changed();},{area:true,maxLength:1500});
    const label=({generate:"Generate",edit:"Create variation",inpaint:"Replace selection",expand:"Extend image"})[operation];
    const go=button(parent,label+" · "+(masked?doc.width:s.width)+" × "+(masked?doc.height:s.height),
      b=>submit(operation,b),"primary wide");
    go.disabled=!!fixed&&model!==qwenEdit&&operation!=="generate"||modelRow?.state!=="ready"||(operation!=="generate"&&!doc.layers.length);
    if(!masked){
      if(!fixed)hint(parent,large?"Standard sizes plus 1536 × 1024, 1024 × 1536 and larger square presets. Jobs run one at a time.":
        "512–1536 px in steps of 64, up to 1,048,576 pixels. Jobs run one at a time.");
    }
    const timing=masked?null:el("p",parent,"","hint");
    function estimate(){
      if(!timing)return;
      timing.hidden=true;
      const plan=operation==="generate"&&library?.plan(s,s.prompt);
      const routedEdit=operation==="edit"&&library&&!s.manualEdit&&model===flux&&feature("qwen-edit");
      const engine=plan?plan.model:routedEdit?
        assetsModule.routePipeline(meta.models,s.prompt,1,false,"",s.width===1024&&s.height===1024):model;
      const steps=engine===qwenEdit?40:fixedSteps[engine]||(engine===flux?4:s.steps);
      const views=plan?.count||0;
      if(plan||routedEdit){
        go.disabled=!engine||operation==="edit"&&!doc.layers.length;
      }else if(library)go.disabled=!!fixed&&model!==qwenEdit&&operation!=="generate"||modelRow?.state!=="ready"||(operation!=="generate"&&!doc.layers.length);
      if(library){
        const node=parent.querySelector(".residency");
        if(node){node.dataset.model=engine||model;updateResident();}
      }
      const messages=[];
      if(!engine)messages.push("This view count, size or pipeline is unavailable. Check your references and Advanced settings.");
      else if(plan||routedEdit)messages.push((engine===qwenEdit?"Detailed edit · 40 steps":engine===flux?"Fast edit · 4 steps":"Detailed study · 50 steps")+
        (views?" · "+views+(views===1?" view":" views"):""));
      const prior=savedJobs.filter(j=>j.state==="complete"&&j.settings.model===engine&&j.settings.operation===operation&&
        (j.settings.references?.length||0)===views&&j.settings.steps===steps&&j.settings.width===s.width&&j.settings.height===s.height)
        .map(j=>j.finished-j.started).filter(t=>Number.isFinite(t)&&t>0).sort((a,b)=>a-b);
      if(prior.length>=3){
        const mid=Math.floor(prior.length/2),sec=prior.length%2?prior[mid]:(prior[mid-1]+prior[mid])/2;
        messages.push("Recent median "+sec.toFixed(1)+" s per image"+(rate!=null?
          " · $"+(rate*sec/3600).toFixed(5)+" processing equivalent":"")+". A model change can take longer.");
      }else if(engine===qwenEdit)messages.push("Allow several minutes per image. The first run includes model loading.");
      timing.hidden=!messages.length;timing.textContent=messages.join(" · ");
    }
    if(!masked){
      if(library)directions.addEventListener("input",estimate);
      estimate();
    }
    if(operation==="inpaint"&&feature("remove"))button(parent,"Remove object",b=>submit(operation,b,
      "Seamless natural continuation of the surrounding background, matching light and surface, empty space",{remove:true}));
  }
  async function reference(input){
    if(!input.layers.length)throw new Error("Open an image first.");
    const active=input.layers.filter(l=>!l.hidden);
    const l=active[0],source=doc.assets.find(a=>a.src===l?.src);
    const exact=active.length===1&&l.type==="image"&&!l.x&&!l.y&&!l.angle&&!l.flipX&&!l.flipY&&
      !l.mask&&!l.shadow&&l.opacity===1&&l.blend==="source-over"&&!Object.keys(l.adjust||{}).length&&
      l.w===input.width&&l.h===input.height&&source?.width===l.w&&source.height===l.h;
    return exact?l.src:(await storeCanvas(await render(input,image))).src;
  }
  async function submit(operation,b,prompt,options={}){
    if(busy)return;
    if(preview||decoding)throw new Error("Wait for an editable image to open.");
    const intent=activation;
    if(maskWrite)await maskWrite;
    if(intent!==activation)throw new Error("The reference changed. Review it before submitting.");
    const project=doc, input=sheet(), s=copy(doc.settings),masked=["inpaint","expand"].includes(operation);
    if(operation==="generate"&&library&&!options.assetModel)options={...options,...library.settings(s,prompt||s.prompt)};
    const {assetModel,assetCount,assetViews,...payload}=options;
    const autoEdit=operation==="edit"&&library&&!s.manualEdit&&s.model===flux&&feature("qwen-edit");
    const model=masked?xl:autoEdit?assetsModule.routePipeline(meta.models,prompt||s.prompt,1,false,"",s.width===1024&&s.height===1024):assetModel||s.model;
    if(autoEdit&&!model)throw new Error("Choose a compatible editing model.");
    if(assetCount){s.width=s.height=1024;s.variations="";s.seed="";}
    const w=masked?doc.width:s.width,h=masked?doc.height:s.height;
    if(!["enhance","segment"].includes(operation)){
      if(!(prompt||s.prompt).trim())throw new Error("Write a prompt first.");
      const extended=feature("large")&&model===flux&&operation==="generate"&&
        ["1536x1536","1536x1024","1024x1536","2048x2048"].includes(w+"x"+h);
      if(!extended&&(!Number.isInteger(w)||!Number.isInteger(h)||w%64||h%64||Math.max(w,h)>1536||Math.min(w,h)<512||w*h>1024**2))
        throw new Error("Choose dimensions aligned to 64 pixels within the model limits.");
      if(s.seed!==""&&(!/^\d+$/.test(s.seed)||Number(s.seed)>4294967295))throw new Error("Enter a seed from 0 to 4294967295.");
    }
    if(masked&&!doc.mask)throw new Error("Select the region to change first.");
    busy=true;b.disabled=true;
    try{
      notify("Preparing "+operation+"…");
      await save();
      if(project!==doc)throw new Error("Project changed. Check the active image.");
      const request={project:project.id,operation,...payload,...(assetModel?{revision:project.version}:{})};
      if(operation!=="generate"&&!request.source){
        request.source=await reference(input);
      }
      if(masked)request.mask=input.mask;
      if(!["enhance","segment"].includes(operation)){
        Object.assign(request,{model,width:w,height:h,steps:model===qwenEdit?40:fixedSteps[model]||(model===xl?s.steps:4)});
        if(model===xl)Object.assign(request,{cfg:s.cfg,negative:s.negative,strength:masked?1:s.strength});
      }
      const variants=s.variations.split("\n").map(v=>v.trim()).filter(Boolean);
      const n=["enhance","segment"].includes(operation)||masked?1:assetCount||Math.max(s.count,variants.length);
      if(n>8)throw new Error("Choose up to eight variations.");
      const seed=s.seed===""?crypto.getRandomValues(new Uint32Array(1))[0]:Number(s.seed);
      for(let i=0;i<n;i++){
        if(project!==doc)break;
        const settings=["enhance","segment"].includes(operation)?{}:{prompt:[prompt||s.prompt,variants[i%variants.length]].filter(Boolean).join(" "),seed:(seed+i)>>>0};
        if(assetViews){
          settings.target={...request.target,view:assetViews[i]};
          settings.prompt+=" Camera or styling direction: "+assetViews[i]+".";
        }
        try{await post("jobs",{...request,...settings,id:uid()});}
        catch(error){
          if(i)throw new Error(i+" of "+n+" queued. "+error.message);
          throw error;
        }
      }
      notify(n+" queued · keep editing");await poll();
    }finally{busy=false;b.disabled=false;}
  }
  function applyResult(a){return activate(a,"Layers");}
  async function useSelection(a){
    if(doc.width!==a.width||doc.height!==a.height)throw new Error("Reopen the source at its original dimensions first.");
    const stamp=epoch,foreground=await image(a.src);
    if(stamp!==epoch)return;
    const src=await reference(sheet());
    if(stamp!==epoch)return;
    if(a.source!==src)throw new Error("Return to the matching foreground source before refining.");
    const c=canvas(a.width,a.height),ctx=c.getContext("2d");
    ctx.fillRect(0,0,c.width,c.height);ctx.globalCompositeOperation="destination-out";ctx.drawImage(foreground,0,0);
    mask=c;await saveMask();panel("Background");
  }
  function jobPanel(parent){
    if(!savedJobs.length)hint(parent,"No images queued for this project.");
    if(preview){
      hint(parent,pixels(preview.width,preview.height));
      const inspect=row(parent);
      for(const level of [1,2,4])button(inspect,level*100+"%",()=>{fit=false;zoom=level;draw();});
      button(parent,"Download full PNG",()=>download(url(preview.src),preview.name+".png"));
      button(parent,"End preview",()=>{endPreview();panel(tool);});
    }
    for(const job of savedJobs.slice().reverse()){
      const s=job.settings, r=el("div",parent,undefined,"job");
      el("strong",r,jobName(s,modelName)+" · "+job.state);
      const seconds=job.finished?job.finished-job.started:null;
      if(Number.isFinite(seconds))hint(r,seconds.toFixed(1)+" s"+(rate!=null?" · $"+(rate*seconds/3600).toFixed(5)+" processing equivalent":""));
      hint(r,job.error||s.prompt||s.operation);
      if(job.warning)hint(r,job.warning);
      if(["enhancing","selecting subject"].includes(job.state)&&Number.isInteger(job.inference_percent))
        hint(r,job.inference_percent===100?"Encoding output…":"Neural inference · "+job.inference_percent+"%");
      if(job.output)hint(r,pixels(job.output.width,job.output.height));
      if(job.output){
        const a=doc.assets.find(a=>a.job===job.id);
        const thumb=el("img",r);thumb.src=url(job.output.src,true);thumb.alt=s.operation+" preview";thumb.loading="lazy";
        if(a){
          const actions=row(r);
          if(s.operation==="segment"){
            button(actions,"Refine selection",()=>useSelection(a));
            button(actions,"Use cutout",()=>applyResult(a));
          }
          else if(!master(a))button(actions,"Use result",()=>applyResult(a));
          else button(actions,"Full PNG",()=>download(url(a.src),a.name+".png"));
          button(actions,"Compare",()=>activate(a,"Queue","Split",a.source||byId(assetId)?.src));
          button(actions,"Discard",()=>removeAsset(a));
        }
      } else if(["cancelled","failed"].includes(job.state)){
        button(r,"Retry",async()=>{await post("jobs",{...s,id:uid()});await poll();});
      }else button(r,"Cancel",async()=>{await post("cancel",{id:job.id});await poll();});
    }
  }
  let polling=false;
  async function poll(){
    if(polling)return;
    polling=true;
    try{
      const at=doc;
      const data=await get("queue");
      if(at!==doc)return;
      resident=data.resident;
      if(data.warning)notify(data.warning,true);
      savedJobs=data.jobs.filter(j=>j.settings.project===doc.id);
      updateResident();
      const active=savedJobs.filter(j=>!["complete","cancelled","failed"].includes(j.state));
      queueBtn.textContent="Queue"+(active.length?" · "+active.length:"");
      const stamp=JSON.stringify(savedJobs.map(j=>[j.id,j.state,j.inference_percent]));
      for(const j of savedJobs){
        if(!j.output||(doc.seen||[]).includes(j.id)||doc.assets.some(a=>a.job===j.id))continue;
        if(doc.assets.length>=256)throw new Error("Project full. Make room for the completed images.");
        const s=j.settings,a={...j.output,assetId:j.id,job:j.id,name:jobName(s,modelName)+" "+(doc.assets.length+1),
          settings:s,seconds:j.finished-j.started,parent:s.source,source:s.source,mask:s.mask,created:j.finished*1000};
        doc.seen=[...(doc.seen||[]).slice(-127),j.id];doc.assets.push(a);
        if(!doc.layers.length&&!preview&&!drag)await activate(a);
        else {changed();film();if(tool==="Assets")panel(tool);}
        if(tool==="Coresome Assets"&&s.target&&!["TEXTAREA","INPUT","SELECT"].includes(root.activeElement?.tagName))library?.refresh();
        notify("Image ready · open Queue to review");
      }
      if(stamp!==queueStamp){
        queueStamp=stamp;
        if(tool==="Queue")panel(tool);
        if(active.length)notify(jobName(active[0].settings,modelName)+" · "+
            active[0].state+(active[0].inference_percent!=null?" · inference "+active[0].inference_percent+"%":"")+" · "+active.length+" remaining");
        else if(savedJobs.at(-1)?.error)notify(savedJobs.at(-1).error,true);
      }
    }finally{polling=false;}
  }
  function masks(p){
    hint(p,"Paint over the area to remove or replace. Pink pixels will change.");
    pick(p,"Brush",brush,["Paint","Erase","Rectangle"],v=>brush=v);
    slider(p,"Size",brushSize,1,400,v=>brushSize=v,true);
    slider(p,"Hardness",100-softness,0,100,v=>softness=100-v,true);
    slider(p,"Opacity",opacity,1,100,v=>opacity=v,true);
    const buttons=row(p);
    for(const kind of ["Invert","Grow","Shrink","Feather","Clear"]){
      button(buttons,kind,async()=>{
        if(kind==="Clear")mask=canvas(doc.width,doc.height);else refine(mask,kind,radius);
        await saveMask();
      });
    }
    number(p,"Refine radius",radius,v=>radius=Math.round(v),1,16);
    button(p,"Apply as layer cutout",async()=>{
      const l=current();if(!l||l.locked)throw new Error("Select an unlocked layer.");
      const w=clamp(Math.round(l.w),16,4096),h=clamp(Math.round(l.h),16,4096);
      const local=canvas(w,h),ctx=local.getContext("2d");
      ctx.scale(w/l.w,h/l.h);
      ctx.translate(l.w/2,l.h/2);ctx.scale(l.flipX?-1:1,l.flipY?-1:1);
      ctx.rotate(-l.angle*Math.PI/180);ctx.translate(-l.x-l.w/2,-l.y-l.h/2);ctx.drawImage(mask,0,0);
      const stamp=epoch,a=await storeCanvas(local);if(stamp!==epoch)return;
      edit(()=>l.mask=a.src);panel("Layers");
    },"wide");
  }
  function layerControls(p){
    const insert=row(p);
    button(insert,"Image",()=>{fileAsLayer=true;openFile.click();});
    for(const kind of ["Text","Rectangle","Ellipse"])button(insert,kind,()=>edit(()=>{
      const text=kind==="Text",size=Math.max(4,Math.round(doc.width*.066));
      const l=layer(text?"text":"shape",kind,Math.round(doc.width*(text?.8:.4)),text?size*2:Math.round(doc.height*.28),
        {x:Math.round(doc.width*.1),y:Math.round(doc.height*.1),color:"#ffffff",...(text?
          {text:"Your headline",font:"sans-serif",size,bold:true,align:"left"}:{shape:kind.toLowerCase()})});
      doc.layers.push(l);selected=l.id;
    }));
    for(const l of [...doc.layers].reverse()){
      const line=el("div",p,undefined,"layer"+(l.id===selected?" chosen":""));
      const item=button(line,l.name,()=>{selected=l.id;panel("Layers");film();});
      if(l.src){const thumb=el("img",item);thumb.src=url(l.src,true);thumb.alt="";thumb.loading="lazy";}
      button(line,l.hidden?"Show":"Hide",()=>edit(()=>l.hidden=!l.hidden));
      button(line,l.locked?"Unlock":"Lock",()=>edit(()=>l.locked=!l.locked));
    }
    const l=current();if(!l||l.locked)return;
    const set=(k,v)=>edit(()=>l[k]=v);
    const idx=doc.layers.indexOf(l);
    const actions=row(p);
    for(const [title,by] of [["Raise",1],["Lower",-1]])button(actions,title,()=>edit(()=>{
      doc.layers.splice(idx,1);doc.layers.splice(clamp(idx+by,0,doc.layers.length),0,l);
    }));
    button(actions,"Duplicate",()=>edit(()=>{const n={...copy(l),id:uid(),name:(l.name+" copy").slice(0,120)};
      doc.layers.splice(idx+1,0,n);selected=n.id;}));
    button(actions,"Delete",()=>edit(()=>{doc.layers.splice(idx,1);selected=doc.layers.at(-1)?.id;}));
    if(l.mask)button(p,"Remove cutout mask",()=>set("mask",null));
    if(l.type==="text"){
      field(p,"Text",l.text,v=>set("text",v),{area:true,maxLength:2000});
      const line=row(p);
      pick(line,"Font",l.font,["sans-serif","serif","monospace","system-ui"],v=>set("font",v));
      number(line,"Size",l.size,v=>set("size",v),4,1024);
      const type=row(p);pick(type,"Alignment",l.align,["left","center","right"],v=>set("align",v));
      field(type,"Bold",l.bold,v=>set("bold",v),{type:"checkbox"});
    }
    if(l.color)field(p,"Color",l.color,v=>set("color",v),{type:"color"});
    const info=row(p);field(info,"Layer name",l.name,v=>set("name",v),{maxLength:120});
    field(info,"Move group",l.group,v=>set("group",v),{maxLength:120,placeholder:"Group name"});
    pick(p,"Blend",l.blend,["source-over","multiply","screen","overlay","soft-light","darken","lighten","difference"],v=>set("blend",v));
    slider(p,"Layer opacity",Math.round(l.opacity*100),0,100,v=>set("opacity",v/100));
    slider(p,"Shadow",l.shadow||0,0,100,v=>set("shadow",v));
    const box=row(p);
    for(const [k,title] of [["x","X"],["y","Y"],["w","Width"],["h","Height"]])
      number(box,title,Math.round(l[k]),v=>set(k,v),k==="w"||k==="h"?1:-16384,16384);
    number(p,"Rotation in degrees",l.angle,v=>set("angle",v),-360,360,.1);
    const align=row(p);
    button(align,"Flip X",()=>set("flipX",!l.flipX));button(align,"Flip Y",()=>set("flipY",!l.flipY));
    button(align,"Center",()=>edit(()=>{l.x=(doc.width-l.w)/2;l.y=(doc.height-l.h)/2;}));
    button(align,"Rotate 90°",()=>set("angle",(l.angle+90)%360));
    const edges=row(p);
    for(const [name,key,delta] of [["Left","x",0],["Right","x",doc.width-l.w],["Top","y",0],["Bottom","y",doc.height-l.h]])
      button(edges,name,()=>set(key,delta));
    button(p,"Adjust light and color",()=>panel("Enhance"),"wide");
  }
  function enhancePanel(p){
    const l=current();
    if(feature("enhance")&&feature("photo")&&doc.layers.length){
      const large=Math.max(doc.width,doc.height),square=doc.width===doc.height;
      const limit=Math.min(feature("ultra")?8192:4096,large*8,feature("resolve")?Math.max(4096,large*4):8192);
      el("strong",p,"Neural enlargement");
      hint(p,"Source · "+pixels(doc.width,doc.height));
      if(large<=(feature("resolve")?4096:2048)){
        const modern=feature("resolve");
        const settings={edge:Math.min(limit,large*2),restore:false,intensity:modern?90:45};
        if(modern)settings.profile="preserve";
        const choices=[["2","2×"],["4","4×"],["1","Original size"],
          ["1920","HD"],[square?"2048":"2560","2K"],[square?"4096":"3840","4K"],
          [square?"8192":"7680","8K"]].filter(([k])=>Number(k)<=4?large*Number(k)<=limit:Number(k)>large&&Number(k)<=limit);
        if(modern){
          const modes=[["preserve","Preserve original"],["product","Product photography"],["portrait","Portrait"],
            ["landscape","Landscape"],["detail","Maximum detail"],["restore","Restoration"]];
          pick(p,"Method","preserve",modes,v=>{settings.profile=v;update();});
        }else pick(p,"Method","Preserve",["Preserve","Detail"],v=>{
          settings.intensity=v==="Preserve"?45:100;
          amount.value=settings.intensity;amount.dispatchEvent(new Event("input"));update();
        });
        const amount=slider(p,"Strength",settings.intensity,1,100,v=>{settings.intensity=v;update();},true);
        hint(p,modern?"Resolve uses successive 2× neural passes. Portrait and Restoration reduce noise. Strong settings can emphasize grain. No face replacement.":"Preserve blends in less neural detail. Detail can accentuate grain, skin texture and text edges.");
        const shape=pick(p,"AI scale",large*2<=limit?"2":"custom",[...choices,["custom","Custom long edge"]],v=>{
          custom.parentElement.hidden=v!=="custom";
          settings.edge=v==="custom"?Number(custom.value):Number(v)<=4?large*Number(v):Number(v);
          update();
        });
        const custom=number(p,"Long edge in pixels",settings.edge,v=>{settings.edge=Math.round(v);update();},large,limit);
        custom.parentElement.hidden=shape.value!=="custom";
        if(modern&&large<(square?2048:1920))hint(p,"8K requires at least a 1920 px source for widescreen or 2048 px for square output.");
        if(!modern)field(p,"Reduce mild noise",false,v=>{settings.restore=v;update();},{type:"checkbox"});
        const size=el("strong",p),time=el("p",p,"","hint");
        const go=button(p,"Enhance composition",b=>submit("enhance",b,null,modern&&settings.edge===large?
          {edge:large,restore:true,intensity:settings.intensity}:settings),"primary wide");
        function update(){
          const w=Math.round(doc.width*settings.edge/large),h=Math.round(doc.height*settings.edge/large);
          size.textContent="Output · "+pixels(w,h);
          go.disabled=settings.edge<large||settings.edge>limit||settings.edge===large&&(large>2048||!modern&&!settings.restore);
          const previous=savedJobs.filter(j=>j.state==="complete"&&j.settings.operation==="enhance"&&
            j.settings.profile===settings.profile&&j.settings.edge===settings.edge&&j.settings.restore===settings.restore&&j.settings.intensity===settings.intensity&&
            j.settings.source===current()?.src).map(j=>j.finished-j.started).sort((a,b)=>a-b);
          const seconds=previous[Math.floor(previous.length/2)];
          time.textContent=go.disabled?"Select noise reduction for original size.":settings.edge===large?
            "At original size only the Noise model runs.":settings.edge>4096?
            "Review at full size in Queue. Download the original PNG or save the project. Layers remain at source size.":
            "The original stays in Assets.";
          if(previous.length>=2)time.textContent+=" Recent median "+seconds.toFixed(1)+" s"+
            (rate!=null?" · $"+(rate*seconds/3600).toFixed(5)+" processing equivalent":"")+".";
        }
        update();
        if(doc.width*doc.height<=1024**2&&Math.min(doc.width,doc.height)>=512&&
           !(doc.width%64||doc.height%64)&&Math.max(doc.width,doc.height)<=1536&&
           meta.models.some(m=>m.id===xl&&m.state==="ready")){
          const creative=el("details",p);el("summary",creative,"Creative refinement");
          hint(creative,"SDXL can invent texture, faces or lettering. Review this separate variation before enlarging it.");
          button(creative,"Set up SDXL variation",()=>{
            Object.assign(doc.settings,{model:xl,width:doc.width,height:doc.height,steps:25,strength:.22,
              ratio:"Custom",quality:"Balanced",count:1,variations:"",prompt:"Preserve the composition and lighting. Refine fine surface textures."});
            changed();panel("Edit with AI");
          });
        }
      }else hint(p,"Choose a smaller source within this rental’s enhancement limit.");
    }else if(feature("enhance")){
      const options={factor:2,restore:false};
      pick(p,"AI scale","2",[["1","Original size"],["2","2× Detail"],["4","4× Detail"]],v=>options.factor=Number(v));
      field(p,"Reduce mild noise",false,v=>options.restore=v,{type:"checkbox"});
      button(p,"Enhance composition",b=>submit("enhance",b,null,options),"primary wide");
      hint(p,"Detail accepts up to 1024 px per side. Noise alone accepts 1536 px. Inspect texture before using a result.");
    }
    if(!l||l.locked){hint(p,"Choose an unlocked layer for manual adjustments.");return;}
    el("h3",p,l.name);
    button(p,"Reset adjustments",()=>edit(()=>l.adjust={}));
    const curve=el("details",p);el("summary",curve,"Tone curve");
    const names={curveLow:"Quarter tones",curveMid:"Midtones",curveHigh:"Three-quarter tones"};
    const trace=el("canvas",curve);
    trace.width=260;trace.height=116;trace.style.width="100%";trace.setAttribute("aria-label","Current tone curve");
    function plot(){
      const ctx=trace.getContext("2d");ctx.clearRect(0,0,260,116);
      ctx.strokeStyle="#818da9";ctx.beginPath();ctx.moveTo(6,110);ctx.lineTo(254,6);ctx.stroke();
      ctx.strokeStyle="#4088ff";ctx.lineWidth=2;ctx.beginPath();ctx.moveTo(6,110);
      const points=[0,...Object.keys(names).map(k=>(l.adjust[k]||0)*30/100),0];
      for(let i=0;i<4;i++){
        const x=6+62*i,y=110-26*i;
        ctx.bezierCurveTo(x+62/3,y-26/3-points[i]*104/255,x+124/3,y-52/3-points[i+1]*104/255,x+62,y-26-points[i+1]*104/255);
      }
      ctx.stroke();
    }
    plot();
    for(const k of adjustments){
      const input=slider(names[k]?curve:p,names[k]||k[0].toUpperCase()+k.slice(1),l.adjust[k]||0,k==="noise"?0:-100,100,v=>{
        if(!input.dataset.started){checkpoint();input.dataset.started="yes";}
        l.adjust[k]=v;if(names[k])plot();changed();draw();
      },true);
      input.onchange=()=>delete input.dataset.started;
    }
  }
  function canvasPanel(p){
    const size={width:doc.width,height:doc.height,x:0,y:0};
    const controls=row(p);
    for(const k of ["width","height","x","y"])number(controls,({width:"Canvas width",height:"Canvas height",x:"Crop left",y:"Crop top"})[k],
        size[k],v=>size[k]=Math.round(v),["x","y"].includes(k)?-4096:16,4096);
    function resize(scale){
      edit(()=>{
        const rx=size.width/doc.width,ry=size.height/doc.height;
        for(const l of doc.layers){
          if(scale){l.x*=rx;l.y*=ry;l.w*=rx;l.h*=ry;if(l.type==="text")l.size=clamp(l.size*ry,4,1024);}
          else {l.x-=size.x;l.y-=size.y;}
        }
        doc.width=size.width;doc.height=size.height;doc.mask=null;mask=canvas(doc.width,doc.height);showMask();reset();
      });
    }
    const r=row(p);button(r,"Crop / resize canvas",()=>resize(false));button(r,"Scale all",()=>resize(true));
    hint(p,"Cropping keeps the underlying layers. A canvas change clears the active brush selection.");
    if(feature("expand")){
      el("h3",p,"Generative expansion");
      const pad={Left:0,Right:0,Top:0,Bottom:0},fields=row(p);
      const summary=hint(p,"");
      const update=()=>summary.textContent=(doc.width+pad.Left+pad.Right)+" × "+(doc.height+pad.Top+pad.Bottom)+" px";
      for(const k in pad)number(fields,k,0,n=>{pad[k]=Math.round(n);update();},0,1024,64);
      update();
      button(p,"Prepare extension",async()=>{
        const w=doc.width+pad.Left+pad.Right,h=doc.height+pad.Top+pad.Bottom;
        if(!Object.values(pad).some(Boolean)||w*h>1024**2||w%64||h%64||Math.min(w,h)<512||Math.max(w,h)>1536)
          throw new Error("Use a smaller starting image and a target in 64 px steps, up to 1,048,576 pixels.");
        const m=canvas(w,h),ctx=m.getContext("2d");ctx.fillRect(0,0,w,h);ctx.clearRect(pad.Left,pad.Top,doc.width,doc.height);
        const stamp=epoch,a=await storeCanvas(m);if(stamp!==epoch)return;
        edit(()=>{doc.layers.forEach(l=>{l.x+=pad.Left;l.y+=pad.Top;});doc.width=w;doc.height=h;doc.mask=a.src;
          mask=m;showMask();reset();});panel("Extend");
      });
    }
  }
  function libraryChange(){
    changed();film();panel(tool);position();
  }
  function removeAsset(a){
    const uses=v=>v.original===a.src||v.mask===a.src||v.layers.some(l=>l.src===a.src||l.mask===a.src);
    if(doc.creative?.items.some(i=>i.versions.some(v=>v.media.some(m=>m.src===a.src)))||
        a===activeAsset()||a.assetId===assetId||doc.views[a.assetId]||
        (doc.assets.filter(b=>b.src===a.src).length===1&&(uses(doc)||Object.values(doc.views).some(uses)||
         doc.assets.some(b=>b!==a&&[b.parent,b.source,b.mask].includes(a.src))))){
      throw new Error("This image is active or used in an edit. Keep the original or remove its dependencies first.");
    }
    if(!confirm("Remove “"+a.name+"” from this project? Saved versions stay intact."))return;
    doc.assets=doc.assets.filter(b=>b!==a);selection.delete(a.assetId);stacks.delete(a.assetId);
    libraryChange();
  }
  function describeAsset(a){
    const op=a.settings?.operation;
    return ({generate:"Native",edit:"AI edit",enhance:a.settings?.restore?"Restored":"AI enhanced",
      inpaint:a.settings?.remove?"Object removal":"Inpainted",expand:"Expanded",segment:"Cutout"})[op]||
      (a.parent?"Derived":"Imported");
  }
  async function zip(items){
    if(!items.length)throw new Error("Select at least one image.");
    await save();
    const result=await post("zip",{project:doc.id,version:doc.version,images:items.map(a=>a.src)});
    download(fileDownloadUrl(roots.output+"/"+result.filename,false),result.filename);
  }
  function assetsPanel(p){
    button(p,"Import images",()=>openFile.click(),"primary wide");
    field(p,"Search library",filter,v=>{filter=v;list();},{live:true,placeholder:"Name, model, collection or prompt"});
    const sort=row(p);
    pick(sort,"Order",order,["Newest","Oldest","Collection"],v=>{order=v;list();});
    field(sort,"Favorites",favorites,v=>{favorites=v;list();},{type:"checkbox"});
    const items=el("div",p,undefined,"gallery");
    const actions=row(p);
    const chosen=()=>doc.assets.filter(a=>selection.has(identity(a)));
    const collectionFilter=pick(sort,"Collection filter",filter,[],v=>{filter=v;panel(tool);});
    function collections(){
      const names=[...new Set(doc.assets.map(a=>a.collection).filter(Boolean))].sort();
      collectionFilter.parentElement.hidden=!names.length;
      collectionFilter.replaceChildren(new Option("All collections",""),...names.map(n=>new Option(n,n)));
      collectionFilter.value=names.includes(filter)?filter:"";
    }
    collections();
    const count=hint(p,"");
    const total=()=>count.textContent=doc.assets.length+" images · "+chosen().length+" checked for batch actions";
    total();
    button(actions,"ZIP selected",()=>zip(chosen()));button(actions,"ZIP all",()=>zip(doc.assets));
    button(actions,"Clear checks",()=>{selection.clear();list();total();});
    button(actions,"Remove checked",()=>{
      const rows=chosen();
      if(rows.length!==1)throw new Error("Check one inactive image to remove.");
      removeAsset(rows[0]);
    });
    const details=el("div",p,undefined,"asset");
    function list(){
      items.replaceChildren();
      const matches=doc.assets.filter(a=>(!favorites||a.favorite)&&[a.name,a.settings?.model,a.collection,a.settings?.prompt]
          .join(" ").toLowerCase().includes(filter.toLowerCase()));
      if(order==="Newest")matches.reverse();
      if(order==="Collection")matches.sort((a,b)=>(a.collection||"").localeCompare(b.collection||""));
      for(const a of matches){
        const card=el("div",items,undefined,"tile");
        const b=button(card,"",()=>activate(a));
        b.dataset.asset=identity(a);b.setAttribute("aria-pressed",String(a===activeAsset()));
        const img=el("img",b);img.alt=a.name;img.loading="lazy";img.src=url(a.src,true);
        el("span",b,(a.favorite?"★ ":"")+a.name);b.classList.toggle("on",a===activeAsset());
        const box=el("input",card);box.type="checkbox";box.checked=selection.has(identity(a));
        box.setAttribute("aria-label","Select "+a.name);box.onchange=()=>{if(box.checked)selection.add(identity(a));else selection.delete(identity(a));total();};
      }
      if(!matches.length)hint(items,"No matching images.");
    }
    function show(a){
      details.replaceChildren();if(!a)return;
      field(details,"Image name",a.name,(v,input)=>{
        const layer=doc.layers[0];
        if(!preview&&doc.layers.length===1&&layer.src===a.src&&layer.name===a.name)layer.name=v.trim()||a.name;
        input.value=a.name=v.trim()||a.name;changed();position();
        // Keep the intended click target mounted when a name field loses focus.
        for(const target of [history,items]){
          const tile=target.querySelector("button.on");if(!tile)continue;
          tile.querySelector("img").alt=a.name;tile.title=a.name+" · "+a.width+" × "+a.height;
          if(target===items){
            tile.querySelector("span").textContent=(a.favorite?"★ ":"")+a.name;
            tile.nextElementSibling.setAttribute("aria-label","Select "+a.name);
          }
        }
      },{maxLength:120});
      field(details,"Collection",a.collection,v=>{a.collection=v;changed();collections();},{maxLength:120});
      const parent=doc.assets.find(b=>b!==a&&b.src===(a.source||a.parent));
      hint(details,describeAsset(a)+" · "+pixels(a.width,a.height));
      if(parent)button(details,"Source · "+parent.name,()=>activate(parent));
      if(a.settings){
        hint(details,jobName(a.settings,modelName)+(a.settings.model?" · seed "+a.settings.seed+" · "+a.settings.steps+" steps":"")+
          (Number.isFinite(a.seconds)?" · "+a.seconds.toFixed(1)+" s":""));
        if(a.settings.prompt)hint(details,a.settings.prompt);
      }
      const opts=row(details);
      button(opts,a.favorite?"Unfavorite":"Favorite",()=>{a.favorite=!a.favorite;libraryChange();});
      button(opts,master(a)?"Download full PNG":"Download original",()=>download(url(a.src),a.name+".png"));
      if(master(a)){
        hint(details,"Inspect the master at 1:1. Your source composition stays editable.");
        button(opts,"Inspect",()=>activate(a,"Queue","Split",origin(a)));
        button(opts,"Return to composition",()=>{endPreview();panel(tool);});
        return;
      }
      button(opts,"Open",()=>activate(a,"Layers"));
      button(opts,"As reference",()=>activate(a,"Edit with AI"));
      const prior=byId(previousId);
      if(prior&&prior!==a){
        hint(details,"Add these pixels to "+prior.name+" without replacing its layers.");
        for(const [label,below] of [["As layer",false],["As backdrop",true]]){
          button(details,label,async()=>{
            await activate(prior,"Layers");
            if(assetId===prior.assetId&&!preview)edit(()=>addImage(a,false,below));
          });
        }
        button(details,"Compare with "+prior.name,()=>activate(a,"Assets","Split",prior.src));
      }
      button(opts,"Compare",()=>activate(a,"Assets","Split",origin(a)));
      button(opts,"Duplicate",()=>{
        if(doc.assets.length>=256)throw new Error("This project is full.");
        const twin={...copy(a),assetId:uid(),name:(a.name+" copy").slice(0,120),created:Date.now()};
        const target=sheet();
        if(target.layers.length===1&&target.layers[0].name===a.name)target.layers[0].name=twin.name;
        delete twin.job;doc.assets.push(twin);doc.views[twin.assetId]=target;return activate(twin);
      });
      if(a.settings?.model)button(opts,"Reuse settings",()=>{
        const s=a.settings;Object.assign(doc.settings,{model:s.model,prompt:s.prompt,steps:s.steps,seed:String(s.seed),
          negative:s.negative||"",cfg:s.cfg||7,width:s.width,height:s.height,ratio:"Custom",quality:"Custom",
          strength:s.strength||.65,variations:"",count:1});changed();panel("Generate");
      });
    }
    list();show(activeAsset());
    if(doc.views.composition)button(p,"Open saved canvas",()=>{
      park();restore(doc.views.composition);delete doc.views.composition;doc.activeAsset=assetId=null;
      ({earlier=[],later=[]}=stacks.get("composition")||{});stacks.delete("composition");
      epoch++;preview=null;doc.inspectAsset=null;view="After";comparison=null;
      clearPlane();loadMask();changed();film();draw();panel("Layers");
    });
    const batch=el("details",p);el("summary",batch,"Process selected images");
    const size=number(batch,"Maximum long edge",1024,()=>{},16,4096);
    let cancel=false;
    const run=async kind=>{
      const sources=chosen(),project=doc;
      if(sources.some(master))throw new Error("Use source images for processing. Full-size outputs can be downloaded as a ZIP.");
      if(!sources.length||sources.length>12)throw new Error("Select 1–12 images.");
      cancel=false;
      for(const [index,a] of sources.entries()){
        if(cancel||doc!==project)break;
        notify(kind+" · "+(index+1)+" of "+sources.length);
        if(kind==="AI cutout"){
          await post("jobs",{id:uid(),project:doc.id,operation:"segment",source:a.src});
          continue;
        }
        if(kind==="Enhance"){
          const edge=2*Math.max(a.width,a.height);
          if(edge>(feature("ultra")?8192:4096))throw new Error("Choose a smaller input for 2× enlargement.");
          const target=feature("resolve")?{edge,profile:"preserve",intensity:90}:{factor:2};
          await post("jobs",{id:uid(),project:doc.id,operation:"enhance",...target,restore:false,source:a.src});
          continue;
        }
        const scale=kind==="Resize"?clamp(Number(size.value),16,4096)/Math.max(a.width,a.height):1;
        const w=Math.round(a.width*scale),h=Math.round(a.height*scale);
        if(Math.min(w,h)<16)throw new Error("The new short edge is below 16 pixels.");
        const c=canvas(w,h),ctx=c.getContext("2d");ctx.imageSmoothingQuality="high";
        ctx.drawImage(await image(a.src),0,0,w,h);
        if(kind==="Cutout"){const m=backdrop(c,tolerance);ctx.globalCompositeOperation="destination-out";ctx.drawImage(m,0,0);}
        const result=await storeCanvas(c);
        if(doc!==project)break;
        doc.assets.push({...result,assetId:uid(),name:(kind+" · "+a.name).slice(0,120),created:Date.now(),parent:a.src});
        changed();film();
      }
      notify(cancel?"Batch stopped":"Batch submitted");panel("Assets");
    };
    for(const k of ["Resize","Cutout",...(feature("segment")?["AI cutout"]:[]),...(feature("enhance")?["Enhance"]:[])])button(batch,k,()=>run(k));
    button(batch,"Stop batch",()=>cancel=true);
    button(p,"Browse existing workspace files",async b=>{
      b.disabled=true;
      for(const folder of ["input","output"]){
        const result=await fileRequest("/list?path="+encodeURIComponent(roots[folder]));
        for(const entry of result.entries||[]){
          if(entry.type!=="file"||!/[.](png|jpe?g|webp)$/i.test(entry.name))continue;
          button(p,folder+" / "+entry.name,async()=>{
            const a={...await post("import",{folder,name:entry.name}),name:entry.name.slice(0,120),created:Date.now()};
            identity(a);doc.assets.push(a);await activate(a);
          });
        }
      }
    });
  }
  async function switchProject(next){
    if(busy||maskWrite)throw new Error("Finish the pending operation first.");
    await save();doc=next;selected=doc.layers.at(-1)?.id;selection.clear();comparison=null;view="After";
    earlier=[];later=[];saved=draft=0;title.value=doc.title;queueStamp="";savedJobs=[];assetId=null;
    initialize();clearPlane();await loadMask();if(!doc.version)await save();reset();film();draw();panel("Generate");
    notify(doc.missing?.length?"Missing media · "+doc.missing.length+" files":"Project opened",!!doc.missing?.length);
    await poll();
  }
  async function projectPanel(p){
    const r=row(p);
    button(r,"New project",()=>switchProject(fresh(meta.selected_model_id)));
    button(r,"Save a copy",async()=>{
      await save();
      const next={...copy(doc),id:uid(),version:0,title:(doc.title+" copy").slice(0,120)};
      const result=await post("projects/save",next);
      next.version=result.version;await switchProject(next);panel("Projects");
    });
    button(p,"Save version",async()=>{
      await save();
      const version={...copy(doc),id:uid(),version:0,title:doc.title.slice(0,87)+" · "+new Date().toISOString().slice(0,19).replace("T"," ")+" UTC"};
      await post("projects/save",version);panel("Projects");notify("Saved a separate editable version.");
    });
    hint(p,"Stop keeps your encrypted workspace on this host. Terminate permanently removes its projects and media. Download your files first.");
    if(feature("portable")){
      button(p,"Export editable project",async()=>{await save();downloadFile(await signedProject(doc));});
      field(p,"Import signed project",null,async(_,input)=>{
        const file=input.files[0];if(!file)return;
        const head=new TextDecoder().decode(await file.slice(0,72).arrayBuffer());
        if(!/^CORESI01[0-9a-f]{64}$/.test(head)||file.size>513*1024**2)throw new Error("Choose an Image Studio project archive.");
        const uploaded=await uploadFile(file,({uploaded,total})=>notify(uploaded+" of "+total+" bytes"));
        const body={file:uploaded.entry.name,digest:head.slice(8)};
        const inspect=await post("inspect",body,true);
        button(p,"Import "+inspect.title+" · "+inspect.images+" images",async()=>{
          const result=await post("import",{...body,confirm:true},true);
          await switchProject(await get("projects/"+result.id));
        });
      },{type:"file",accept:".csproject"});
    }
    el("h3",p,"Saved here");
    for(const project of (await get("projects")).projects){
      const b=button(p,project.title,async()=>{await save();await switchProject(await get("projects/"+project.id));},"wide");
      b.disabled=project.damaged||project.id===doc.id;
    }
  }
  function downloadFile(filename){
    if(!/^[\p{L}\p{N}][\p{L}\p{N}._ ()-]{0,179}$/u.test(filename))throw new Error("Invalid export filename.");
    download(fileDownloadUrl(roots.output+"/"+filename,false),filename);
  }
  async function signedProject(project){
    const body={id:project.id,version:project.version};
    const plan=await post("prepare",body,true);
    return (await post("export",{...body,digest:plan.digest},true)).filename;
  }
  async function openExport(){
    if(busy||decoding||drag)throw new Error("Wait for the active image to open before exporting.");
    const intent=activation, project=doc;
    await save();
    if(decoding||intent!==activation||project!==doc)throw new Error("The active image changed. Open Export again.");
    if(screen.querySelector("dialog[open]"))return;
    const snapshot=copy(doc), state=draft;
    exportDialog({screen,doc:snapshot,selection,stage:preview?proof:after,base,feature,image,url,post,get,request,
      downloadFile,signed:()=>signedProject(snapshot),el,button,field,pick,hint,slider,notify,
      valid:()=>doc===project&&state===draft&&intent===activation&&doc.version===snapshot.version});
  }
  function panel(name){
    if(tool!==name)inspector.scrollTop=0;
    if(!preview&&view!=="After"&&["Edit with AI","Background","Retouch","Layers","Canvas","Enhance"].includes(name)){
      view="After";comparison=null;draw();
    }
    tool=name;
    for(const b of rail.children)b.setAttribute("aria-pressed",String(b.dataset.tool===tool));
    inspector.replaceChildren();screen.classList.remove("collapsed");requestAnimationFrame(position);
    const heading=el("div",inspector,undefined,"heading");
    el("h2",heading,library&&name==="Assets"?"Gallery":name);button(heading,"×",()=>{screen.classList.add("collapsed");requestAnimationFrame(position);},"icon").setAttribute("aria-label","Collapse inspector");
    const p=el("div",inspector,undefined,"controls");
    if(preview&&!["Queue","Assets","Projects","Coresome Assets"].includes(name)){
      el("strong",p,preview.name);hint(p,"AI master · "+pixels(preview.width,preview.height));
      button(p,"Download full PNG",()=>download(url(preview.src),preview.name+".png"),"primary wide");
      hint(p,"Your layers remain at source resolution. Open the source to edit and create a new master.");
      const parent=doc.assets.find(a=>a.src===preview.source);
      if(parent)button(p,"Open source",()=>activate(parent,name));
      button(p,"Return to composition",()=>{endPreview();panel(name);});
      const levels=row(p);for(const n of [1,2,4])button(levels,n*100+"%",()=>{fit=false;zoom=n;draw();});
      position();return;
    }
    if(name==="Generate")generation(p,"generate");
    if(name==="Edit with AI"){
      if(doc.layers.length){
        const ref=el("canvas",p,undefined,"reference");ref.width=180;ref.height=Math.max(16,Math.round(180*doc.height/doc.width));
        if(!decoding)ref.getContext("2d").drawImage(after,0,0,ref.width,ref.height);
        hint(p,"The current composition is the reference. Nonmatching shapes are center-cropped.");
      }
      button(p,"Choose reference",()=>panel("Assets"));generation(p,"edit");
    }
    if(name==="Retouch"){
      masks(p);
      if(feature("inpaint"))generation(p,"inpaint");
    }
    if(name==="Background"){
      if(feature("segment")){
        button(p,"Remove background",b=>submit("segment",b),"primary wide").disabled=!doc.layers.length;
        hint(p,"Find the main subject with BiRefNet Lite. Review the cutout in Queue. Check wisps, glass and shadows against your new background.");
        const last=doc.assets.findLast(a=>a.settings?.operation==="segment"&&a.source===current()?.src);
        if(last){
          const group=row(p);
          button(group,"Refine last selection",()=>useSelection(last));
          button(group,"Use cutout",()=>applyResult(last));
        }
      }
      hint(p,"For plain backdrops, select colors connected to the corners. Pink marks the area to remove.");
      slider(p,"Color tolerance",tolerance,1,150,v=>tolerance=v);
      button(p,"Select background",async()=>{const stamp=epoch,c=await render(sheet(),image);if(stamp===epoch){mask=backdrop(c,tolerance);await saveMask();}},feature("segment")?"wide":"primary wide");
      masks(p);
      const color=field(p,"Backdrop color","#ffffff",()=>{},{type:"color"});
      button(p,"Add solid backdrop",()=>edit(()=>doc.layers.unshift(layer("shape","Backdrop",doc.width,doc.height,
          {color:color.value,shape:"rectangle"}))));
      button(p,"Choose image backdrop",()=>panel("Assets"));
      button(p,"Generate studio backdrop",()=>{doc.settings.prompt=styles["Luxury campaign"][0];changed();panel("Generate");});
      hint(p,"Choose As backdrop in Assets to keep the foreground pixels.");
    }
    if(name==="Layers")layerControls(p);
    if(name==="Enhance")enhancePanel(p);
    if(name==="Canvas")canvasPanel(p);
    if(name==="Extend")generation(p,"expand");
    if(name==="Coresome Assets")library?.render(p);
    if(name==="Assets")assetsPanel(p);
    if(name==="Projects")action(()=>projectPanel(p));
    if(name==="Queue")jobPanel(p);
    position();
  }
  window.addEventListener("keydown",e=>{
    if(screen.querySelector("dialog[open]"))return;
    const ctrl=e.ctrlKey||e.metaKey;
    if(ctrl&&e.key.toLowerCase()==="s"){e.preventDefault();action(save);return;}
    if(["INPUT","TEXTAREA","SELECT"].includes(root.activeElement?.tagName))return;
    if(!ctrl&&!e.altKey&&!e.shiftKey&&["ArrowRight","ArrowLeft"].includes(e.key)&&doc.assets.length){
      e.preventDefault();
      const seq=[...doc.assets].reverse(),idx=seq.indexOf(activeAsset());
      const a=seq[(idx+(e.key==="ArrowRight"?1:-1)+seq.length)%seq.length];
      action(()=>activate(a));return;
    }
    if(ctrl&&e.key.toLowerCase()==="z"){e.preventDefault();action(()=>e.shiftKey?travel(later,earlier):travel(earlier,later));}
    if(e.code==="Space"&&root.activeElement?.tagName!=="BUTTON"){space=true;e.preventDefault();}
    if(e.key==="0")reset();
    if(e.key==="+"||e.key==="=")magnify(1.25);
    if(e.key==="-")magnify(.8);
    const l=current();
    if(!preview&&!decoding&&l&&!l.locked&&e.key.startsWith("Arrow")){
      e.preventDefault();const step=e.shiftKey?10:1;
      edit(()=>{l.x+=step*((e.key==="ArrowRight")-(e.key==="ArrowLeft"));l.y+=step*((e.key==="ArrowDown")-(e.key==="ArrowUp"));});
    }
  });
  window.addEventListener("keyup",e=>{if(e.code==="Space")space=false;});
  window.addEventListener("blur",()=>space=false);
  window.addEventListener("beforeunload",e=>{if(draft!==saved){e.preventDefault();e.returnValue="";}});
  for(const node of document.querySelectorAll("body>header,body>main"))node.style.display="none";
  document.body.append(host);
  clearPlane();await action(loadMask);film();panel(tool);draw();
  if(!doc.version)await action(save);
  if(doc.missing?.length)notify("Missing media · "+doc.missing.length+" files",true);
  async function billing(){
    try{
      const response=await fetch(base+"/creator-budget",{credentials:"same-origin",cache:"no-store"});
      if(!response.ok)return;
      const data=await response.json();rate=data.instance_hourly_usd;
      if(Number.isFinite(rate)){
        const elapsed=Number.isFinite(data.ready_seconds)?Math.floor(data.ready_seconds/60)+" min · ":"";
        budget.textContent="$"+rate.toFixed(2)+"/h · Ready "+elapsed+"Editing and idle time count";
        budget.title=Number.isFinite(data.ready_estimate_usd)?"Current Ready estimate $"+data.ready_estimate_usd.toFixed(5):"";
      }
    }catch{budget.textContent="Ready time is billed. Check Usage for your rate.";}
  }
  await action(poll);void billing();
  function checkQueue(){
    const pending=savedJobs.some(j=>!["complete","cancelled","failed"].includes(j.state));
    setTimeout(async()=>{if(!document.hidden)await action(poll);checkQueue();},pending?2500:15000);
  }
  checkQueue();
  document.addEventListener("visibilitychange",()=>{if(!document.hidden)action(poll);});
  setInterval(()=>{if(!document.hidden)void billing();},60000);
  return true;
}
