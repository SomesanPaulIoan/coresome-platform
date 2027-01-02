// Project-local, versioned profiles. The workspace resolves every selection again.
const uid=()=>crypto.randomUUID().replaceAll("-","");
const current=a=>a.versions[a.cursor];
const parentOf=(a,i)=>a.versions[i].parent?a.versions.findIndex(v=>v.id===a.versions[i].parent):i-1;
const coverFor=media=>media.find(m=>m.primary)||media.find(m=>m.approved&&m.role==="original")||
  media.find(m=>m.approved&&m.role!=="plan")||media.find(m=>m.approved)||media[0];
const title="Coresome Assets";
const flux="flux2-klein-4b", base="flux2-klein-base-4b", qwen="qwen-image-edit-2511-fp8mixed";
const categories={
  Character:["Face","Adult age","Eyes","Hair","Build","Distinguishing marks","Wardrobe","Accessories"],
  Property:["Floors","Style","Materials","Palette","Windows and doors","Landscaping","Geometry"],
  Interior:["Style","Palette","Materials","Furniture","Lighting","Openings"],
  Vehicle:["Body","Colour","Trim","Wheels","Cabin","Lights"],
  Product:["Shape","Materials","Palette","Brand and lettering","Finish"],
  Environment:["Location","Palette","Lighting","Landmarks","Camera"]
};
const bodyViews=["front","back","left profile","right profile"].map(side=>"Full body · "+side);
const views={
  Character:["Front portrait","Left profile","Right profile","45 degree portrait",...bodyViews,"Smiling","Serious expression","Neutral standing pose","Wardrobe study"],
  Property:["Front facade","Rear facade","Left elevation","Right elevation","Entrance","Garden","Aerial view","Pool","Daylight","Golden hour","Night lighting"],
  Interior:["From the doorway","Opposite corner","Looking toward the windows","Detail","Night lighting"],
  Vehicle:["Front","Rear","Side profile","Three quarter","Interior","Wheel detail","Paint variant"],
  Product:["Front","Side","Three quarter","Macro detail","Campaign lighting","Lifestyle photograph"],
  Environment:["Establishing shot","Reverse angle","Street level","Dawn","Night"]
};
const defaults=["Living room","Kitchen","Dining room","Bedroom","Bathroom","Office","Cinema","Gym","Garage","Hallway","Terrace"];
const legal="I have the rights and consent to use these images. All depicted people are consenting adults or fictional adults.";
const clone=structuredClone;
const swatches={
  Eyes:["Dark brown","Amber","Hazel","Green","Blue","Grey"],
  Hair:["Black","Chestnut","Copper","Blonde","Platinum","Silver"],
  Colour:["Black","Silver","Copper","Crimson","Navy","Ivory"]
};
const subjects={
  Character:"Single editorial portrait of a fictional adult, natural expression, clear face and even lighting",
  Property:"Architectural photograph of the complete building, three-quarter exterior view",
  Interior:"Architectural interior photograph of the room, eye level, wide angle",
  Vehicle:"Full vehicle in a three-quarter view, automotive studio photograph",
  Product:"Clean studio product photograph, the entire object in frame",
  Environment:"Wide establishing photograph of the location"
};
const directions=(kind,v)=>[v.brief||subjects[kind],...Object.entries(v.fields)
  .filter(([,x])=>x.trim()).map(([k,x])=>k+" "+x.trim())].join(". ");

const mentions=prompt=>new Set([...prompt.matchAll(/(?:^|[^\p{L}\p{N}_@])@([\p{L}\p{N}_-]+)/gu)].map(x=>x[1].toLowerCase()));

// The server independently checks the exact placement, task, number of views and dimensions.
export function routePipeline(models,prompt,count,allowBase=false,manual="",square=true){
  if(!Number.isInteger(count)||count<0||count>4)return null;
  const compatible=id=>models.some(m=>m.id===id&&m.state==="ready")&&
    (id===flux||square&&(id===base&&allowBase||id===qwen&&count>0&&count<=3));
  if(manual)return compatible(manual)?manual:null;
  // Three different subjects lost the setting in the matched Edit-2511 trial.
  // Multiple portraits of a single subject sometimes produced a cast or collage.
  const subjects=mentions(prompt).size;
  if(count>1&&(subjects===1||subjects===3)&&compatible(flux))return flux;
  const complex=count>1||/face|identity|profile|pose|hairstyle|hair colou?r|curls|haircut|hair style|outfit|full[- ](?:body|length)|head[- ]to[- ]toe|swim(?:suit|wear)|wardrobe|wearing|dress\b|corp [îi]ntreg|din spate|profil|[țt]inut[ăa]|costum de baie|rochie|perspective|angle|corner|preserve|replace|geometry|identitat|expresie|coafur|unghi|perspectivă|înlocui/i.test(prompt);
  if(complex&&compatible(qwen))return qwen;
  return [flux,base,qwen].find(compatible)??null;
}

export function createLibrary(ui){
  const {el,row,hint,field,pick,button,action,changed,save,post,get,upload,uploadFile,downloadFile,
    notify,activate,activeAsset,feature,url,film,panel,submit,switchProject,document:project,models}=ui;
  let active,room="",mode="",selected=new Set(),chosen=new Set(),ack=false,override="",source,locked=false;
  const items=()=>project().creative?.items||[];
  const undone=new WeakMap();
  const byId=id=>items().find(i=>i.id===id);
  const gallery=src=>project().assets.find(a=>a.src===src);
  function reset(){
    active=source=undefined;room=mode=override="";selected.clear();chosen.clear();ack=false;
  }
  function show(id,tab="",zone=""){
    active=id;room=zone;mode=tab;chosen.clear();panel(title);
  }
  function picture(parent,src,alt,hero=false){
    const img=el("img",parent);img.src=url(src,!hero);img.alt=alt;img.loading="lazy";
    return img;
  }
  function details(parent,name){
    const d=el("details",parent);el("summary",d,name);return d;
  }
  function confirmRights(parent){
    field(parent,legal,ack,v=>ack=v,{type:"checkbox"});
  }
  function checkRights(){if(!ack)throw new Error("Confirm rights and consent first.");}
  function checkName(name){
    if(!/^[\p{L}\p{N}_-]{1,48}$/u.test(name)||items().some(a=>a.name.toLowerCase()===name.toLowerCase()))
      throw new Error("Choose a unique name using letters, numbers, underscores or hyphens.");
  }
  function push(item){
    checkName(item.name);
    if(items().length>=64)throw new Error("This collection holds 64 assets.");
    (project().creative??={schema:1,items:[]}).items.push(item);changed();
  }
  function version(a,label,fn){
    if(a.versions.length>=64)throw new Error("Duplicate this asset to start a new version history.");
    const v=clone(current(a));v.parent=v.id;v.id=uid();v.label=label.slice(0,100);fn(v);
    a.versions.push(v);a.cursor=a.versions.length-1;undone.delete(a);changed();chosen.clear();
  }
  function consentAndProfile(p,kind,brief,fields){
    const d=el("div",details(p,"Define details"),undefined,"ca-stack");
    for(const k of categories[kind]){
      const input=field(d,k,fields[k],x=>fields[k]=x,{maxLength:240,live:true,
        placeholder:({Eyes:"Amber, almond-shaped",Hair:"Black, blunt bob with short bangs","Adult age":"30–35",Floors:"Two above ground"})[k]});
      if(!swatches[k])continue;
      const colours=el("div",d,undefined,"ca-colours");
      const refresh=()=>{
        for(const chip of colours.children)chip.setAttribute("aria-pressed",String(input.value.toLowerCase().split(",")[0].trim()===chip.title.toLowerCase()));
      };
      for(const colour of swatches[k]){
        const chip=button(colours,"",()=>{
          const parts=input.value.split(",").map(x=>x.trim()).filter(Boolean);
          if(swatches[k].some(x=>x.toLowerCase()===parts[0]?.toLowerCase()))parts.shift();
          const value=[colour,...parts].join(", ");
          if(value.length>240)throw new Error("Shorten the description before adding a colour.");
          input.value=fields[k]=value;refresh();
        });
        chip.title=colour;chip.setAttribute("aria-label",k+" · "+colour);
      }
      input.addEventListener("input",refresh);refresh();
    }
    if(kind==="Property")hint(p,"Rooms named in English in your brief become editable suggestions. Review floors and connections. Concept imagery may invent geometry. Plans are not construction documents.");
    if(kind==="Character")hint(p,"Use clear, varied angles. A single portrait may lose identity in new poses. No impersonation or misleading use.");
    return brief;
  }
  function referenceCount(prompt,bindings){
    const tags=mentions(prompt);
    let count=0;
    for(const bind of bindings){
      tags.delete(byId(bind.id)?.name.toLowerCase());
      count+=Math.max(1,bind.refs.length);
    }
    return count+tags.size;
  }
  async function send(b,prompt,bindings,target,count=1,assetViews=null){
    const countRefs=referenceCount(prompt,bindings);
    if(countRefs>4)throw new Error("Choose at most four approved views.");
    if(countRefs)checkRights();
    const character=byId(target?.id)?.kind==="Character";
    const model=countRefs?chooseModel(prompt,countRefs,character):routePipeline(models,prompt,0,feature("creative-base"));
    if(override===qwen&&countRefs>3)throw new Error("Qwen accepts up to three views. Choose Klein for four.");
    if(!model)throw new Error("No compatible model is mounted for this action.");
    await submit("generate",b,prompt,{bindings,rights:ack,target,assetModel:model,assetCount:count,assetViews});
  }
  function chooseModel(prompt,count,character=false){
    if(character&&!override&&count===1&&routePipeline(models,prompt,count,false,qwen))return qwen;
    return routePipeline(models,prompt,count,feature("creative-base"),override);
  }
  function advanced(p,refresh=()=>{}){
    const list=models.filter(m=>m.state==="ready"&&(m.id===flux||m.id===qwen||(m.id===base&&feature("creative-base"))));
    pick(details(p,"Advanced"),"Pipeline",override,[["","Automatic"],...list.map(m=>[m.id,m.name])],v=>{override=v;refresh();});
  }
  function suggestRooms(brief){
    const words=["one","two","three","four","five","six","seven","eight","nine","ten"];
    const rooms=[];
    for(const label of [...defaults,"Pool"]){
      const match=brief.match(new RegExp("\\b(?:(\\d+|"+words.join("|")+") +)?"+label+"s?\\b","i"));
      if(!match)continue;
      const n=Math.min(12,Number(match[1])||words.indexOf(match[1]?.toLowerCase())+1||1);
      for(let j=1;j<=n&&rooms.length<64;j++){
        rooms.push({id:uid(),name:label+(n>1?" "+j:""),floor:"Unassigned",brief:"",fields:{},connects:[]});
      }
    }
    return rooms;
  }
  function draftForm(p,files){
    const doc=project();
    let kind="Character",fields={};
    const name=field(p,"Asset name","",()=>{},{maxLength:48,placeholder:"Mira"});
    pick(p,"Category",kind,Object.keys(categories),v=>{kind=v;fields={};draw();});
    const brief=field(p,"Brief","",()=>{},{area:true,maxLength:1300,placeholder:"Describe the subject, materials or distinctive features…"});
    const options=el("div",p,undefined,"ca-stack");
    function draw(){
      options.replaceChildren();
      if(kind==="Character"){
        if(files)hint(options,"One clear front portrait is enough to start. Approve it before refining the face or creating body views.");
        else hint(options,"Start with four portraits. Approve a face, refine it and build a full-body reference.");
      }
      consentAndProfile(options,kind,brief,fields);
    }
    draw();
    if(files){hint(p,files.length+" reference"+(files.length===1?"":"s")+" · review each before use");confirmRights(p);}
    button(p,files?"Import references":"Generate 4 options",async b=>{
      if(locked)return;
      if(doc!==project())throw new Error("Project changed.");
      const token=name.value.trim(),description=brief.value.trim();
      checkName(token);
      if(!files&&!description&&!Object.values(fields).some(x=>x.trim()))throw new Error("Describe your idea or choose details first.");
      if(files)checkRights();
      const v={id:uid(),label:"Original",brief:description,fields:clone(fields),rooms:[],media:[]};
      const initial=(kind==="Character"?"Single head and shoulders portrait of one fictional adult. Clear face, natural light, no collage. ":"")+directions(kind,v);
      if(!files&&initial.length>2000)throw new Error("Shorten the brief or details to fit 2,000 characters.");
      if(kind==="Property")v.rooms=suggestRooms(description);
      const item={id:uid(),name:token,kind,cursor:0,versions:[v]};
      locked=b.disabled=true;
      try{
        const photos=[];
        for(const file of files||[]){
          notify("Checking reference "+(photos.length+1)+" of "+files.length+"…");
          const a={...await upload(file),assetId:uid(),name:token+" · "+(photos.length+1)};
          if(doc!==project())throw new Error("Project changed.");
          if(v.media.some(m=>m.src===a.src))continue;
          photos.push(a);v.media.push({src:a.src,role:"original",view:"Reference "+photos.length,approved:false,room:""});
        }
        if(doc.assets.length+photos.length>256)throw new Error("Not enough space in this project.");
        push(item);doc.assets.push(...photos);film();source=undefined;show(item.id);
        if(photos.length)await activate(photos[0],title);
        else await send(b,initial,
          [],{id:item.id,version:v.id,room:"",view:"First study"},4);
      }finally{locked=b.disabled=false;}
    },"primary");
  }
  async function exportZip(selection){
    const doc=project();await save();
    if(doc!==project())throw new Error("Project changed.");
    const body={id:doc.id,version:doc.version,format:"coresome-assets",...(selection?{selection}:{})};
    notify("Verifying media…");
    const plan=await post("prepare",body,true);
    notify("Packaging "+plan.files+" images · "+(plan.bytes/1048576).toFixed(1)+" MiB");
    const result=await post("export",{...body,digest:plan.digest},true);
    downloadFile(result.filename);notify("Download started · keep a private copy before Terminate.");
  }
  async function importFiles(files,p){
    if(!files.length)return;
    const doc=project(),f=files[0];
    ack=false;
    if(!/\.zip$/i.test(f.name)){
      if(files.length>16||files.some(x=>!/^image\/(png|jpeg|webp)$/.test(x.type)))throw new Error("Choose up to 16 PNG, JPEG or WebP photos, or one ZIP.");
      source=files;show(null,"photos");return;
    }
    const tail=new TextDecoder().decode(await f.slice(-136).arrayBuffer());
    if(files.length!==1||!/^CORES[AX]01[0-9a-f]{128}$/.test(tail)||f.size>513*1024**2)throw new Error("Choose a Coresome Assets ZIP up to 513 MiB.");
    if(!feature("portable"))throw new Error("Project transfer unavailable.");
    // Keep the user's local name out of the transfer cache. A stable name and
    // modification time let the existing uploader resume after a disconnect.
    const staged=new File([f],"Assets-"+tail.slice(8,72)+".zip",{type:"application/zip",lastModified:f.lastModified});
    const upload=await uploadFile(staged,({uploaded,total})=>notify("Uploading "+Math.floor(uploaded/total*100)+"%"));
    const body={file:upload.entry.name,digest:tail.slice(8,72),format:"coresome-assets"};
    notify("Checking signatures and media…");
    const info=await post("inspect",body,true);
    if(doc!==project()||!p.isConnected)return;
    p.replaceChildren();el("h3",p,info.title);
    if(tail.startsWith("CORESX01"))hint(p,"Coresome sample · All subjects are fictional. Your changes will be private to your account.");
    hint(p,info.images+" images · "+info.profiles.length+" assets");
    for(const item of info.profiles)el("div",p,"@"+item.name+" · "+item.kind+" · "+item.versions+" versions");
    if(info.unavailable.length)hint(p,"Unavailable models here: "+info.unavailable.join(", ")+". Images are preserved.");
    confirmRights(p);
    button(p,"Open restored project",async b=>{
      checkRights();b.disabled=true;
      try{
        await save();
        const restored=await post("import",{...body,confirm:true},true);
        if(doc!==project())return;
        await switchProject(await get("projects/"+restored.id));show();
      }finally{b.disabled=false;}
    },"primary");
    if(info.profiles.length&&items().length)button(p,"Add profiles to this project",async b=>{
      checkRights();b.disabled=true;
      try{
        await save();
        if(doc!==project())throw new Error("Project changed.");
        const result=await post("import",{...body,confirm:true,merge:{id:doc.id,version:doc.version}},true);
        if(doc!==project())return;
        const next=await get("projects/"+result.id);
        if(doc!==project()||doc.version!==result.version-1)throw new Error("Reopen the saved project to see imported profiles.");
        doc.version=next.version;doc.creative=next.creative;show();
        notify("Profiles added · duplicate names have a numeric suffix.");
      }finally{b.disabled=false;}
    });
    button(p,"Cancel",()=>show());notify("Archive verified");
  }
  function home(p){
    const actions=row(p);
    button(actions,"Create with AI",()=>show(null,"new"),"primary");
    const input=el("input",actions);input.hidden=true;input.type="file";input.multiple=true;
    input.accept=".zip,image/png,image/jpeg,image/webp";input.setAttribute("aria-label","Import Coresome Assets");
    input.onchange=()=>{
      const files=[...input.files];input.value="";
      return action(()=>importFiles(files,p));
    };
    button(actions,"Import",()=>input.click());
    const drop=el("div",p,"Drop photos or a Coresome Assets ZIP","ca-drop");
    drop.ondragover=e=>{e.preventDefault();e.stopPropagation();};
    drop.ondrop=e=>{e.preventDefault();e.stopPropagation();action(()=>importFiles([...e.dataTransfer.files],p));};
    if(!items().length){hint(p,"Build a reusable subject or place. Approve its views, then use @name in Generate.");return;}
    const selection=row(p);
    const grid=el("div",p,undefined,"ca-list");
    const draw=()=>{
      selection.replaceChildren();
      if(selected.size){
        button(selection,"Use "+selected.size+" in Generate",()=>{
          const s=project().settings;
          delete s.assetBinding;
          s.prompt=[...selected].map(k=>"@"+byId(k).name).join(" and ")+" ";
          s.model=flux;changed();panel("Generate");
        }).disabled=selected.size>4;
        if(feature("portable"))button(selection,"Export selected",()=>exportZip([...selected]));
      }
    };
    for(const item of items()){
      const card=el("div",grid,undefined,"ca-entry"),v=current(item);
      const b=button(card,"",()=>show(item.id),"ca-open");
      const cover=coverFor(v.media.filter(m=>!m.room))||coverFor(v.media);
      if(cover)picture(b,cover.src,"");else el("span",b,item.name[0],"ca-letter");
      const label=el("span",b);el("strong",label,item.name);
      el("small",label,item.kind+" · v"+(item.cursor+1)+" · "+v.media.filter(m=>m.approved).length+" approved");
      const select=el("input",card);select.type="checkbox";select.setAttribute("aria-label","Select "+item.name);
      select.checked=selected.has(item.id);
      select.onchange=()=>{if(select.checked)selected.add(item.id);else selected.delete(item.id);draw();};
    }
    draw();
    if(feature("portable")){
      const d=details(p,"Export ZIP");
      button(d,"Entire creative project",()=>exportZip());
      button(d,"All profiles",()=>exportZip(items().map(i=>i.id)));
      const cast=items().filter(i=>i.kind==="Character");
      if(cast.length)button(d,"Character collection",()=>exportZip(cast.map(i=>i.id)));
      hint(d,"The full project includes layers, masks and the gallery. Use Export above for renders only.");
    }
  }
  function roomEditor(p,a,v,zone){
    pick(p,"Area",room,[["","Exterior"],...v.rooms.map(r=>[r.id,r.name+" · "+r.floor])],id=>show(a.id,"",id));
    const box=details(p,zone?"Edit room":"Add room");
    if(zone&&!v.media.some(m=>m.room===zone.id&&m.approved&&m.role!=="plan")){
      const style=Object.entries({...v.fields,...zone.fields}).filter(([,x])=>x).map(([k,x])=>k+" "+x);
      hint(p,"Start with a room study. An exterior reference can pull the camera back outside.");
      button(p,"Create room studies",b=>send(b,["Architectural interior photograph from inside the "+zone.name+".",zone.brief,...style].join(" "),
        [],{id:a.id,version:v.id,room:zone.id,view:zone.name+" study"},2));
    }
    const edit=zone?clone(zone):{id:uid(),name:"",floor:"Ground",fields:{},brief:"",connects:[]};
    if(!zone){
      pick(box,"Room type","",["",...defaults],x=>{name.value=edit.name=x;});
      const interiors=items().filter(x=>x.kind==="Interior");
      if(interiors.length)pick(box,"Link interior","",[["","None"],...interiors.map(i=>[i.id,i.name])],x=>{
        const item=byId(x);if(!item)return;
        name.value=edit.name=item.name;description.value=edit.brief=current(item).brief.slice(0,1000);
        edit.interior={id:x,version:current(item).id};
      });
    }
    const name=field(box,"Room name",edit.name,x=>edit.name=x,{live:true,maxLength:72});
    field(box,"Floor",edit.floor,x=>edit.floor=x,{live:true,maxLength:32});
    const description=field(box,"Room description",edit.brief,x=>edit.brief=x,{area:true,live:true,maxLength:1000});
    for(const k of ["Palette","Materials","Furniture","Openings","Camera"])field(box,k,edit.fields[k],x=>edit.fields[k]=x,{live:true,maxLength:240});
    for(const other of v.rooms.filter(r=>r.id!==edit.id))field(box,"Connect to "+other.name,edit.connects.includes(other.id),value=>{
      edit.connects=edit.connects.filter(id=>id!==other.id);if(value)edit.connects.push(other.id);
    },{type:"checkbox"});
    button(box,"Save room",()=>{
      if(!edit.name.trim())throw new Error("Enter a room name.");
      version(a,edit.name,next=>{
        const linked=edit.interior;delete edit.interior;
        if(zone)next.rooms[next.rooms.findIndex(r=>r.id===zone.id)]=edit;
        else{
          if(next.rooms.length>=64)throw new Error("Room limit reached.");
          next.rooms.push(edit);
          if(linked){
            const interior=byId(linked.id).versions.find(x=>x.id===linked.version);
            for(const k of ["Materials","Palette","Furniture","Openings"])edit.fields[k]||=interior.fields[k]||"";
            if(next.media.length+interior.media.length>96)throw new Error("This interior exceeds the property view limit.");
            for(const m of interior.media)next.media.push({...m,room:edit.id});
            edit.brief=(edit.brief+" · "+byId(linked.id).name+" / "+interior.label).slice(0,1000);
          }
        }
        for(const other of next.rooms.filter(r=>r.id!==edit.id)){
          other.connects=other.connects.filter(k=>k!==edit.id);
          if(edit.connects.includes(other.id))other.connects.push(edit.id);
        }
      });show(a.id,"",edit.id);
    });
    if(!zone)hint(box,"Linked interiors are copied at the current version. Room changes stay local.");
    else button(box,"Remove room",()=>{
      if(!confirm("Remove this room from the next version? Earlier versions will keep its views."))return;
      version(a,"Removed "+zone.name,next=>{
        next.rooms=next.rooms.filter(r=>r.id!==zone.id);
        for(const other of next.rooms)other.connects=other.connects.filter(id=>id!==zone.id);
        next.media=next.media.filter(m=>m.room!==zone.id);
      });
      show(a.id);
    });
  }
  function characterGuide(p,a,v,approved){
    const portrait=approved.find(m=>m.primary&&!bodyViews.includes(m.view)&&m.view!=="Full length")||
      approved.find(m=>m.view==="Front portrait")||approved.find(m=>!bodyViews.includes(m.view)&&m.view!=="Full length");
    const front=approved.findLast(m=>m.view===bodyViews[0]||m.view==="Full length");
    const facePanel=details(p,"Face and body");
    facePanel.open=!front;
    const guide=el("div",facePanel,undefined,"ca-stack ca-guide");
    const note=el("p",guide,undefined,"hint");
    const update=()=>{
      const engine=chooseModel("@"+a.name,1,true);
      note.textContent=engine===qwen?"Qwen Image Edit · 40 steps. Only approved views guide the next edit.":"Using "+(models.find(m=>m.id===engine)?.name||"the selected pipeline")+". Review each change before using it.";
    };
    update();
    const use=(b,m,view,direction,angles=null)=>{
      const request={id:a.id,version:v.id,room:"",refs:[m.src]};
      return send(b,"@"+a.name+" "+direction,[request],{id:a.id,version:v.id,room:"",view},angles?.length||1,angles);
    };
    if(portrait){
      if(front)hint(guide,"Using a new face will retire the current body views. You can restore them from version history.");
      const face=field(guide,"Face adjustments","",()=>{},{area:true,maxLength:900,placeholder:"Make her eyes hazel and add subtle freckles."});
      button(guide,"Refine face",b=>{
        if(!face.value.trim())throw new Error("Describe the facial adjustment first.");
        return use(b,portrait,"Front portrait","Edit this single portrait. Keep the same adult person, camera, features and styling except for this change: "+face.value.trim());
      });
    }
    const build=field(guide,front?"Body adjustments":"Build and proportions",v.fields.Build||"",()=>{},
      {area:true,maxLength:900,placeholder:"Tall, athletic build, relaxed shoulders, long legs."});
    button(guide,front?"Refine body":"Create full body",b=>{
      if(front&&!build.value.trim())throw new Error("Describe the change to the body or clothing.");
      return use(b,front||portrait||approved[0],bodyViews[0],
        "Show this same fully dressed adult standing upright facing the camera. One head-to-toe photograph with both shoes visible, relaxed arms, neutral studio backdrop and natural perspective. Preserve the face and distinctive details. "+
        (front?"Change only what is requested. ":"Use simple fitted clothing and flat shoes. ")+build.value.trim());
    },"primary");
    if(front){
      const strip=el("div",guide,undefined,"ca-body");
      const options=[];
      for(const label of bodyViews){
        const m=label===bodyViews[0]?front:approved.findLast(x=>x.view===label);
        const box=el("div",strip);
        if(m){
          options.push([m.src,label.split(" · ")[1]]);
          const b=button(box,"",()=>openImage(m.src),"ca-shot");
          picture(b,m.src,label);
        }
        el("small",box,label.split(" · ")[1]+(m?"":" · missing"));
      }
      button(guide,"Queue back and both sides",b=>use(b,front,"Body study",
        "One full-body photograph of this same adult, head to toe with both shoes visible. Rotate the camera around the standing person. Keep exactly the same build, proportions, face, outfit, background, scale and camera height. No collage or additional people.",bodyViews.slice(1)));
      hint(guide,"Approve each angle separately. Full-length scenes use the closest approved angle. Check the face and proportions in every result.");
      const outfitPanel=details(p,"Try an outfit");
      outfitPanel.open=true;
      const wardrobe=el("div",outfitPanel,undefined,"ca-stack ca-guide");
      const angle=pick(wardrobe,"Body reference",front.src,options,()=>{});
      const outfit=field(wardrobe,"Outfit","",()=>{},{area:true,maxLength:900,placeholder:"An ivory blazer, high-waisted navy trousers and loafers."});
      button(wardrobe,"Try on outfit",b=>{
        if(!outfit.value.trim())throw new Error("Describe the outfit first.");
        const m=approved.find(x=>x.src===angle.value);
        if(!m)throw new Error("Choose an approved body view.");
        return use(b,m,"Wardrobe study","Change only this adult person's clothing to "+outfit.value.trim()+
          ". Preserve the same facial features, hair, body shape, height, shoulder and hip widths, waistline and limb lengths. Fit the clothing to the existing body. Keep the same pose, framing, light and background. One head-to-toe photograph.");
      },"primary");
      hint(wardrobe,"Each outfit starts from your approved body view. The original stays in your profile.");
    }else hint(guide,"Approve the front view to unlock the back and both profiles.");
    return update;
  }
  function detail(p,a){
    const v=current(a),zone=v.rooms.find(r=>r.id===room);
    if(!zone)room="";
    const head=row(p);el("h3",head,"@"+a.name);hint(head,a.kind+" · v"+(a.cursor+1));
    if(a.kind==="Property"){
      roomEditor(p,a,v,zone);
      hint(p,"Concept imagery only. Verify room relationships, dimensions and openings independently.");
    }
    const media=v.media.filter(m=>m.room===room);
    const approved=media.filter(m=>m.approved);
    const cover=coverFor(media);
    if(cover){
      const hero=button(p,"",()=>openImage(cover.src),"ca-hero");
      picture(hero,cover.src,cover.view,true);el("span",hero,cover.primary?"Primary · "+cover.view:cover.approved?"Approved · "+cover.view:"For review");
    }
    if(a.kind==="Character"&&approved.length<2)hint(p,"For better consistency, review a second angle. A single portrait cannot guarantee identity.");
    const pending=project().assets.filter(img=>img.settings?.target?.id===a.id&&
      img.settings.target.room===room&&!media.some(m=>m.src===img.src));
    if(pending.length){
      el("h3",p,"Review studies");
      hint(p,"Only images you approve can guide future generations.");
      const list=el("div",p,undefined,"ca-grid");
      for(const img of pending.slice().reverse()){
        const wrap=el("div",list),b=button(wrap,"",()=>openImage(img.src),"ca-shot");
        picture(b,img.src,img.settings.target.view);
        const view=img.settings.target.view;
        const face=a.kind==="Character"&&view==="Front portrait";
        const body=a.kind==="Character"&&bodyViews.includes(view);
        button(wrap,face?"Use as face":body?"Approve "+view.split(" · ")[1]:"Approve",
          ()=>attach(a,img,"proposal",view,true,face),"wide");
      }
    }
    let updateGuide;
    if(a.kind==="Character"&&approved.length){
      if(!ack)confirmRights(p);
      updateGuide=characterGuide(p,a,v,approved);
    }
    const ref=details(p,"References · "+approved.length+" approved");
    ref.open=!!media.length&&!approved.length;
    for(const m of media){
      const wrap=el("div",ref,undefined,"ca-entry"),b=button(wrap,"",()=>openImage(m.src),"ca-open");
      picture(b,m.src,"");const label=el("span",b);el("strong",label,m.view);el("small",label,m.role+(m.primary?" · primary":""));
      button(wrap,m.approved?"Retire":"Approve",()=>{
        version(a,m.approved?"Retire view":"Approve view",x=>{
          const entry=x.media.find(t=>t.src===m.src&&t.room===room);
          entry.approved=!m.approved;
          delete entry.primary;
        });
        show(a.id,"",room);
      });
      if(m.approved)field(ref,"Use "+m.view,chosen.has(m.src),yes=>{if(yes)chosen.add(m.src);else chosen.delete(m.src);},{type:"checkbox"});
      if(gallery(m.src)?.quality)hint(ref,gallery(m.src).quality);
      const labelView=details(ref,"Label "+m.view);
      if(m.approved&&m.role!=="plan"){
        button(labelView,m.primary?"Restore automatic choice":"Make primary",()=>{
          version(a,m.primary?"Restore automatic choice":"Primary · "+m.view,x=>{
            for(const view of x.media.filter(t=>t.room===room)){
              delete view.primary;
              if(!m.primary&&view.src===m.src)view.primary=true;
            }
          });
          show(a.id,"",room);
        });
        hint(labelView,"The primary view guides new scenes in this area. Earlier versions keep their references.");
      }
      const text=field(labelView,"View label",m.view,()=>{},{maxLength:120,placeholder:"Left profile or north window"});
      pick(labelView,"Suggested view","",["",...views[zone?"Interior":a.kind]],x=>{if(x)text.value=x;});
      button(labelView,"Save label",()=>{
        const next=text.value.trim();
        if(!next)throw new Error("Name the view first.");
        if(next===m.view)return;
        version(a,"Label "+next,x=>x.media.find(t=>t.src===m.src&&t.room===room).view=next);
        show(a.id,"",room);
      });
    }
    if(zone){
      for(const m of v.media.filter(m=>m.room===""&&m.approved&&m.role==="plan"&&!media.some(x=>x.src===m.src))){
        const box=el("div",ref,undefined,"ca-entry"),guide=button(box,"",()=>openImage(m.src),"ca-open");
        picture(guide,m.src,"Floor plan");
        field(box,"Use property plan · "+m.view,chosen.has(m.src),yes=>{if(yes)chosen.add(m.src);else chosen.delete(m.src);},{type:"checkbox"});
      }
    }
    hint(ref,"Open a view label to choose a primary reference. Otherwise, Automatic prefers approved originals from this area. Plans are opt-in guides.");
    const img=activeAsset();
    if(img&&Math.max(img.width,img.height)<=4096&&!media.some(m=>m.src===img.src)){
      confirmRights(ref);
      button(ref,"Add current image",()=>{checkRights();attach(a,img,img.job?"proposal":"original",img.name,false);});
      if(a.kind==="Property")button(ref,"Add as floor plan",()=>{checkRights();attach(a,img,"plan","Floor plan",false);});
    }
    if(!zone&&!v.media.length&&!pending.length)button(p,"Generate new studies",b=>send(b,directions(a.kind,v),[],{id:a.id,version:v.id,room:"",view:"First study"},4));
    const view=pick(p,"New perspective","",["",...views[zone?"Interior":a.kind]],x=>{
      if(x)prompt.value="Show the same "+(zone?.name||a.kind.toLowerCase())+" from this perspective: "+x+". Preserve distinctive details.";
    });
    const prompt=field(p,"Edit or direct a scene","",()=>{},{area:true,maxLength:1300,placeholder:"Change the lighting or wardrobe. Add another @name to combine assets."});
    if(!ack&&!(a.kind==="Character"&&approved.length))confirmRights(p);
    advanced(p,updateGuide);
    const binding=()=>({id:a.id,version:v.id,room,refs:[...chosen]});
    button(p,"Generate variation",b=>{
      if(!prompt.value.trim())throw new Error("Describe the change or select a view.");
      const text="@"+a.name+" "+prompt.value.trim();
      return send(b,text,[binding()],{id:a.id,version:v.id,room,view:view.value||"Variation"});
    },"primary");
    if(approved.length){
      const sheet=details(p,"Reference sheet");
      const angles=views[zone?"Interior":a.kind];
      const planned=new Set(angles.slice(0,4));
      hint(sheet,"Each image starts from the same approved references. Review each result before adding it to this profile.");
      const update=()=>{run.textContent="Queue "+planned.size+" views";run.disabled=!planned.size||planned.size>8;};
      for(const angle of angles)field(sheet,angle,planned.has(angle),yes=>{
        if(yes)planned.add(angle);else planned.delete(angle);update();
      },{type:"checkbox"});
      if(angles.length>8)hint(sheet,"Choose up to eight views per batch.");
      const run=button(sheet,"Queue views",b=>{
        if(!planned.size||planned.size>8)throw new Error("Choose one to eight views.");
        const instruction="Show @"+a.name+" in a single photograph. Preserve identity and distinctive details. Keep materials, wardrobe and geometry consistent.";
        return send(b,instruction,[binding()],{id:a.id,version:v.id,room,view:"Study"},planned.size,[...planned]);
      });
      update();
    }
    button(p,"Use in Generate",()=>{
      const s=project().settings;s.model=flux;s.prompt="@"+a.name+" ";
      s.assetBinding=binding();changed();panel("Generate");
    });
    const edit=details(p,"Profile and versions");
    const briefing=field(edit,"Core description",v.brief,()=>{},{area:true,maxLength:1600});
    const attrs=clone(v.fields);
    consentAndProfile(edit,a.kind,briefing,attrs);
    const label=field(edit,"Version name","",()=>{},{maxLength:100,placeholder:"Spring collection"});
    button(edit,"Save version",()=>{
      version(a,label.value||"Profile edit",x=>{x.brief=briefing.value;x.fields=attrs;});show(a.id,"",room);
    });
    pick(edit,"Restore version",String(a.cursor),a.versions.map((x,i)=>[String(i),"v"+(i+1)+" · "+x.label]),x=>{
      a.cursor=Number(x);undone.delete(a);changed();show(a.id,"",room);
    });
    const history=row(edit);
    const stack=undone.get(a)||[];
    const redo=stack.at(-1)??a.versions.findLastIndex((_,i)=>parentOf(a,i)===a.cursor);
    for(const [text,cursor] of [["Undo",parentOf(a,a.cursor)],["Redo",redo]]){
      button(history,text,()=>{
        if(text==="Undo")stack.push(a.cursor);else stack.pop();
        undone.set(a,stack);a.cursor=cursor;changed();show(a.id,"",room);
      }).disabled=!a.versions[cursor];
    }
    const copy=field(edit,"Variant name","",()=>{},{placeholder:a.name+"-2",maxLength:48});
    button(edit,"Duplicate",()=>{
      const item={...a,name:copy.value.trim()||a.name+"-2",id:uid(),cursor:0,versions:[{...clone(v),id:uid(),label:"From "+a.name}]};
      delete item.versions[0].parent;
      push(item);show(item.id);
    });
    button(edit,"Remove profile",()=>{
      if(!confirm("Remove this profile and its versions from the project? Gallery images and downloaded copies remain."))return;
      project().creative.items=items().filter(i=>i!==a);selected.delete(a.id);changed();show();
    });
    if(feature("portable"))button(p,"Export "+a.name+" ZIP",()=>exportZip([a.id]));
  }
  async function openImage(src){
    let a=gallery(src);
    if(!a){
      const img=new Image();img.src=url(src);await img.decode();
      a={assetId:uid(),src,width:img.naturalWidth,height:img.naturalHeight,name:"Reference"};
      project().assets.push(a);changed();
    }
    await activate(a,title);
  }
  function attach(a,img,role,view,approved,primary=false){
    version(a,approved?"Approve "+view:"Add view",v=>{
      if(v.media.length>=96)throw new Error("View limit reached.");
      if(primary)for(const m of v.media){
        delete m.primary;
        if(bodyViews.includes(m.view)||m.view==="Full length")m.approved=false;
      }
      if(a.kind==="Character"&&approved&&bodyViews.includes(view)){
        for(const m of v.media){
          if(m.view===view||view===bodyViews[0]&&(bodyViews.includes(m.view)||m.view==="Full length")){
            m.approved=false;delete m.primary;
          }
        }
      }
      v.media.push({src:img.src,view:view.slice(0,120),room,role,approved,...(primary?{primary:true}:{})});
    });
    show(a.id,"",room);
  }
  return {
    reset,
    refresh(){if(active&&byId(active)&&!mode)panel(title);},
    render(p){
      if(active||mode)button(p,"‹ All assets",()=>show());
      if(mode)draftForm(p,mode==="photos"?source:null);
      else if(byId(active))detail(p,byId(active));
      else home(p);
    },
    controls(p,refresh){
      if(!items().length)return;
      const d=details(p,"Use Coresome Assets");
      const s=project().settings;
      d.open=s.prompt.includes("@");
      hint(d,"Mention @name in the prompt. Up to four views with Klein or three with Qwen. Review faces and geometry.");
      const r=row(d);
      for(const a of items())button(r,"@"+a.name,()=>{s.prompt=(s.prompt+" @"+a.name+" ").trimStart();changed();panel("Generate");});
      if(!ack)confirmRights(d);
      advanced(d,refresh);
    },
    plan(s,prompt){
      const tags=mentions(prompt);
      if(!tags.size)return null;
      const bind=s.assetBinding;
      const bindings=bind&&tags.has(byId(bind.id)?.name.toLowerCase())?[bind]:[];
      const count=referenceCount(prompt,bindings);
      const square=s.width===1024&&s.height===1024;
      const model=routePipeline(models,prompt,count,feature("creative-base"),override,square);
      return {bindings,count,square,model};
    },
    settings(s,prompt){
      const plan=this.plan(s,prompt);
      if(!plan)return {};
      checkRights();
      const {bindings,count,square,model}=plan;
      if(!square&&!model)throw new Error("Choose 1024 × 1024 or switch the asset pipeline to Automatic.");
      if(count>4||override===qwen&&count>3)throw new Error("Choose up to four views for Klein or three for Qwen.");
      if(!model)throw new Error("No compatible pipeline available.");
      return {bindings,rights:ack,assetModel:model};
    }
  };
}
