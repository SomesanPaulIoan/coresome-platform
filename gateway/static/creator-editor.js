/* A single project clock for preview, edit decisions, generation and delivery. */
(function () {
  "use strict";
  const $ = id => document.getElementById(id);
  const tracks = {video:"Video", overlay:"Overlay", title:"Titles", caption:"Captions", music:"Music",
    voice:"Narration", effects:"Effects", ambience:"Ambience", audio:"Audio"};
  const sound = key => ["music","voice","effects","ambience","audio"].includes(key);
  const uid = () => crypto.randomUUID();
  const end = c => c.at + c.duration;
  const length = doc => Math.max(0, ...doc.clips.map(end));
  const clone = value => structuredClone(value);
  const clock = seconds => {
    const cs=Math.round(seconds*100);
    return [Math.floor(cs/6000), Math.floor(cs/100)%60, cs%100]
      .map(n=>String(n).padStart(2,"0")).join(":").replace(/:(\d\d)$/,".$1");
  };
  const fileVideo = /\.(mp4|mov|webm)$/i, fileAudio = /\.(wav|mp3|m4a|flac|ogg|aac|opus)$/i;
  const clamp = (n,low,high) => Math.max(low,Math.min(n,high));
  const timeOf = (clip, tick, fps, rate) => (clip.offset || 0)/rate + (tick - clip.at)/fps * (clip.speed ?? 1);
  // Source intervals are in native frames, half open. Never recover a trim
  // from a rounded project duration after an explicit rate change.
  function sourceOut(c, output, clock) {
    return c.sourceEnd ?? Math.min(output.frames,
      (c.offset||0) + c.duration * (c.speed || 1) * output.fps / clock);
  }
  function sampleIndex(c, local, output, clock) {
    const start=c.offset||0;
    if(c.speed===0)return Math.floor(start);
    const last=Math.max(Math.floor(start),Math.ceil(sourceOut(c,output,clock)-1e-8)-1);
    if(local>0 && local===c.duration-1)return last;
    return Math.min(last,Math.floor(start+local*(c.speed??1)*output.fps/clock+1e-8));
  }
  function fitFades(c) {
    c.fadeIn=Math.min(c.fadeIn||0,c.duration);
    c.fadeOut=Math.min(c.fadeOut||0,c.duration-c.fadeIn);
  }
  function cropWindow(path,progress) {
    let t=(path.start??0)+((path.end??1)-(path.start??0))*clamp(progress,0,1);
    t={linear:t,smooth:t*t*(3-2*t),accelerate:t*t,decelerate:t*(2-t)}[path.ease];
    const inset=path.amount/100*({in:t,out:1-t}[path.move]??1);
    return [inset*({right:t,left:1-t}[path.move]??.5),
      inset*({down:t,up:1-t}[path.move]??.5),1-inset];
  }
  function retime(d,c,output,speed,stop=sourceOut(c,output,d.fps)) {
    const oldEnd=end(c), oldLength=c.duration;
    c.sourceEnd=stop;
    c.speed=speed;
    if(!speed)return;
    const span=stop-(c.offset||0);
    c.duration=Math.max(1,Math.round(span*d.fps/output.fps/speed));
    const delta=c.duration-oldLength;
    for(const other of d.clips) {
      // Preserve same-lane gaps and overlaps, and move later cues with the cut.
      // An independent bed spanning the edit retains its authored length.
      if(other.track===c.track ? other.at>c.at : c.track==="video" && other.at>=oldEnd)
        other.at+=delta;
    }
    fitFades(c);
  }
  function mount({ base, caps, shell, post, get, media, node, button, label, option, action, announce, importReference,
    project, save, load, changed, poll, preview, inspect, referencePicker, uploadFile, fileDownloadUrl, fileRequest, roots, isDirty }) {
    const models = caps.models.filter(m => m.cache_ready);
    const assets = new Map(), audioTakes = new Map(), peaks = new Map(), pendingInserts = new Map(), undo = [], redo = [];
    let selected, clipboard, tick = 0, zoom = 64, playing = false, startTime, projectKey, draft,
      continuation, lastMark, currentPane, model, openAsset, queue, currentSearch = "", filter = "";
    const doc = () => project()?.timeline || draft;
    const fps = () => doc().fps;
    const active = () => doc()?.clips.find(c => c.id === selected);
    const max = () => length(doc());
    const inputUrl = name => fileDownloadUrl(roots.input + "/" + name, true);
    const run = (control, fn) => void action(control, fn);
    function make(tag, parent, cls, value) {
      const ele = node(tag, value, cls);
      parent.append(ele);
      return ele;
    }
    function field(parent, title, type = "text", value = "") {
      const el = node(type === "textarea" ? "textarea" : "input");
      if (type !== "textarea") el.type = type;
      el.value = value;
      el.setAttribute("aria-label", title);
      parent.append(label(title, el));
      return el;
    }
    function choices(parent, title, values, value) {
      const el = node("select");
      el.append(...values.map(([k,v]) => option(k, v)));
      if (value != null) el.value = value;
      el.setAttribute("aria-label", title);
      parent.append(label(title, el));
      return el;
    }
    function command(parent, name, fn, cls = "secondary") {
      const control = button(name, fn, cls);
      parent.append(control);
      return control;
    }
    function keyButton(parent, name, shortcut, fn) {
      const el = command(parent, name, fn);
      el.title = name + " · " + shortcut;
      return el;
    }
    document.body.classList.add("cut-room");
    const room = node("div", undefined, "cut");
    shell.prepend(room);
    const bar = make("div", room, "cut-bar");
    const name = field(bar,"Project name","text");
    name.maxLength = 90;
    name.oninput = () => {
      $("creator-project-title").value = name.value;
      $("creator-project-title").dispatchEvent(new Event("input",{bubbles:true}));
    };
    bar.append($("creator-save-state"));
    const undoBtn = keyButton(bar,"Undo","Ctrl / ⌘ Z",() => history(undo,redo));
    const redoBtn = keyButton(bar,"Redo","Ctrl / ⌘ Shift Z",() => history(redo,undo));
    const cost = make("span",bar,"cut-cost","Checking workspace rate…");
    cost.title = "Estimated cost for this READY interval, including editing and idle time. Check Billing for the account ledger.";
    command(bar,"Export MP4",openExport,"primary");
    const nav = make("nav",room,"cut-nav");
    nav.setAttribute("aria-label","Creation tools");
    const desk = make("div",room,"cut-desk");
    const left = make("div",desk,"cut-left");
    const monitor = make("div",desk,"cut-monitor");
    const previewFrame = make("div", monitor, "cut-frame");
    const canvas = make("canvas",previewFrame,"cut-picture");
    canvas.setAttribute("aria-label","Timeline composition");
    const ctx = canvas.getContext("2d",{alpha:false});
    const empty = make("div",previewFrame,"cut-empty");
    make("strong",empty,"","Start with a shot");
    make("span",empty,"","Describe a scene, plan a storyboard or add media.");
    const scrub=field(monitor,"Playhead","range",0);
    scrub.parentElement.classList.add("vs-scrub");
    scrub.min=0;scrub.step=1;scrub.oninput=()=>seek(scrub.valueAsNumber);
    const transport = make("div",monitor,"cut-transport");
    keyButton(transport,"−1 frame","←",()=>seek(tick-1));
    const playBtn = keyButton(transport,"Play","Space",toggle);
    keyButton(transport,"+1 frame","→",()=>seek(tick+1));
    const timecode = make("output",transport,"cut-time");
    command(transport,"Full screen",()=>previewFrame.requestFullscreen?.());
    const safe = command(transport,"Safe area",()=>{
      safe.setAttribute("aria-pressed",String(previewFrame.classList.toggle("guides")));
    });
    safe.setAttribute("aria-pressed","false");
    safe.title = "Toggle the title-safe guide";
    const scale=choices(transport,"Preview scale",[[1,"Fit"],[1.25,"125%"],[1.5,"150%"],[2,"200%"]]);
    scale.onchange=()=>{canvas.style.transform="scale("+scale.value+")";};
    // Transport actions belong to the visible main shot. The inspector
    // deliberately keeps its selection while scrubbing across other edits.
    function monitorClip(){
      const d=doc();
      if(!d||d.tracks.video?.muted)return;
      const now=Math.min(tick,Math.max(0,max()-1));
      let chosen;
      for(const c of d.clips){
        if(c.track!=="video"||c.at>now||now>=end(c)||c.opacity===0)continue;
        if(!chosen||c.at>chosen.at&&(!c.dissolve||now-c.at>=c.dissolve/2)||
           c.at<chosen.at&&chosen.dissolve&&now-chosen.at<chosen.dissolve/2)chosen=c;
      }
      return chosen;
    }
    const shots = make("div",monitor,"cut-shots");
    shots.setAttribute("role","group");
    shots.setAttribute("aria-label","Shot in the preview");
    let shotOrder=[];
    function moveShot(direction) {
      const current=monitorClip();
      const index=shotOrder.findIndex(c=>c.id===current?.id);
      const target=index<0?null:shotOrder[index+direction];
      if(!target)return;
      // Land where the incoming image has at least half the mix.
      select(target.id,true,target.at+Math.ceil((target.dissolve||0)/2));
    }
    const previousShot=command(shots,"‹",()=>moveShot(-1));
    const selectShot=command(shots,"Select shot",()=>{
      const c=monitorClip();
      if(c)select(c.id,true,tick);
    });
    const nextShot=command(shots,"›",()=>moveShot(1));
    for(const [control,label] of [[previousShot,"Previous shot"],[nextShot,"Next shot"]]){
      control.setAttribute("aria-label",label);control.title=label;
    }
    selectShot.classList.add("cut-shown");
    const nextBtn = command(shots,"Continue this shot",()=>{
      const c=monitorClip();next(assets.get(c?.asset),c);
    },"primary");
    const right = make("aside",desk,"cut-inspector");
    const selection = make("div",right,"cut-fields");
    const inspectorButton=command(nav,"Inspector",()=>{
      const open=desk.classList.toggle("show-inspector");
      inspectorButton.setAttribute("aria-pressed",String(open));
      if(open)right.scrollTop=0;
    });
    inspectorButton.classList.add("cut-inspect-toggle");
    const rail = make("section",room,"cut-timeline");
    rail.setAttribute("aria-label","Multitrack timeline");
    // Place dividers outside the scrolling regions so resizing never selects a clip.
    function divider(target, name, key, side, horizontal=false) {
      const grip=make("div",horizontal?desk:monitor,"cut-grip grip-"+side);
      target.id="cut-"+side+"-panel";
      grip.tabIndex=0;
      grip.role="separator";
      grip.setAttribute("aria-label",name);
      grip.setAttribute("aria-controls",target.id);
      grip.setAttribute("aria-orientation",horizontal?"horizontal":"vertical");
      grip.title="Drag or use arrow keys to resize. Double-click to reset.";
      const sign=side==="left"?1:-1;
      const axis=horizontal?"clientY":"clientX";
      const size=()=>horizontal?target.offsetHeight:target.offsetWidth;
      const lower=horizontal?168:side==="left"?236:206;
      const upper=()=>Math.max(lower,Math.floor(horizontal?Math.min(480,room.clientHeight-474):
        Math.min(460,desk.clientWidth*.325)));
      function apply(value) {
        if(value==null)room.style.removeProperty(key);
        else room.style.setProperty(key,Math.max(lower,Math.min(upper(),Math.round(value)))+"px");
        grip.setAttribute("aria-valuemin",String(lower));
        grip.setAttribute("aria-valuemax",String(upper()));
        grip.setAttribute("aria-valuenow",String(size()));
        grip.setAttribute("aria-valuetext",size()+" pixels");
      }
      grip.onpointerdown=e=>{
        if(e.button!==0)return;
        grip.setPointerCapture(e.pointerId);
        const initial=size(),origin=e[axis];
        grip.onpointermove=event=>apply(initial+sign*(event[axis]-origin));
      };
      grip.onlostpointercapture=()=>{grip.onpointermove=null;};
      grip.ondblclick=()=>apply(null);
      grip.onkeydown=e=>{
        if(e.altKey||e.ctrlKey||e.metaKey)return;
        const keys=horizontal?["ArrowUp","ArrowDown"]:["ArrowLeft","ArrowRight"];
        if(keys.includes(e.key))apply(size()+sign*(keys[0]===e.key?-12:12));
        else if(e.key==="Home")apply(lower);
        else if(e.key==="End")apply(upper());
        else if(e.key==="Enter")apply(null);
        else return;
        e.preventDefault();
      };
      const refresh=()=>{
        if(grip.offsetWidth)apply(parseFloat(room.style.getPropertyValue(key))||null);
      };
      window.addEventListener("resize",refresh);
      requestAnimationFrame(refresh);
    }
    divider(left,"Creation panel width","--cut-left","left");
    divider(right,"Inspector width","--cut-right","right");
    divider(rail,"Timeline height","--cut-height","bottom",true);
    function progress(snapshot) {
      const jobs=snapshot.jobs.filter(j=>["generating","preparing","encoding","queued"].includes(j.state));
      const current=jobs.find(j=>j.state!=="queued")||jobs[0];
      const emptyTitle=empty.querySelector("strong"),emptyHint=empty.querySelector("span");
      if(!current) {
        emptyTitle.textContent="Start with a shot";
        emptyHint.textContent="Describe a scene, plan a storyboard or add media.";
        return;
      }
      const task=current.cancel_requested?"Cancelling":current.operation||current.state;
      emptyTitle.textContent=task;
      emptyHint.textContent=current.settings?.title||models.find(m=>m.id===current.settings?.renderer)?.name||"Open Queue for details";
    }
    const tools = make("div",rail,"cut-tools");
    keyButton(tools,"Split","S",split);
    keyButton(tools,"Cut","Ctrl / ⌘ X",()=>{copy();remove(false);});
    keyButton(tools,"Copy","Ctrl / ⌘ C",copy);
    keyButton(tools,"Paste","Ctrl / ⌘ V",paste);
    command(tools,"Duplicate",()=>{if(active()){copy(); paste(end(active()));}});
    keyButton(tools,"Delete","Delete",()=>remove(false));
    command(tools,"Ripple delete",()=>remove(true));
    command(tools,"+ Title",()=>addText("title"));
    command(tools,"+ Caption",()=>addText("caption"));
    const zoomControl = field(tools,"Timeline zoom","range",zoom);
    Object.assign(zoomControl,{min:15,max:200,step:5});
    zoomControl.oninput = () => {
      const position = scroll.scrollLeft/zoom;
      zoom = Number(zoomControl.value);
      drawTracks(); scroll.scrollLeft = position*zoom;
    };
    const scroll = make("div",rail,"cut-scroll");
    scroll.tabIndex = 0;
    scroll.setAttribute("role","region");
    scroll.setAttribute("aria-label","Scrollable timeline");
    const strip = make("div",scroll,"cut-strip");
    const ruler = make("div",strip,"cut-ruler");
    const lanes = make("div",strip,"cut-lanes");
    const playhead = make("div",strip,"cut-head");
    const detail = make("div",room,"cut-detail");
    detail.setAttribute("role","status");
    const generator = make("div",left,"cut-fields");
    const library = make("div",left,"cut-fields");
    const board = make("div",left,"cut-fields");
    const audio = make("div",left,"cut-fields");
    // A manual guide only. The original waveform and every stored edit are unchanged.
    const pulse=make("details",audio,"cut-camera");
    make("summary",pulse,"","Cut to a beat");
    const gridRate=field(pulse,"Beat guide · BPM","number",120);
    Object.assign(gridRate,{min:60,max:180,step:.1});
    const gridVisible=field(pulse,"Show beats on ruler","checkbox");
    const gridStatus=make("small",pulse,"note","Use the waveform to find the first beat. Times snap to the nearest video frame.");
    let gridZero=0;
    function pulseFrames(){
      return gridVisible.checked&&gridRate.value&&gridRate.checkValidity()?fps()*60/gridRate.valueAsNumber:0;
    }
    function updateGuide(){
      if(!doc())return;
      const span=pulseFrames();
      gridStatus.textContent=span?"Downbeat at "+clock(gridZero/fps())+" · Eight bars in 4/4 take "+
        (span*32/fps()).toFixed(2)+" s. Check the waveform against this guide.":
        gridVisible.checked?"Choose a tempo between 60 and 180 BPM.":"Select a downbeat in the waveform or set one at the playhead.";
      drawTracks();
    }
    gridRate.oninput=gridVisible.onchange=updateGuide;
    command(pulse,"Set downbeat at playhead",()=>{gridZero=tick;gridVisible.checked=true;updateGuide();});
    function stepBeat(dir){
      if(!doc())return;
      gridVisible.checked=true;updateGuide();
      const span=pulseFrames();
      if(!span)return;
      const index=dir>0?Math.floor((tick-gridZero+.5)/span)+1:Math.ceil((tick-gridZero-.5)/span)-1;
      seek(gridZero+span*index);
    }
    const beatButtons=make("div",pulse,"cut-actions");
    command(beatButtons,"Previous beat",()=>stepBeat(-1));
    command(beatButtons,"Next beat",()=>stepBeat(1));
    const jobs = make("div",left,"cut-fields");
    const source = make("div",left,"cut-fields");
    const original = $("creator-project");
    board.append(original,$("timeline-panel"));
    jobs.append(shell.querySelector(".creator-queue"));
    source.append(shell.querySelector(".creator-preview"));
    audio.append($("creator-narration"));
    const oldTools = make("div",board,"cut-tools");
    board.prepend(oldTools);
    for (const [title, section] of [["Project & plan","plan"],["Scene","scene"],["Scene export","audio"]]) {
      command(oldTools,title,()=>inspect(section));
    }
    const notices = make("div",room,"cut-notices");
    notices.append($("creator-activity"),$("creator-planning"),$("message"));
    const tabs = new Map();
    const icons={
      Generate:"M10 3l2.4 6.6L19 12l-6.6 2.4L10 21l-2.4-6.6L1 12l6.6-2.4Z M19 2v6 M16 5h6",
      Storyboard:"M3 5h18v15H3z M3 10h18 M4 10l4-5 M11 10l4-5 M18 10l3-4",
      Edit:"M3 6h9 M17 6h4 M3 12h3 M11 12h10 M3 18h10 M18 18h3 M13 4v4 M7 10v4 M14 16v4",
      Enhance:"M3 9V3h6 M15 3h6v6 M21 15v6h-6 M9 21H3v-6 M12 7v10 M7 12h10",
      Audio:"M3 10v4 M7 6v12 M12 3v18 M17 7v10 M21 10v4",
      Media:"M3 4h18v16H3z M3 17l5-5 4 4 4-6 5 6 M8 8h.1",
      Projects:"M2 6a2 2 0 012-2h6l2 3h8a2 2 0 012 2v9a2 2 0 01-2 2H4a2 2 0 01-2-2Z",
      Queue:"M4 5h2 M10 5h10 M4 12h2 M10 12h10 M4 19h2 M10 19h10",
      Source:"M4 4h16v16H4z M10 9l5 3-5 3Z",
    };
    function icon(parent,key) {
      const ns="http://www.w3.org/2000/svg";
      const svg=document.createElementNS(ns,"svg"), path=document.createElementNS(ns,"path");
      svg.setAttribute("viewBox","0 0 24 24");svg.setAttribute("aria-hidden","true");
      path.setAttribute("d",icons[key]);svg.append(path);parent.prepend(svg);
    }
    icon(empty,"Source");
    empty.firstChild.classList.add("vs-symbol");
    const editPanel=make("div",left,"cut-fields");
    const enhance=make("div",left,"cut-fields");
    const paneLabels={Storyboard:"AI Director",Media:"Assets",Edit:"Edit with AI"};
    const titles=["Generate","Storyboard","Edit","Enhance","Audio","Media","Projects","Queue","Source"];
    const mobilePane=choices(nav,"Editing tool",titles.map(k=>[k,paneLabels[k]||k]));
    mobilePane.parentElement.classList.add("cut-mobile-tool");
    mobilePane.onchange=()=>tabs.get(mobilePane.value)[1].click();
    const timelineToggle=command(transport,"Timeline",()=>timeline(!room.classList.contains("editing")));
    function timeline(open){
      room.classList.toggle("editing",open);
      timelineToggle.setAttribute("aria-pressed",String(open));
      if(!open){
        desk.classList.remove("show-inspector");
        inspectorButton.setAttribute("aria-pressed","false");
      }
      requestAnimationFrame(()=>{if(doc())drawTracks();});
    }
    function pane(key) {
      mobilePane.value=key;
      currentPane = key;
      desk.classList.remove("show-inspector");
      inspectorButton.setAttribute("aria-pressed","false");
      for (const [name, [element, tab]] of tabs) {
        element.hidden = name !== key;
        tab.setAttribute("aria-pressed", String(key === name));
      }
      if (key === "Media") void refreshMedia();
      if (key === "Storyboard") inspect("plan");
      if (key === "Edit" || key === "Audio") timeline(true);
      if (key === "Edit") refreshEdit();
      if (key === "Enhance") refreshEnhance();
      left.scrollTop = 0;
    }
    function addTool(title,element,action=()=>pane(title)) {
      const display=paneLabels[title]||title;
      const tab=command(nav,display,action);
      icon(tab,title);
      tabs.set(title,[element,tab]);
      const heading=node("h2",display,"vs-heading");
      element.prepend(heading);
    }
    for (const [title, element] of [["Generate",generator],["Storyboard",board],["Edit",editPanel],["Enhance",enhance],
      ["Audio",audio],["Media",library]]) addTool(title,element);
    command(library,"Workspace files",()=>$("creator-files-toggle").click());
    const recents=make("div",left,"cut-fields");
    const findProject=field(recents,"Search projects","search");
    const recentList=make("div",recents,"cut-grid");
    function recentProjects(){
      recentList.replaceChildren();
      const query=findProject.value.trim().toLowerCase();
      for(const row of queue?.projects||[]){
        if(!row.title.toLowerCase().includes(query))continue;
        const box=make("article",recentList,"cut-asset");
        if(row.thumbnail){
          const img=make("img",box,"");img.loading="lazy";img.alt="";img.src=media(row.thumbnail);
        }
        command(box,row.title,()=>{
          const select=$("creator-project-select");
          select.value=row.id;select.dispatchEvent(new Event("change",{bubbles:true}));
          pane("Storyboard");
        });
        make("small",box,"",[row.archived_at?"Archived":"",row.duration_seconds?clock(row.duration_seconds):"",
          new Date(row.updated_at*1000).toLocaleDateString()].filter(Boolean).join(" · "));
      }
      if(!recentList.children.length)make("small",recentList,"","No matching projects");
    }
    findProject.oninput=recentProjects;
    command(recents,"New project",()=>{$("creator-new-project").click();pane("Storyboard");});
    recents.append(original.querySelector(".project-meta"));
    addTool("Projects",recents,()=>{pane("Projects");recentProjects();findProject.focus();});
    addTool("Queue",jobs);
    addTool("Source",source);
    timeline(false);
    pane("Generate");
    generator.classList.add("cut-generate");
    let formRevision=0;
    generator.addEventListener("input",()=>formRevision++);
    generator.addEventListener("change",()=>formRevision++);
    const type = choices(generator,"Creation",[]);
    const renderMode=choices(generator,"Render mode",[["","Standard"]],"");
    renderMode.parentElement.hidden=true;
    let profilesHD={}, quoteHD=null, quoteIndex=0;
    const selector = choices(generator,"Generation model",[]);
    const handoff = make("section",generator,"cut-handoff");
    const sourceRow = make("div",handoff,"cut-source");
    const frameDialog=make("dialog",room,"cut-frame-preview");
    const largeFrame=make("img",frameDialog);
    const frameLabel=make("p",frameDialog);
    frameLabel.id="cut-frame-label";
    frameDialog.setAttribute("aria-labelledby",frameLabel.id);
    command(frameDialog,"Close preview",()=>frameDialog.close());
    frameDialog.onclose=()=>largeFrame.removeAttribute("src");
    const endpoint = choices(handoff,"Reference frame",[]);
    const refHost = make("div",generator,"cut-ref");
    const ref = referencePicker(refHost,()=>{picked=null;generationType();});
    const fromTimeline = make("div",refHost,"cut-actions");
    command(fromTimeline,"Use playhead",()=>useTimeline("playhead"));
    command(fromTimeline,"Use clip end",()=>useTimeline("last"));
    const resetFrame=command(fromTimeline,"Choose image",()=>{picked=null;generationType();});
    const prompt = field(generator,"Prompt","textarea");
    prompt.maxLength = 1750;
    const motion = choices(generator,"Camera motion",["Continue existing motion","Move forward","Move backward","Move left","Move right",
      "Ascend","Descend","Slowly turn","Static camera","New cinematic angle","Follow the action",
      "Continue walking in the same direction","Gradually slow down","Continue the existing camera rotation",
      "Follow the subject","Move the camera farther away","Let the subjects naturally exit the frame",
      "Continue the previous scene into a new environment","Use only my instructions"].map(v=>[v,v]));
    const directions=[
      ["Dolly in","↗","move closer to the subject on a straight dolly, with natural parallax"],
      ["Dolly out","↙","pull back on a straight dolly, widening the view around the subject"],
      ["Track","⇆","track alongside the subject, matching their pace and maintaining the composition"],
      ["Truck left","⇠","translate left with a level lens, passing nearby objects faster than the distant background"],
      ["Truck right","⇢","translate right with a level lens, passing nearby objects faster than the distant background"],
      ["Reveal","◒","move sideways from behind a foreground object, gradually uncovering the subject in one shot"],
      ["Pan left","←","pan left from a fixed position, keeping the horizon level"],
      ["Pan right","→","pan right from a fixed position, keeping the horizon level"],
      ["Orbit","↻","arc clockwise around the subject, holding the subject in the center while the background shifts"],
      ["Reverse orbit","↺","arc counterclockwise around the subject, holding the subject in the center while the background shifts"],
      ["Tilt up","↑","tilt up from a fixed position, revealing the view overhead"],
      ["Tilt down","↓","tilt down from a fixed position, revealing the ground"],
      ["Crane","⤴","rise in a smooth crane movement, revealing the scene behind the subject"],
      ["Forward","⇡","glide straight forward through the scene at eye level"],
      ["Backward","⇣","track backward in front of the approaching subject, keeping a stable distance"],
      ["Aerial","◩","fly forward high above the landscape, with a level horizon and a gentle downward view"],
      ["Tripod","⊙","hold a locked tripod shot, framing fixed while the scene moves naturally"],
      ["Handheld","≈","follow the subject with subtle handheld sway and a steady horizon"],
      ["Custom","✎",""]
    ];
    const camera=make("details",generator,"cut-camera");
    const cameraHeader=make("summary",camera,"","Camera direction");
    const moves=make("div",camera,"cut-moves");
    moves.setAttribute("role","group");
    moves.setAttribute("aria-label","Camera prompt");
    const pace=choices(camera,"Movement",[
      ["slow","Slow and smooth"],["steady","Steady"],["brisk","Brisk"],
      ["accelerate","Gradually speed up"],["decelerate","Gradually slow down"]
    ]);
    const wording=make("small",camera,"cut-direction");
    wording.setAttribute("aria-live","polite");
    let direction=directions.length-1;
    const movement=()=>{
      const clause=directions[direction][2];
      if(!clause)return "";
      if(directions[direction][0]==="Tripod")return "Camera: "+clause+". ";
      return "Camera: "+clause+", "+({slow:"moving slowly and smoothly",steady:"at a constant speed",
        brisk:"at a brisk pace",accelerate:"starting slowly and gradually accelerating",
        decelerate:"gradually slowing to a gentle stop"})[pace.value]+". ";
    };
    function updateDirection() {
      const current=directions[direction][0];
      cameraHeader.textContent=current==="Custom"?"Camera direction":"Camera · "+current;
      for(const [i,b] of [...moves.children].entries())b.setAttribute("aria-pressed",String(i===direction));
      pace.parentElement.hidden=["Tripod","Custom"].includes(current);
      wording.textContent=movement()||"Describe camera movement in your prompt.";
    }
    directions.forEach(([title,symbol],i)=>{
      const b=command(moves,"",()=>{direction=i;formRevision++;updateDirection();});
      make("span",b,"",symbol).setAttribute("aria-hidden","true");
      make("span",b,"",title);
    });
    pace.onchange=updateDirection;
    updateDirection();
    make("small",camera,"","Included in the prompt. The generated movement may vary.");
    const duration = choices(generator,"Native duration",[]);
    const aspect = choices(generator,"Aspect & native resolution",[]);
    const adaptation = make("section",generator,"cut-adapt");
    adaptation.setAttribute("aria-live","polite");
    const explanation = make("p",adaptation);
    const consent = field(adaptation,"Fit entire frame","checkbox");
    handoff.after(adaptation);
    const advanced = make("details",generator,"cut-fields");
    make("summary",advanced,"","Advanced settings");
    const seed = field(advanced,"Seed (optional)","number");
    const negative = field(advanced,"Avoid","textarea");
    seed.min=0;seed.max=4294967295;
    negative.maxLength = 1600;
    const steps = field(advanced,"Denoising steps","number");
    steps.min=4;steps.max=40;
    const placement = choices(generator,"When complete",[["insert","Insert on main track"],["library","Save as an alternative"]]);
    const presetQuality=choices(generator,"Quality",[["8","Fast"],["","Balanced"],["28","Cinematic"]],"");
    const variants=choices(generator,"Variants",[[1,"One take"]]);
    variants.parentElement.hidden=true;
    const pair=make("div",generator,"cut-pair");
    pair.append(aspect.parentElement,duration.parentElement);
    const outputNote=make("small",generator,"vs-size");
    const qualityRow=make("div",generator,"cut-pair");
    qualityRow.append(presetQuality.parentElement,variants.parentElement);
    advanced.querySelector("summary").after(selector.parentElement);
    advanced.append(placement.parentElement);
    generator.append(advanced);
    presetQuality.onchange=()=>{steps.value=presetQuality.value;};
    const customQuality=option("custom","Custom");
    customQuality.disabled=true;
    presetQuality.append(customQuality);
    steps.oninput=()=>{presetQuality.value=["","8","28"].includes(steps.value)?steps.value:"custom";};
    const genNote = make("small",generator);
    const dock = make("div",generator,"cut-submit");
    const generate = command(dock,"Generate clip",()=>run(generate,async()=>{
      const title=generate.textContent;
      generate.textContent="Submitting…";
      try { await submit(); }
      finally { if(generate.textContent==="Submitting…")generate.textContent=title; }
    }),"primary");
    const qualified = (m,mode) => mode==="next" ? m.image_conditioning && m.continuation && m.reference_frames?.includes("last") :
      mode==="image" ? m.image_conditioning : m.text_to_video;
    const dims = size=>size.join(" × ");
    const nativeSize = job=>job.native_canvas??[job.settings.width ?? job.output.width,job.settings.height ?? job.output.height];
    const visibleSize = job=>[job.output.width,job.output.height];
    const matches = (job,p)=>nativeSize(job).join()===p.native.join() && visibleSize(job).join()===p.output.join();
    const profiles = m=>m.presets.filter(p=>m.native_sizes.some(r=>r.frames.length && r.size.join()===p.native.join()));
    const currentProfile = ()=>model && profiles(model).find(p=>p.id===aspect.value);
    const fitted = (m,job)=>profiles(m).sort((a,b)=>score(job,a)-score(job,b))[0];
    function score(job,p) {
      if(matches(job,p))return -2;
      const [w,h]=visibleSize(job);
      return Math.abs(Math.log((w/h)/(p.output[0]/p.output[1]))) + (p.native.join()===nativeSize(job).join()?0:1);
    }
    function lengths(preferred) {
      const preset = currentProfile();
      const row = model?.native_sizes.find(r=>r.size.join() === preset?.native.join());
      duration.replaceChildren(...(row?.frames||[]).map(n=>option(n, (n/model.fps).toFixed(2) + " s")));
      if (row?.frames.includes(preferred)) duration.value = preferred;
    }
    function chooseModel(preferType, preset, frames, preferredId=selector.value) {
      const actions=[["text","New shot from text"],["motion","Continuous shot"],["image","Animate image"]];
      if(continuation)actions.unshift(["next","Continue this shot"]);
      type.replaceChildren(...actions.filter(([key])=>models.some(m=>qualified(m,key))).map(a=>option(...a)));
      if([...type.options].some(o=>o.value===preferType))type.value=preferType;
      const available=models.filter(m=>qualified(m,type.value)&&profiles(m).length);
      model=available.find(m=>m.id===preferredId)||available[0];
      selector.replaceChildren(...available.map(m=>option(m.id,m.name)));
      if(!model){generate.disabled=true;genNote.textContent="No compatible model is ready. Check the workspace status.";return;}
      selector.value=model.id;
      const valid=profiles(model);
      aspect.replaceChildren(...valid.map(p=>option(p.id,p.id+" · "+dims(p.native))));
      if(type.value==="next")aspect.value=fitted(model,continuation.job).id;
      else if(valid.some(p=>p.id===preset))aspect.value=preset;
      if(model.fixed_steps || presetQuality.value!=="custom")steps.value=model.fixed_steps||presetQuality.value;steps.readOnly=!!model.fixed_steps;
      presetQuality.parentElement.hidden=!!model.fixed_steps;
      lengths(frames);generationType();
    }
    let frameToken=0, frameReady=false, picked=null;
    function frameOf(job,clip,point) {
      const local=point==="playhead"?Math.min(tick,Math.max(0,max()-1))-clip.at:point==="first"?0:clip?clip.duration-1:0;
      if(clip && (local<0||local>=clip.duration))return null;
      const index=clip?sampleIndex(clip,local,job.output,fps()):
        point==="first"?0:job.output.frames-1;
      if(index<0||index>=job.output.frames)return null;
      return {job,clip,point,local,index};
    }
    function showFrame(frame) {
      const token=++frameToken;
      frameReady=false;
      sourceRow.replaceChildren();
      if(!frame){make("small",sourceRow,"","Move the playhead inside this shot and select the frame again.");return;}
      const {job,index}=frame;
      const expand=command(sourceRow,"",()=>{
        frameLabel.textContent=(job.settings.title||"Selected shot")+" · Frame "+(index+1)+" of "+job.output.frames;
        largeFrame.src=image.src;
        largeFrame.alt="Reference frame "+(index+1);
        frameDialog.showModal();
      },"cut-expand-frame");
      expand.title="Preview reference frame";
      expand.setAttribute("aria-label",expand.title);
      expand.disabled=true;
      const image=make("img",expand);
      image.alt="Selected reference frame";
      const info=make("div",sourceRow);
      make("strong",info,"",job.settings.title||"Selected shot");
      const status=make("small",info,"","Extracting frame…");
      status.setAttribute("role","status");
      image.onload=()=>{
        if(frameToken!==token)return;
        frameReady=true;expand.disabled=false;
        status.textContent="Frame "+(index+1)+" · "+visibleSize(job).join("×");
      };
      image.onerror=()=>{
        if(frameToken!==token)return;
        status.textContent="Frame unavailable.";
        command(info,"Retry",()=>showFrame(frame));
      };
      image.src=media("api/creator/media/"+job.id+"/frame-"+index);
    }
    function useTimeline(point) {
      const clip=monitorClip();
      const job=assets.get(clip?.asset);
      if(!job||clip.track!=="video"||!queue?.timeline_reference)return announce("Select a main video clip in an updated workspace first.",true);
      picked=frameOf(job,clone(clip),point);
      ref.set(null);generationType();
    }
    function generationType() {
      const connected=type.value==="next";
      const animate=type.value==="image";
      const replacement=connected&&endpoint.value==="replace";
      const frame=connected&&!replacement?continuation.frame:animate?picked:null;
      if(animate&&frame)refHost.querySelector(".creator-reference").hidden=true;
      else refHost.querySelector(".creator-reference").hidden=false;
      prompt.placeholder=connected?"Describe what happens next…":"Describe the setting, subject, light and motion…";
      handoff.hidden=!connected&&!frame;
      endpoint.parentElement.hidden=!connected;
      refHost.hidden=!animate&&!replacement;
      fromTimeline.hidden=!animate||!queue?.timeline_reference;
      resetFrame.hidden=!picked;
      for(const control of fromTimeline.children)if(control!==resetFrame)control.hidden=!monitorClip()?.asset;
      motion.parentElement.hidden=!connected;
      camera.hidden=connected;
      if(type.value==="motion")camera.open=true;
      placement.parentElement.hidden=connected;
      consent.checked=false;
      if(frame||connected&&!replacement)showFrame(frame);
      else {
        frameToken++;sourceRow.replaceChildren();
        if(replacement)make("strong",sourceRow,"",continuation.job.settings.title||"Selected shot");
      }
      const preset=currentProfile();
      outputNote.textContent="Native "+dims(preset.native)+" · "+model.fps+" fps"+
        (preset.output.join()!==preset.native.join()?" · Crop to "+dims(preset.output):"");
      adaptation.hidden=!frame||matches(frame.job,preset);
      if(!adaptation.hidden){
        const {job}=frame;
        const alternate=models.find(m=>m!==model&&qualified(m,"next")&&profiles(m).some(p=>matches(job,p)));
        const origin=job.native_canvas||job.kind==="video"&&job.settings.width?"Native "+dims(nativeSize(job)):"Imported video";
        explanation.textContent=origin+" · "+dims(visibleSize(job))+" media. "+
          "Fit a copy to "+dims(preset.output)+" with padding if needed. Detail may change. The original stays intact."+
          (alternate?" Select "+alternate.name+" to keep the original size.":"");
      }
      generate.disabled=false;
      generate.textContent=connected?"Generate continuation":type.value==="motion"?"Generate continuous shot":animate?"Animate image":"Generate clip";
      genNote.textContent=(connected?"Inserts after this shot and shifts later video. Motion is guided by the prompt and can drift. ":
        type.value==="motion"?"Camera direction is a suggestion. ":"")+"Uses paid workspace time.";
      const available=animate&&!frame&&Object.keys(profilesHD).length>0;
      renderMode.parentElement.hidden=!available;
      if(!available)renderMode.value="";
      const profile=profilesHD[renderMode.value];
      pair.hidden=qualityRow.hidden=selector.parentElement.hidden=steps.parentElement.hidden=!!profile;
      quoteHD=null;
      const index=++quoteIndex;
      if(profile){
        fromTimeline.hidden=true;
        generate.disabled=true;
        generate.textContent="Generate "+profile.title;
        outputNote.textContent="1920 × 1080 · 15 s · "+profile.native_fps+" fps native → 30 fps interpolated";
        genNote.textContent="Checking the estimated rental cost…";
        quoteClip(profile,index);
      }
    }
    async function quoteClip(profile,index){
      try{
        const response=await fetch(base+"/creator-budget?seconds="+profile.estimated_seconds,{credentials:"same-origin"});
        if(!response.ok)throw new Error();
        const b=await response.json();
        if(index!==quoteIndex)return;
        if(!Number.isFinite(b.estimated_cost_usd)||b.estimated_cost_usd<0)throw new Error();
        const minutes=Math.ceil(profile.estimated_seconds/60);
        const time=minutes<60?minutes+" min":Math.floor(minutes/60)+" h "+minutes%60+" min";
        genNote.textContent="Estimate for one take · "+time+" · $"+b.estimated_cost_usd.toFixed(3)+" of rental time. Billing continues while the workspace is idle.";
        if(Number.isFinite(b.estimated_remaining_seconds)&&b.estimated_remaining_seconds<profile.estimated_seconds){
          genNote.textContent+=" Review the remaining credit before generating.";
          return;
        }
        quoteHD={profile,price:b.estimated_cost_usd};
        generate.disabled=false;
      }catch{
        if(index===quoteIndex)genNote.textContent="Cost unavailable. Reselect the render mode to retry.";
      }
    }
    renderMode.onchange=generationType;
    selector.onchange=()=>chooseModel(type.value,aspect.value,Number(duration.value));
    type.onchange=()=>chooseModel(type.value,aspect.value,Number(duration.value),type.value==="next"?null:selector.value);
    endpoint.onchange=()=>{
      continuation.frame=endpoint.value==="replace"?null:frameOf(continuation.job,continuation.clip,endpoint.value);
      generationType();
    };
    aspect.onchange=()=>{lengths(Number(duration.value));generationType();};
    chooseModel();
    function focusNext() {
      pane("Generate");
      prompt.focus({preventScroll:true});
      // Move only the tools panel and keep the frame and fitting choice
      // in view wherever possible. Never scroll the page or the timeline.
      const top=left.getBoundingClientRect().top;
      const hidden=prompt.getBoundingClientRect().bottom+6-dock.getBoundingClientRect().top;
      left.scrollTop=Math.max(0,Math.min(hidden,prompt.getBoundingClientRect().top-top-22));
    }
    function next(job,anchor,background=false) {
      if(!job?.output)return;
      if(anchor&&anchor.track!=="video")return announce("Move this clip to the main video track to continue its trimmed shot.",true);
      if(type.value==="next" && continuation?.job.id===job.id && JSON.stringify(continuation.clip)===JSON.stringify(anchor?.track==="video"?anchor:null)){
        if(!background)focusNext();
        return;
      }
      if(!queue?.timeline_reference)return announce("This workspace needs the updated frame tools. Save your project before a scheduled workspace update.",true);
      const clip=anchor?.track==="video"?clone(anchor):null;
      const eligible=models.filter(m=>qualified(m,"next")&&profiles(m).length);
      const rank=m=>score(job,fitted(m,job))+(m.fps===job.output.fps?0:.1);
      const candidate=eligible.sort((a,b)=>rank(a)-rank(b))[0];
      if(!candidate)return announce("No image-conditioned model is ready here. Keep this clip and retry after model preparation.",true);
      continuation={job,clip,frame:frameOf(job,clip,"last")};
      endpoint.replaceChildren(option("last","Last visible frame"),option("first","First visible frame"),
        ...(clip?[option("playhead","Frame at playhead")]:[]),option("replace","Use an image"));
      ref.set(null);motion.selectedIndex=0;
      chooseModel("next",null,job.settings.length,candidate.id);
      prompt.value="";seed.value="";negative.value=job.settings.negative_prompt||"";
      if(!background)focusNext();
      else if(currentPane==="Generate")left.scrollTop=0;
    }
    async function submit() {
      if(!prompt.value.trim()||!model)throw new Error("Describe the shot to generate.");
      if(ref.busy())throw new Error("Wait for the reference image to finish uploading.");
      const connected=type.value==="next";
      const frame=connected?continuation.frame:type.value==="image"?picked:null;
      const settings={renderer:model.id,prompt:prompt.value.trim(),aspect:aspect.value,length:Number(duration.value),
        negative_prompt:negative.value,place:connected?"insert":placement.value,framing:"contain",
        after:connected?continuation.clip?.id||null:active()?.track==="video"?selected:null};
      if(!connected){
        const note=movement();
        if(note)settings.title=settings.prompt.slice(0,70);
        settings.prompt=(type.value==="motion"?"Single unbroken shot. ":"")+note+settings.prompt;
      }
      if(connected||type.value==="image"){
        settings.conditioning_required=true;
        if(!qualified(model,type.value))throw new Error("Select an image-conditioned model first.");
        if(frame){
          if(!frameReady)throw new Error("Wait for the frame preview or retry extraction.");
          if(!adaptation.hidden&&!consent.checked){
            consent.focus();throw new Error("Confirm Fit entire frame to use this resolution.");
          }
          settings.continue_from=frame.job.id;
          settings.endpoint=frame.point==="first"?"first":"last";
          settings.handoff={point:connected?frame.point:"playhead",index:frame.index,local:frame.local,convert:consent.checked};
          if(!connected)settings.after=frame.clip.id;
        }else{
          if(connected&&endpoint.value!=="replace"||!ref.get()?.id)throw new Error("Choose a visible frame or reference image first.");
          settings.reference=ref.get().id;settings.fit=ref.fit();
        }
        if(connected){
          settings.title=settings.prompt.slice(0,70);
          const move=motion.value;
          const keep=move.includes("new environment")?"Preserve the subject, clothing and movement through the transition.":
            "Preserve identity, clothing, scene geometry, horizon, lighting and color.";
          // An explicit change in pace or direction must not compete with an implicit speed lock.
          const prefix=motion.selectedIndex&&move!=="Use only my instructions"?move+". ":"";
          settings.prompt=prefix+(move==="Use only my instructions"?"":keep+" ")+settings.prompt;
        }
      }
      const hd=profilesHD[renderMode.value];
      if(hd){
        if(!settings.reference||quoteHD?.profile!==hd)throw new Error("Choose an image and review the current rental estimate.");
        if(!window.confirm("Start one 15-second "+hd.title+" take for about $"+quoteHD.price.toFixed(3)+" of rental time?"))return;
        delete settings.renderer;delete settings.aspect;delete settings.length;
        delete settings.conditioning_required;delete settings.framing;
        Object.assign(settings,{clip_mode:hd.id,revision:hd.revision,estimated_seconds:hd.estimated_seconds});
      }else if(Number(variants.value)>1){
        settings.variants=Number(variants.value);
        if(!window.confirm("Queue "+settings.variants+" takes using paid workspace time? Additional takes will stay in Assets."))return;
      }
      if(seed.value)settings.seed=Number(seed.value);
      if(!hd&&steps.value)settings.steps=Number(steps.value);
      if(settings.place==="insert"&&!project().timeline&&doc().clips.length){project().timeline=clone(doc());changed();}
      const submitted=connected?{source:continuation,revision:formRevision}:null;
      await save();
      if(hd&&quoteHD?.profile!==hd)throw new Error("The Full HD option changed. Review it before starting.");
      const p=project();
      const accepted=await post("jobs",{...settings,project_id:p.id,version:p.version});
      if(settings.place==="insert")pendingInserts.set(accepted.id,submitted);
      announce("Queued on this workspace. Review progress in Queue.");
      await poll();
    }
    // Retakes are new image-conditioned takes. The original source and untouched timeline ranges survive.
    const editIntro=make("p",editPanel,"","Start a new take from the playhead or extend a clip. A single frame guides motion. Everything in the new take can change.");
    const takeIntro=editIntro.textContent;
    const editHint=make("small",editPanel);
    const retake=command(editPanel,"Retake from playhead",()=>{
      const c=active(), job=assets.get(c?.asset);
      if(!c||!job||tick<c.at||tick>=end(c))return announce("Move inside the selected shot.",true);
      chooseModel("image",null,undefined,models.find(m=>m.image_conditioning)?.id);
      picked=frameOf(job,clone(c),"playhead");
      ref.set(null);placement.value="library";prompt.value="";
      generationType();pane("Generate");prompt.focus();
      announce("Describe the new action. Save the take to Assets, then replace the selected range in Edit with AI.");
    },"primary");
    const extend=command(editPanel,"Extend selected shot",()=>next(assets.get(active()?.asset),active()));
    const extract=make("a",editPanel,"download","Download frame for Image Studio");
    extract.download="frame.png";
    command(editPanel,"Browse assets",()=>pane("Media"));
    make("h3",editPanel,"","Replace a range");
    make("small",editPanel,"","Select a range in the original clip. The replacement starts at its first frame. The original audio stays in place.");
    const replacement=choices(editPanel,"Take from Assets",[]);
    function replacementRange() {
      const clip=active(), take=assets.get(replacement.value);
      if(!take||!clip?.asset||clip.track!=="video")return;
      const rate=fps(),a=Math.round(start.valueAsNumber*rate),b=Math.round(finish.valueAsNumber*rate);
      const usable=Math.round(take.output.frames*rate/take.output.fps);
      if(!Number.isInteger(a)||!Number.isInteger(b)||a<0||b<=a||b>clip.duration||b-a>usable) {
        announce("Choose a range inside the clip that fits the replacement.",true);
        return;
      }
      return {clip:clone(clip),take,a,b,rate};
    }
    const compareTake=command(editPanel,"Compare source and take",()=>{
      const range=replacementRange();
      if(range)compare(range.take,range);
    });
    const interval=make("div",editPanel,"cut-pair");
    const start=field(interval,"From (seconds)","number",0);
    const finish=field(interval,"To (seconds)","number",0);
    for(const input of [start,finish]){input.min=0;input.step="0.001";}
    const mark=command(editPanel,"Start at playhead",()=>{
      start.value=((tick-active().at)/fps()).toFixed(3);
      fitTake();
    });
    function fitTake(){
      const take=assets.get(replacement.value);
      if(!take||!active())return;
      finish.value=Math.min(active().duration/fps(),Number(start.value)+take.output.frames/take.output.fps).toFixed(3);
    }
    replacement.onchange=fitTake;
    const applyTake=command(editPanel,"Replace range",()=>{
      const range=replacementRange();
      if(!range)return;
      const {clip,take,a,b}=range;
      if(clip.dissolve||clip.fadeIn||clip.fadeOut||doc().clips.some(c=>c.track==="video"&&c.dissolve&&c.at<end(clip)&&c.at>clip.at))
        return announce("Remove fades and dissolves on this shot before replacing a range.",true);
      const id=uid();
      edit((d,c)=>{
        d.clips=d.clips.filter(x=>x.id!==c.id);
        // This is a picture-only replacement. Keep the existing mix intact.
        for(const audio of d.clips)if(audio.linkedTo===c.id)delete audio.linkedTo;
        // A picture replacement does not restart the camera move at each cut.
        const portion=(from,to)=>{
          const part={...c,at:c.at+from,duration:to-from};
          if(c.reframe) {
            const path=c.reframe, lo=path.start??0, hi=path.end??1;
            const at=i=>clamp(lo+(hi-lo)*i/Math.max(1,c.duration-1),lo,hi);
            part.reframe={...path,start:at(from),end:at(to-1)};
          }
          return part;
        };
        if(a)d.clips.push({...portion(0,a),sourceEnd:c.speed===0?c.sourceEnd:(c.offset||0)+a*sourceStep(c)});
        d.clips.push({...portion(a,b),id,asset:take.id,offset:0,speed:1,
          sourceEnd:Math.min(take.output.frames,(b-a)*take.output.fps/fps())});
        if(b<c.duration)d.clips.push({...portion(b,c.duration),id:uid(),offset:(c.offset||0)+b*sourceStep(c)});
      });
      if(doc().clips.some(x=>x.id===id))select(id,true);
    },"primary");
    const localButton=command(editPanel,"Edit a moving region",()=>openLocal(),"primary");
    editHint.after(localButton);
    localButton.hidden=true;
    let pendingLocal;
    function openLocal(){
      const clip=clone(active()), job=assets.get(clip.asset), owner=project().id, rate=fps();
      if(!job||clip.track!=="video"||!queue?.local_edits)return;
      pause();
      const dlg=make("dialog",shell,"creator-review cut-local");
      dlg.setAttribute("aria-label","Edit a moving region");
      const head=make("div",dlg,"cut-actions");
      make("h2",head,"","Edit a moving region");
      command(head,"Cancel",()=>dlg.close());
      make("p",dlg,"note","Drag a box around a distinct colour. Keep its centre on the subject. Tracking pauses when the colour disappears.");
      const refine=make("div",dlg,"cut-actions");
      const outlineMode=command(refine,"Refine outline",()=>{
        outlining=!outlining;points=[];
        outlineMode.setAttribute("aria-pressed",String(outlining));
        note.textContent=outlining?"Click 3–32 corners inside the selection to trace the object.":"Drag to move the box.";
        draw();
      });
      outlineMode.setAttribute("aria-pressed","false");
      command(refine,"Undo point",()=>{points.pop();draw();});
      const surface=make("canvas",dlg,"");
      surface.tabIndex=0;
      surface.setAttribute("aria-label","Object selection. Use arrow keys to move and Shift with arrows to resize.");
      const sourceImage=new Image();
      const fields=make("div",dlg,"cut-pair");
      const from=field(fields,"Edit from (seconds)","number"), to=field(fields,"Edit until (seconds)","number");
      const local=tick>=clip.at&&tick<end(clip)?tick-clip.at:0;
      from.value=(local/rate).toFixed(3);
      to.value=(Math.min(clip.duration,local+rate*5)/rate).toFixed(3);
      for(const f of [from,to])Object.assign(f,{min:0,step:.001,max:(clip.duration/rate).toFixed(3)});
      const words=field(dlg,"What should change?","text");
      words.placeholder="Make the dress violet";words.maxLength=160;
      const examples=make("div",dlg,"cut-actions");
      for(const text of ["Make it teal","Blur this object","Remove the spot","Make it night"])
        command(examples,text,()=>{words.value=text;words.focus();});
      const advanced=make("details",dlg);
      make("summary",advanced,"","Mask and limitations");
      make("p",advanced,"note","Arrow keys move the box. Shift and arrows resize it. Removal blends nearby pixels on simple surfaces. Night grades the whole frame. This guided edit uses colour tracking, without generative fill.");
      const tolerance=field(advanced,"Colour tolerance","range",38);
      Object.assign(tolerance,{min:8,max:90});
      const feather=field(advanced,"Feather (pixels)","range",3);
      Object.assign(feather,{min:0,max:18});
      const note=make("small",dlg,"note");
      note.setAttribute("role","status");
      const submit=command(dlg,"Create a separate take",()=>run(submit,async()=>{
        try {
          const a=Math.round(from.valueAsNumber*rate),b=Math.round(to.valueAsNumber*rate);
          if(!valid()||a!==loaded||drag||!words.value.trim())throw new Error("Check the range, first frame and instruction.");
          const body={clip:clip.id,start:a,stop:b,instruction:words.value,box:[...box],
            feather:feather.valueAsNumber,tolerance:tolerance.valueAsNumber};
          if(outlining){
            if(points.length<3)throw new Error("Add at least three corners or switch off Refine outline.");
            body.outline=points.map(p=>[...p]);
          }
          if(!project().timeline){project().timeline=clone(doc());changed();}
          await save();
          if(!dlg.open||project()?.id!==owner||!sameLocal(clip,rate))throw new Error("The clip changed. Reopen this edit.");
          const accepted=await post("projects/local-edit",{...body,id:owner,version:project().version});
          pendingLocal={id:accepted.id,clip,owner,rate,a,b};
          dlg.close();
          announce("Creating a separate take. Your original stays on the timeline.");
          await poll();
        }catch(error){note.textContent=error.message;}
      }),"primary");
      let box=[.4,.32,.2,.36],drag,loaded,revision=0,outlining=false,points=[];
      function draw(){
        if(loaded===undefined)return;
        const g=surface.getContext("2d"),w=surface.width,h=surface.height;
        g.drawImage(sourceImage,0,0,w,h);
        const [x,y,a,b]=box.map((n,i)=>n*(i%2?h:w));
        g.fillStyle="#07172c66";g.beginPath();g.rect(0,0,w,h);g.rect(x,y,a,b);g.fill("evenodd");
        g.lineWidth=Math.max(2,w/350);g.strokeStyle="#72f5d1";g.strokeRect(x,y,a,b);
        g.beginPath();g.arc(x+a/2,y+b/2,w/160,0,Math.PI*2);g.stroke();
        if(points.length){
          g.strokeStyle="#fff";g.beginPath();g.fillStyle="#29c9a247";
          for(const [u,v] of points){g.lineTo(u*w,v*h);g.fillRect(u*w-4,v*h-4,8,8);}
          g.closePath();g.stroke();g.fill();
        }
      }
      function valid(){
        const a=Math.round(from.valueAsNumber*rate), b=Math.round(to.valueAsNumber*rate);
        return a>=0&&b>a&&b<=clip.duration&&b-a<=30*rate;
      }
      function loadFrame(){
        const a=Math.round(from.valueAsNumber*rate),request=++revision;
        loaded=undefined;surface.width=640;surface.height=360;
        if(!valid()){note.textContent="Choose up to 30 seconds within this clip.";return;}
        const index=sampleIndex(clip,a,job.output,rate);
        note.textContent="Loading the first frame…";
        sourceImage.onload=()=>{
          if(request!==revision||!dlg.open)return;
          surface.width=sourceImage.naturalWidth;surface.height=sourceImage.naturalHeight;
          loaded=a;draw();note.textContent="Review the new take before replacing any footage.";
        };
        sourceImage.onerror=()=>{note.textContent="Frame unavailable. Check the original and choose the range again.";};
        sourceImage.src=media("api/creator/media/"+job.id+"/frame-"+index);
      }
      from.onchange=to.onchange=loadFrame;
      function point(e){
        const r=surface.getBoundingClientRect();
        return [clamp((e.clientX-r.left)/r.width,0,1),clamp((e.clientY-r.top)/r.height,0,1)];
      }
      surface.onpointerdown=e=>{
        if(e.button!==0||loaded===undefined)return;
        if(outlining){
          const [u,v]=point(e),[x,y,a,b]=box;
          if(points.length<32&&u>=x&&u<=x+a&&v>=y&&v<=y+b)points.push([u,v]);
          note.textContent=points.length+" corners · Keep the outline inside the box.";draw();return;
        }
        surface.setPointerCapture(e.pointerId);drag=point(e);
      };
      surface.onpointermove=e=>{
        if(!drag)return;
        const [x,y]=point(e);
        box=[Math.min(drag[0],x),Math.min(drag[1],y),Math.abs(x-drag[0]),Math.abs(y-drag[1])];draw();
      };
      surface.onlostpointercapture=()=>{drag=null;};
      surface.onkeydown=e=>{
        const i=["ArrowLeft","ArrowUp","ArrowRight","ArrowDown"].indexOf(e.key);
        if(i<0||outlining)return;
        e.preventDefault();
        const n=i%2, step=i<2?-.01:.01;
        if(e.shiftKey)box[n+2]=clamp(box[n+2]+step,.02,1-box[n]);
        else box[n]=clamp(box[n]+step,0,1-box[n+2]);
        draw();
      };
      dlg.onclose=()=>{revision++;sourceImage.removeAttribute("src");dlg.remove();};
      dlg.showModal();loadFrame();words.focus();
    }
    function sameLocal(clip,rate){
      const c=active();
      const o=assets.get(clip.asset)?.output;
      return fps()===rate&&c&&o&&c.id===clip.id&&c.asset===clip.asset&&c.duration===clip.duration&&
        (c.speed??1)===(clip.speed??1)&&(c.offset||0)===(clip.offset||0)&&sourceOut(c,o,rate)===sourceOut(clip,o,rate);
    }
    function checkLocal(snapshot){
      localButton.hidden=snapshot.local_edits!==1;
      retake.classList.toggle("primary",localButton.hidden);
      editIntro.textContent=localButton.hidden?takeIntro:
        "Select a colour to follow, blur or remove a small mark. Retakes and extensions generate a new shot from one frame.";
      localButton.disabled=active()?.track!=="video"||!assets.has(active()?.asset);
      if(!pendingLocal)return;
      const {id,owner,clip,rate,a,b}=pendingLocal;
      const job=snapshot.jobs.find(j=>j.id===id);
      if(!job||!["completed","failed","cancelled"].includes(job.state))return;
      pendingLocal=null;
      if(job.state!=="completed"){announce(job.error||"Edit cancelled. The original is unchanged.",true);return;}
      if(currentPane==="Edit"&&project()?.id===owner&&sameLocal(clip,rate)){
        refreshEdit();replacement.value=id;
        start.value=(a/rate).toFixed(3);finish.value=(b/rate).toFixed(3);
        announce(job.output.review?.[0]||"Your take is ready. Compare it with the original before replacing the range.");
      }else announce("Your local edit is ready in Assets.");
    }
    let editKey="", editOptions="";
    function refreshEdit(){
      if(currentPane!=="Edit"||!doc())return;
      const clip=active(), job=clip?.track==="video"&&assets.get(clip.asset);
      const inside=job&&tick>=clip.at&&tick<end(clip);
      const canUse=job&&["video","import"].includes(job.kind)&&queue?.timeline_reference;
      const index=inside&&frameOf(job,clip,"playhead")?.index;
      extract.hidden=!canUse||!Number.isInteger(index);
      if(!extract.hidden)extract.href=media("api/creator/media/"+job.id+"/frame-"+index,true);
      retake.disabled=!canUse||!inside||!models.some(m=>m.image_conditioning);
      extend.disabled=!canUse||!models.some(m=>qualified(m,"next"));
      mark.disabled=!inside;
      localButton.disabled=!job;
      const options=[...assets.values()].reverse().filter(j=>j.output?.url&&j.id!==job?.id&&["import","video"].includes(j.kind));
      // Saves can normalize field order and finish unrelated jobs while a
      // comparison is open. Neither operation changes the selected interval.
      const key=JSON.stringify([project()?.id,clip?.id,clip?.asset,clip?.duration,clip?.offset||0,
        clip?.speed??1,fps(),!!job]);
      const optionKey=JSON.stringify(options.map(o=>o.id));
      if(key===editKey&&optionKey===editOptions)return;
      const sameSource=key===editKey;
      editKey=key;editOptions=optionKey;
      editHint.textContent=job?displayName(job)+" · "+(clip.duration/fps()).toFixed(2)+" s":"Add a video in Assets and select it on the timeline.";
      const chosen=replacement.value;
      replacement.replaceChildren(...options.map(j=>option(j.id,displayName(j)+" · "+(j.output.frames/j.output.fps).toFixed(2)+" s")));
      if(options.some(o=>o.id===chosen))replacement.value=chosen;
      compareTake.disabled=replacement.disabled=start.disabled=finish.disabled=applyTake.disabled=!job||!options.length;
      if(!options.length)replacement.append(option("","Add another take first"));
      if(sameSource&&chosen&&replacement.value===chosen)return;
      start.value=inside?((tick-clip.at)/fps()).toFixed(3):"0";
      finish.value="0";fitTake();
    }
    const enhanceInfo=make("p",enhance);
    const enhanceClip=command(enhance,"Enhance selected clip",()=>openExport(assets.get(active()?.asset)),"primary");
    command(enhance,"Timeline export settings",()=>openExport());
    function refreshEnhance(){
      const job=assets.get(active()?.asset);
      enhanceClip.hidden=!job||!queue?.enhancement||!["video","import"].includes(job.kind);
      enhanceInfo.textContent=(job?"Source · "+describe(job.output)+". ":"")+(queue?.enhancement?
        "Choose a qualified enhancement in Export. Review a short sample before rendering.":
        "AI enhancement is unavailable in this workspace. Export can resize your edit to HD or Full HD without generating detail.");
    }
    function remember(job) {
      if(!job?.output)return;
      assets.set(job.id,job);
      if(["music","effect","mixdown"].includes(job.kind)&&job.output.file)audioTakes.set(job.output.file,job);
    }
    function takeLabel(take, source=false) {
      if(!take)return "";
      if(take.kind==="mixdown")return "Mix · "+take.settings.title;
      const kind=take.kind==="music"?"Soundtrack":"Effect";
      const {seconds,prompt}=take.settings;
      return [kind,source&&seconds?seconds+"s":"",prompt].filter(Boolean).join(" · ");
    }
    function reference(image) {
      const candidate = models.find(m=>m.image_conditioning);
      if (!candidate) return announce("Image conditioning is unavailable on this configuration.",true);
      selector.value = candidate.id; chooseModel("image"); picked=null;ref.set(image); generationType(); pane("Generate");
    }
    function legacy(p) {
      const fps = p.canvas.fps || caps.fps;
      const clips = [];
      let at = 0;
      for (const s of p.scenes) {
        if (s.job?.output) {
          remember(s.job);
          clips.push({id:uid(), track:"video",asset:s.job.id,at,duration:s.length});
          if (s.caption) clips.push({id:uid(),track:"caption",at:at+Math.round(s.caption_start_ms*fps/1000),
            duration:Math.max(1,Math.round((s.caption_end_ms-s.caption_start_ms)*fps/1000)),text:s.caption,y:85});
        }
        at += s.length;
      }
      if (clips.length) for (const a of p.export_options?.audio || []) {
        const start = Math.round(a.offset_ms*fps/1000);
        if (start < at) clips.push({id:uid(),track:a.kind === "narration" ? "voice":"music",file:a.file,at:start,
          duration:Math.min(at-start,Math.max(1,Math.round(a.length_ms*fps/1000))),offset:Math.round(a.trim_ms*fps/1000),gain:a.volume,
          fadeIn:Math.round(a.fade_in_ms*fps/1000),fadeOut:Math.round(a.fade_out_ms*fps/1000)});
      }
      return {schema:1, fps, clips, tracks:{}};
    }
    function sync(p) {
      if (!p) return;
      const key = p.id || p;
      if (projectKey !== key) {
        if (!(typeof projectKey === "object" && projectKey?.id === p.id && p.id)) {
          undo.length = redo.length = 0; selected = continuation = clipboard = null; tick = 0; pause();
          gridZero=0;gridVisible.checked=false;gridRate.value=120;pulse.open=false;
          gridStatus.textContent="Find a downbeat in the waveform and set the guide at the playhead.";
          filmCache.clear();
          for(const id of players.keys())release(id);
          ctx.clearRect(0,0,canvas.width,canvas.height);
          picked=null;ref.set(null);prompt.value="";scroll.scrollLeft = 0;
          chooseModel(undefined,p.canvas.aspect);
        }
        projectKey = key;
      }
      if (document.activeElement !== name) name.value = p.title;
      (p.assets || []).forEach(remember);
      draft = p.timeline || legacy(p);
      const preset = caps.presets.find(row=>row.id === p.canvas.aspect) || caps.presets[0];
      const width = p.canvas.output_width || preset.output[0], height = p.canvas.output_height || preset.output[1];
      if(canvas.width!==width)canvas.width=width;
      if(canvas.height!==height)canvas.height=height;
      const arrived=doc().clips.find(c=>pendingInserts.has(c.asset));
      if(arrived) {
        const submitted=pendingInserts.get(arrived.asset);
        pendingInserts.delete(arrived.asset);
        selected=arrived.id;
        pause();tick=arrived.at;
        // Stay in conditioned mode after success. Never steal focus, submit
        // another job or overwrite a draft started during a long generation.
        if(type.value==="next" && submitted?.source===continuation && submitted?.revision===formRevision)
          next(assets.get(arrived.asset),arrived,true);
        announce("New take added. Preview it or generate the next scene.");
      }
      if (!active()) selected = doc().clips[0]?.id;
      paint();
      if(arrived) {
        const x=arrived.at*zoom/fps();
        if(x<scroll.scrollLeft || x>scroll.scrollLeft+scroll.clientWidth-140)scroll.scrollLeft=Math.max(0,x-45);
      }
    }
    function linkImports(d) {
      // Old projects have no link IDs. Only infer an unambiguous original
      // stem at the same untouched placement. Never commandeer music or VO.
      for(const c of d.clips.filter(x=>x.asset && x.sourceEnd==null)) {
        const o=assets.get(c.asset)?.output;
        if(!o)continue;
        c.sourceEnd=sourceOut(c,o,d.fps);
        if(!o.audio_file || (c.speed??1)!==1 || c.offset)continue;
        const pairs=d.clips.filter(x=>x.track==="audio"&&!x.linkedTo&&!x.loop&&!x.offset&&
          x.file===o.audio_file&&x.at===c.at&&x.duration===c.duration);
        if(pairs.length===1)pairs[0].linkedTo=c.id;
      }
    }
    function syncSound(d) {
      const byId=new Map(d.clips.filter(c=>c.asset).map(c=>[c.id,c]));
      d.clips=d.clips.filter(c=>!c.linkedTo||byId.has(c.linkedTo));
      for(const audio of d.clips.filter(c=>c.linkedTo)) {
        const c=byId.get(audio.linkedTo),o=assets.get(c.asset).output;
        const info=o.enhancement;
        const base=(info?.preview_start||0)/(assets.get(info?.original)?.output.fps||o.fps);
        Object.assign(audio,{at:c.at,duration:c.duration,speed:c.speed??1,
          offset:(base+(c.offset||0)/o.fps)*d.fps,
          sourceEnd:(base+sourceOut(c,o,d.fps)/o.fps)*d.fps});
        fitFades(audio);
      }
    }
    // Older projects could save a rate on the picture only. Never infer the
    // user's intent from that rate. Offer an explicit repair for a sole,
    // co-located original stem, including a stem they previously unlinked.
    function originalStem(d,c,o) {
      if(!o.audio_file||d.clips.some(x=>x.linkedTo===c.id))return;
      const candidates=d.clips.filter(x=>x.track==="audio"&&!x.linkedTo&&!x.loop&&
        x.at===c.at&&x.file===o.audio_file);
      if(candidates.length===1)return candidates[0];
    }
    function edit(fn) {
      if (!doc() || project().archived_at) return announce("Open an editable project first.",true);
      pause();
      const next = clone(doc());
      linkImports(next);
      const c = next.clips.find(x=>x.id === selected);
      if (fn(next,c) === false) return;
      syncSound(next);
      if (next.clips.length > 240 || length(next)>300*next.fps) return announce("Use up to 240 clips and five minutes.",true);
      for (const track of Object.keys(tracks).filter(k=>!sound(k))) {
        let last;
        for (const item of next.clips.filter(x=>x.track===track).sort((a,b)=>a.at-b.at)) {
          const overlap = last ? Math.max(0,end(last)-item.at) : 0;
          if (!overlap) item.dissolve = 0;
          if (overlap !== (item.dissolve || 0) || overlap && (overlap >= item.duration || overlap + (last.dissolve || 0) >= last.duration)) {
            return announce("This position overlaps another clip. Use a dissolve, another track or an empty space.",true);
          }
          last = item;
        }
      }
      undo.push(snapshotEdit()); if (undo.length>60) undo.shift();
      redo.length = 0; apply(next);
    }
    function snapshotEdit() {
      return {document:clone(doc()),selected,tick};
    }
    function history(from,to) {
      if (!from.length || project().archived_at) return;
      pause();
      to.push(snapshotEdit());
      const previous=from.pop();
      selected=previous.selected;
      tick=previous.tick;
      apply(previous.document);
    }
    function apply(next) {
      project().timeline = draft = next;
      tick = Math.min(tick,max());
      changed(); paint();
    }
    function copy() {
      if (!active())return;
      const d=clone(doc());
      linkImports(d);
      clipboard=clone({clip:d.clips.find(x=>x.id===selected),audio:d.clips.find(x=>x.linkedTo===selected)});
    }
    function paste(at=tick) {
      if (!clipboard) return;
      const id=uid(), clip={...clipboard.clip,id,at:typeof at==="number"?at:tick,dissolve:0};
      delete clip.linkedTo;
      insert(clip,clipboard.audio?{...clipboard.audio,id:uid(),linkedTo:id}:null);
    }
    function insert(clip, accompanying) {
      edit(d=>{
        if (!sound(clip.track)) for (const old of d.clips) if(old.track===clip.track && old.at>=clip.at) old.at+=clip.duration;
        d.clips.push(clip);
        if(accompanying)d.clips.push(accompanying);
      });
      if (doc().clips.some(c=>c.id===clip.id)) select(clip.id,true);
    }
    function remove(ripple) {
      if (!active()) return;
      edit((d,c)=>{
        d.clips = d.clips.filter(x=>x.id!==c.id);
        if (ripple) for (const x of d.clips) if(x.track===c.track && x.at>=end(c)) x.at-=c.duration;
      });
    }
    function sourceStep(c) {
      return (c.asset ? (assets.get(c.asset)?.output.fps || fps()) / fps() : 1) * (c.speed ?? 1);
    }
    function split() {
      if (!active() || tick<=active().at || tick>=end(active())) return announce("Place the playhead inside the selected clip.",true);
      const id = uid();
      edit((d,c)=>{
        const right = {...c, id, duration:end(c)-tick,at:tick,fadeIn:0,dissolve:0};
        if(c.reframe) {
          // Keep the same eased path on a split, including both samples at the join.
          const path=c.reframe, start=path.start??0, delta=((path.end??1)-start)/(c.duration-1);
          right.reframe={...path,start:Math.min(1,start+(tick-c.at)*delta)};
          c.reframe={...path,end:Math.min(1,start+(tick-c.at-1)*delta)};
        }
        c.duration = tick-c.at; c.fadeOut=0;
        if (right.asset || sound(c.track)) {
          right.offset=(c.offset||0)+c.duration*sourceStep(c);
          if(c.speed!==0)c.sourceEnd=right.offset;
          if(sound(c.track)){delete c.linkedTo;delete right.linkedTo;}
          const audio=d.clips.find(x=>x.linkedTo===c.id);
          if(audio){
            d.clips.push({...audio,id:uid(),linkedTo:id,fadeIn:0});
            audio.fadeOut=0;
          }
        }
        c.fadeIn=Math.min(c.fadeIn||0,c.duration); right.fadeOut=Math.min(right.fadeOut||0,right.duration);
        d.clips.push(right);
      });
      if (doc().clips.some(c=>c.id===id)) select(id);
    }
    function add(job, at) {
      remember(job);
      const duration = Math.max(1, Math.round(job.output.frames*fps()/job.output.fps));
      const start=at??Math.max(0,...doc().clips.filter(c=>c.track==="video").map(end));
      const info=job.output.enhancement;
      const original=info?.original?assets.get(info.original):job;
      const wav=original?.output.audio_file;
      const id=uid();
      insert({id,asset:job.id,track:"video",framing:"contain",at:start,duration,sourceEnd:job.output.frames},
        wav?{id:uid(),track:"audio",file:wav,at:start,duration,linkedTo:id}:null);
    }
    function addText(track) {
      insert({id:uid(),track,text:track==="title"?"Your title":"Caption",at:tick,duration:fps()*2,y:track==="title"?50:85});
    }
    function select(id,reveal=false,position) {
      selected=id;
      if (!active()) return;
      if (matchMedia("(max-width: 1020px)").matches) {
        desk.classList.add("show-inspector");
        inspectorButton.setAttribute("aria-pressed","true");
        right.scrollTop=0;
      }
      seek(position??active().at);
      if (reveal) {
        const x=active().at*zoom/fps();
        if (x<scroll.scrollLeft || x>scroll.scrollLeft+scroll.clientWidth-140) scroll.scrollLeft=Math.max(0,x-45);
      }
      paint();
    }
    function controls() {
      selection.replaceChildren();
      const c = active(), job = assets.get(c?.asset);
      nextBtn.hidden = !job?.output?.last_frame_url;
      undoBtn.disabled = !undo.length;
      redoBtn.disabled = !redo.length;
      make("strong",selection,"",c ? tracks[c.track] + " · Inspector" : "Inspector");
      if(c&&job){
        const info=make("div",selection,"cut-current");
        if(job.output.start_frame_url){
          const img=make("img",info);img.alt="";
          const at=Math.floor(c.offset||0);
          img.src=media(at?"api/creator/media/"+job.id+"/frame-"+at:job.output.start_frame_url);
        }
        const name=make("div",info,"",displayName(job)||"Selected video");
        make("small",name,"",dims(visibleSize(job))+" · "+job.output.fps+" fps");
        if(job.output.review?.length){
          const warning=make("details",selection,"cut-review");
          make("summary",warning,"","Review this shot");
          for(const note of job.output.review)make("small",warning,"",note);
        }
      }
      if (!c) {
        make("small",selection,"","Select a clip to trim it or adjust its position, volume and transitions.");
        make("small",selection,"","Space plays or pauses. Use ← and → to move one frame. S splits at the playhead.");
        return;
      }
      function change(prop, value) {
        edit((d,clip)=>{
          if(prop==="speed"||prop==="full"){
            retime(d,clip,job.output,prop==="full"?clip.speed||1:value,
              prop==="full"?job.output.frames:undefined);
            return;
          }
          if(sound(clip.track)&&["at","duration","offset","loop"].includes(prop))delete clip.linkedTo;
          clip[prop] = value;
          if (prop==="dissolve") {
            const previous = d.clips.filter(x=>x.track===clip.track && x.at<clip.at).sort((a,b)=>b.at-a.at)[0];
            if (!previous) return false;
            const delta = end(previous)-value-clip.at;
            for (const other of d.clips) if(other.track===clip.track && other.at>=c.at) other.at+=delta;
          }
          if (clip.asset && (clip.offset||0)+(clip.duration-1)*sourceStep(clip)>=job.output.frames) {
            if (sourceStep(clip)>0) clip.duration = Math.max(1,Math.ceil((job.output.frames-(clip.offset||0))/sourceStep(clip)));
          }
          if(["duration","offset"].includes(prop)){
            if(clip.speed!==0||prop==="offset")delete clip.sourceEnd;
            if(clip.asset)clip.sourceEnd=sourceOut(clip,job.output,d.fps);
          }
          fitFades(clip);
        });
      }
      function number(parent,title,key,value,min,max,step=1) {
        const input = field(parent,title,"number",value);
        Object.assign(input,{min,max,step});
        input.onchange = () => {
          if (input.value!=="" && input.checkValidity()) change(key,input.valueAsNumber);
          else input.value = value;
        };
        return input;
      }
      const row = () => make("div",selection,"cut-pair");
      const timing = row();
      number(timing,"Start frame","at",c.at,0,300*fps()-1);
      number(timing,"Length (frames)","duration",c.duration,1,300*fps());
      if (c.asset || sound(c.track)) {
        number(selection,c.asset?"Trim start · source frames":"Trim start · timeline frames","offset",c.offset||0,0,
          c.asset ? job.output.frames-1 : 300*fps(),c.asset?"any":1);
      }
      if (c.asset) {
        const speed = choices(selection,"Speed",[[0,"Freeze frame"],...[.25,.5,.75,1,1.5,2,4].map(n=>[n,n+"×"])],c.speed??1);
        speed.setAttribute("aria-label","Speed");
        speed.disabled=queue?.retiming!==1;
        if(speed.disabled)make("small",selection,"","Speed changes need an updated workspace.");
        speed.onchange = () => {change("speed",Number(speed.value));speed.value=active().speed??1;};
        const stop=sourceOut(c,job.output,fps());
        const timing=make("div",selection,"cut-speed");
        make("strong",timing,"",((stop-(c.offset||0))/job.output.fps).toFixed(2)+" s → "+(c.duration/fps()).toFixed(2)+" s");
        make("small",timing,"",c.speed===0?"Still frame · linked audio muted":
          "Source → timeline · following clips move with the cut");
        if(doc().clips.some(x=>x.linkedTo===c.id)&&c.speed!==0)
          make("small",timing,"","Linked sound · pitch preserved");
        if(!speed.disabled&&stop<job.output.frames-1e-7)command(timing,"Use through last frame",()=>change("full"));
        if(!speed.disabled&&originalStem(doc(),c,job.output)){
          const link=command(timing,"Relink original sound",()=>edit((d,clip)=>{
            if(d.clips.some(x=>x.linkedTo===clip.id))return;
            const stem=originalStem(d,clip,job.output);
            if(!stem)return false;
            stem.linkedTo=clip.id;
          }));
          link.title="Match the original audio trim, position and speed to this picture. Keep the mix level.";
        }
        if(queue?.reframe===1){
          const panel=make("details",selection,"cut-camera cut-reframe");
          make("summary",panel,"","Move within frame");
          const path=c.reframe||{amount:10,ease:"smooth"};
          panel.open=!!path.move;
          const move=choices(panel,"Digital move",[["","None"],["in","Zoom in"],["out","Zoom out"],
            ["left","Pan left"],["right","Pan right"],["up","Tilt up"],["down","Tilt down"]],path.move||"");
          move.onchange=()=>edit((d,clip)=>{
            if(!move.value)delete clip.reframe;
            else clip.reframe={move:move.value,amount:path.amount,ease:path.ease};
          });
          if(path.move){
            const amount=field(panel,"Crop (%)","number",path.amount);
            Object.assign(amount,{min:1,max:25,step:1});
            amount.onchange=()=>{
              if(amount.value!==""&&amount.checkValidity())change("reframe",{...path,amount:amount.valueAsNumber});
              else amount.value=path.amount;
            };
            const ease=choices(panel,"Pace",[["linear","Constant"],["smooth","Ease in and out"],
              ["accelerate","Speed up"],["decelerate","Slow down"]],path.ease);
            ease.onchange=()=>change("reframe",{...path,ease:ease.value});
          }
          make("small",panel,"","Crops the picture over the clip’s duration. Extension uses the original source frame.");
        }
        const track = choices(selection,"Video track",[["video","Main"],["overlay","Overlay"]],c.track);
        track.onchange = () => change("track",track.value);
        if (doc().clips.some(x=>x.track===c.track && x.at<c.at)) {
          number(selection,"Cross dissolve · frames (0 cuts)","dissolve",c.dissolve||0,0,Math.min(c.duration-1,3*fps()));
        }
      }
      if (sound(c.track)) {
        if(c.linkedTo)command(selection,"Unlink sound",()=>edit((d,clip)=>{delete clip.linkedTo;}));
        if(c.speed!=null&&c.speed!==1)make("small",selection,"",c.speed?c.speed+"× · Pitch preserved":"Muted freeze frame");
        const track = choices(selection,"Audio track",Object.entries(tracks).filter(([k])=>sound(k)),c.track);
        track.onchange = () => change("track",track.value);
        number(selection,"Clip gain","gain",c.gain??1,0,2,.05);
        const previous=doc().clips.filter(p=>p.track===c.track&&p.at<c.at).sort((a,b)=>b.at-a.at)[0];
        if (previous) {
          const limit=Math.min(c.duration-(c.fadeOut||0),previous.duration-(previous.fadeIn||0),fps()*3);
          if(limit>0) {
            const cross=field(selection,"Crossfade from previous · frames","number",Math.max(0,end(previous)-c.at));
            Object.assign(cross,{min:0,max:limit,step:1});
            cross.onchange=()=>{if(cross.value!==""&&cross.checkValidity())edit((d,clip)=>{
              const prior=d.clips.find(x=>x.id===previous.id);
              delete clip.linkedTo;
              prior.fadeOut=clip.fadeIn=cross.valueAsNumber;
              clip.at=end(prior)-clip.fadeIn;
            });};
          }
        }
        for (const [k,v] of [["loop","Loop trimmed source"],["normalize","Normalize peak"]]) {
          const checkbox = field(selection,v,"checkbox");
          checkbox.checked=!!c[k]; checkbox.onchange=()=>change(k,checkbox.checked);
        }
        if(c.track==="music"&&!c.linkedTo&&!c.loop&&(c.speed??1)===1&&doc().clips.some(x=>x.track==="video")){
          const align=make("details",selection,"cut-camera");
          make("summary",align,"","Fit the music ending");
          const explanation=make("small",align,"","Check the selected music for a quiet tail and line up its ending with the last picture.");
          const analyze=command(align,"Check ending",()=>run(analyze,async()=>{
            const file=c.file, rate=fps(), owner=project().id, id=c.id;
            const data=peaks.get(file)||await readWaveform(file);
            if(!align.isConnected||owner!==project()?.id||active()?.id!==id)return;
            const offset=c.offset||0, stop=Math.min(c.sourceEnd??(offset+c.duration),data.seconds*rate);
            const picture=Math.max(...doc().clips.filter(x=>x.track==="video").map(end));
            const scale=data.seconds*rate/data.peaks.length;
            const values=data.peaks.slice(Math.floor(offset/scale),Math.ceil(stop/scale));
            const peak=Math.max(0,...values);
            if(!Number.isFinite(scale)||!values.length||peak<.001){
              explanation.textContent="No clear signal in this selection. Adjust the trim manually.";
              return;
            }
            // Only suggest removing a sustained quiet tail. Preserve a short
            // decay after the last peak and never extend past the saved trim.
            const last=values.findLastIndex(p=>p>=peak*.01);
            const audible=Math.ceil((Math.floor(offset/scale)+last+1)*scale+rate*.15);
            const until=Math.floor(stop-audible>=rate*.5?audible:stop);
            const duration=Math.min(picture,Math.floor(until-offset));
            if(duration<1)return;
            const at=picture-duration, from=until-duration;
            if(at===c.at&&duration===c.duration&&from===offset){
              explanation.textContent="This selection already ends with the picture.";
              return;
            }
            explanation.textContent="Play "+clock(from/rate)+" – "+clock(until/rate)+" of this track from "+clock(at/rate)+
              " on the timeline. Keep the original file and speed.";
            analyze.hidden=true;
            command(align,"Align to last picture",()=>edit((d,clip)=>{
              if(owner!==project()?.id||clip?.id!==id||clip.file!==file||d.fps!==rate||
                 Math.max(...d.clips.filter(x=>x.track==="video").map(end))!==picture)return false;
              Object.assign(clip,{at,duration,offset:from,sourceEnd:until});
              fitFades(clip);
            }),"primary");
          }));
        }
      } else {
        if (c.text) {
          const text = field(selection,"Text","textarea",c.text);
          text.maxLength=160;
          text.onchange=()=>change("text",text.value.trim()||c.text);
          const format = row();
          number(format,"Size · %","size",c.size??6,1,22);
          const color = field(format,"Color","color",c.color||"#ffffff");
          color.onchange = ()=>change("color",color.value);
          const align=choices(selection,"Alignment",["left","center","right"].map(x=>[x,x]),c.align||"center");
          align.onchange=()=>change("align",align.value);
        } else number(selection,"Scale · %","scale",c.scale??100,5,150);
        const pos=row();
        number(pos,"X · %","x",c.x??50,0,100);
        number(pos,"Y · %","y",c.y??50,0,100);
        number(selection,"Opacity","opacity",c.opacity??1,0,1,.05);
      }
      const fades=row();
      number(fades,"Fade in · frames","fadeIn",c.fadeIn||0,0,c.duration);
      number(fades,"Fade out · frames","fadeOut",c.fadeOut||0,0,c.duration);
      if (job) {
        enhancementActions(selection,job);
        if(job.output.last_frame_url)command(selection,"Continue this shot",()=>next(job,c),"primary");
        make("strong",selection,"",job.settings.title);
        make("small",selection,"",(job.native_canvas||job.kind==="video"?"Native "+dims(nativeSize(job))+" · ":"")+"Media "+dims(visibleSize(job))+" · Project "+canvas.width+" × "+canvas.height);
        make("small",selection,"",[job.settings.renderer,job.output.width+" × "+job.output.height,job.output.fps+" fps",
          job.settings.seed != null ? "Seed "+job.settings.seed : ""].filter(Boolean).join(" · "));
        if (job.settings.prompt) {
          make("p",selection,"",job.settings.prompt);
          command(selection,"Reuse prompt",()=>{
            if (models.some(m=>m.id===job.settings.renderer)) selector.value=job.settings.renderer;
            chooseModel("text",job.settings.aspect,job.settings.length); prompt.value=job.settings.prompt; pane("Generate");
          });
        }

      } else if (c.file) make("small",selection,"",audioLabel(c)).title=c.file;
    }
    const px = t => t*zoom/fps();
    const fromClient = x=>Math.max(0,Math.round((x-strip.getBoundingClientRect().left-100)*fps()/zoom));
    let waveformRead = Promise.resolve();
    function readWaveform(file) {
      // Serialize decoder requests and retry only a dropped GET. An HTTP
      // admission or media validation error must reach the editor unchanged.
      waveformRead = waveformRead.catch(()=>{}).then(async()=>{
        const path="waveform?file="+encodeURIComponent(file);
        try { return await get(path); }
        catch(error) {
          if (!(error instanceof TypeError)) throw error;
          await new Promise(resolve=>setTimeout(resolve,800));
          return get(path);
        }
      });
      return waveformRead;
    }
    async function waveform(file) {
      if (peaks.has(file)) return;
      peaks.set(file,null);
      try {
        const response = await readWaveform(file);
        peaks.set(file,response); drawTracks();
      } catch { peaks.delete(file); }
    }
    function drawWave(clip,box) {
      const result = peaks.get(clip.file);
      if (!result) { if (!peaks.has(clip.file)) void waveform(clip.file); return; }
      const wave=make("canvas",box,"cut-wave");
      wave.width=clamp(Math.round(px(clip.duration)),1,1400);wave.height=34;
      const paint=wave.getContext("2d"); paint.fillStyle="#7de8c6";
      const full=Math.max(.0001,...result.peaks);
      for(let x=0;x<wave.width;x+=2) {
        const t=((clip.offset||0)+clip.duration*(clip.speed??1)*x/wave.width)/fps();
        const sample=result.peaks[Math.floor((clip.loop?t%result.seconds:t)*result.peaks.length/result.seconds)];
        const h=Math.round(Math.sqrt((sample||0)/full)*33);
        paint.fillRect(x,(34-h)/2,1.5,h);
      }
    }
    // One small verified sheet per take. Visible cells never seek, play or
    // fetch a full video. A split or trim can only show samples inside it.
    const filmCache=new Map();
    function drawFilm(clip,output,box,floor,ceiling){
      const sheet=output.filmstrip;
      if(!sheet?.url||!sheet.samples?.length||clip.speed===0)return false;
      const start=sampleIndex(clip,0,output,fps());
      const finish=sampleIndex(clip,clip.duration-1,output,fps());
      const samples=sheet.samples.map((frame,i)=>({frame,i})).filter(s=>s.frame>=start&&s.frame<=finish);
      if(!samples.length)return false;
      const width=px(clip.duration), count=Math.max(1,Math.round(width/(sheet.width/sheet.height*51)));
      const step=width/count;
      const from=Math.max(0,Math.floor((floor-px(clip.at))/step));
      const until=Math.min(count,Math.ceil((ceiling-px(clip.at))/step));
      if(from>=until)return false;
      const canvas=make("canvas",box,"cut-film");
      canvas.setAttribute("aria-hidden","true");
      canvas.width=clamp(Math.round((until-from)*step*1.5),1,4096);canvas.height=81;
      canvas.style.width=(until-from)*step+"px";canvas.style.left=from*step+"px";
      const clockRate=fps(), owner=projectKey;
      const show=image=>{
        if(!canvas.isConnected||owner!==projectKey||!image.naturalWidth)return;
        const paint=canvas.getContext("2d");
        const cells=[];
        const x=i=>Math.round(canvas.width*(i-from)/(until-from));
        for(let i=from;i<until;i++){
          const local=count===1?0:Math.round((clip.duration-1)*i/(count-1));
          const frame=sampleIndex(clip,local,output,clockRate);
          const which=samples.reduce((a,b)=>Math.abs(a.frame-frame)<=Math.abs(b.frame-frame)?a:b);
          cells.push(which.frame);
          const ratio=step/54;
          const w=Math.min(sheet.width,sheet.height*ratio),h=Math.min(sheet.height,sheet.width/ratio);
          paint.drawImage(image,(which.i%sheet.columns)*sheet.width+(sheet.width-w)/2,
            Math.floor(which.i/sheet.columns)*sheet.height+(sheet.height-h)/2,w,h,
            x(i),0,x(i+1)-x(i),canvas.height);
        }
        canvas.dataset.frames=cells.join(",");
        box.classList.add("illustrated");
      };
      let image=filmCache.get(sheet.url);
      if(!image){
        image=new Image();
        image.decoding="async";
        if(filmCache.size>=16)filmCache.delete(filmCache.keys().next().value);
        filmCache.set(sheet.url,image);
        image.src=media(sheet.url);
      }
      if(image.complete)show(image);
      else image.addEventListener("load",()=>show(image),{once:true});
      return true;
    }
    function audioLabel(clip) {
      const job=assets.get(clip.linkedTo&&doc().clips.find(c=>c.id===clip.linkedTo)?.asset)
        || Array.from(assets.values()).find(j=>j.output?.audio_file===clip.file);
      if(job)return "Audio · "+displayName(job);
      return takeLabel(audioTakes.get(clip.file))||clip.file;
    }
    function drawTracks() {
      if (!doc()) return;
      const focus=document.activeElement, lane=focus?.closest("[data-track]");
      const focusIndex=lane&&lanes.contains(lane)?[...lane.querySelectorAll(".cut-track button,.cut-track input")].indexOf(focus):-1;
      const left = scroll.scrollLeft, top=scroll.scrollTop;
      const width = Math.max(scroll.clientWidth,100+px(max()+fps()*5));
      strip.style.width=width+"px";
      const floor = Math.max(0,left-300), ceiling=left+scroll.clientWidth+400;
      const step = zoom<38?5:zoom<72?2:1;
      ruler.replaceChildren();
      for(let n=Math.floor(floor/zoom/step)*step;n*zoom<ceiling;n+=step) {
        const mark=make("span",ruler,"",clock(n).slice(0,5));mark.style.left=(100+n*zoom)+"px";
      }
      const interval=pulseFrames();
      if(interval>0){
        const first=Math.ceil(((floor-100)*fps()/zoom-gridZero)/interval);
        const last=Math.floor((Math.min(max(),(ceiling-100)*fps()/zoom)-gridZero)/interval);
        for(let i=first;i<=last;i++){
          const frame=Math.round(gridZero+i*interval);
          if(frame<0)continue;
          const guide=make("i",ruler,i%4?"beat":"downbeat");
          guide.setAttribute("aria-hidden","true");guide.style.left=(100+px(frame))+"px";
        }
      }
      lanes.replaceChildren();
      // Keep linked sound and populated layers within reach above empty drop targets.
      const used=new Set(["video",...doc().clips.map(c=>c.track)]);
      const keys=Object.keys(tracks).filter(k=>used.has(k)||["overlay","title","music","voice"].includes(k))
        .sort((a,b)=>Number(used.has(b))-Number(used.has(a)));
      for(const k of keys) {
        const lane=make("div",lanes,"cut-lane");
        lane.dataset.track=k;
        const buttons=make("div",lane,"cut-track");
        const settings=doc().tracks[k] || {};
        function toggleTrack(prop,value) {
          edit(d=>{(d.tracks[k] ||= {})[prop]=value;});
        }
        const mute=command(buttons,tracks[k],()=>toggleTrack("muted",!settings.muted));
        mute.setAttribute("aria-pressed",String(!!settings.muted));
        mute.title= (settings.muted?"Enable ":"Mute or hide ")+tracks[k];
        if(sound(k)) {
          const solo=command(buttons,"S",()=>toggleTrack("solo",!settings.solo));
          solo.title="Solo "+tracks[k]; solo.setAttribute("aria-label",solo.title); solo.setAttribute("aria-pressed",String(!!settings.solo));
          const gain=field(buttons,tracks[k]+" gain","range",settings.gain??1);
          Object.assign(gain,{min:0,max:2,step:.05}); gain.onchange=()=>toggleTrack("gain",gain.valueAsNumber);
        }
        lane.ondragover=e=>e.preventDefault();
        lane.ondrop=e=>{
          e.preventDefault();
          const job=assets.get(e.dataTransfer.getData("application/x-creator-asset"));
          const file=e.dataTransfer.getData("application/x-creator-audio");
          const at=fromClient(e.clientX);
          if(file&&files.has(file)&&fileAudio.test(file)&&sound(k))addAudio(file,k,at);
          else if(job?.output?.url&&k==="video")add(job,at);
        };
        lane.onpointerdown=e=>{if(e.target===lane) seek(fromClient(e.clientX));};
        for(const clip of doc().clips.filter(c=>c.track===k && px(end(c))>=floor && px(c.at)<=ceiling).sort((a,b)=>a.at-b.at)) {
          const job=assets.get(clip.asset);
          const title=(job&&displayName(job)) || clip.text || (clip.file&&audioLabel(clip)) || tracks[k];
          const box=command(lane,"",e=>{if(e.detail===0) select(clip.id);},"cut-clip");
          box.style.left=(100+px(clip.at))+"px"; box.style.width=Math.max(3,px(clip.duration))+"px";
          box.dataset.clip=clip.id;box.setAttribute("aria-pressed",String(clip.id===selected));
          box.title=title+" · "+clock(clip.at/fps())+" · "+clip.duration+" frames";
          const strip=job&&drawFilm(clip,job.output,box,floor,ceiling);
          if(!strip&&job?.output.start_frame_url&&!(clip.offset>=1)) {
            const thumbnail=make("img",box,"");thumbnail.src=media(job.output.start_frame_url);thumbnail.alt="";
            thumbnail.loading="lazy";
          }
          if(sound(k)) drawWave(clip,box);
          make("span",box,"",title+" · "+(clip.duration/fps()).toFixed(2)+"s"+(clip.speed!=null&&clip.speed!==1?" · "+(clip.speed?clip.speed+"×":"Still"):""));
          if(!strip&&job?.output.last_frame_url&&px(clip.duration)>200&&clip.speed!==0&&
              sourceOut(clip,job.output,fps())>=job.output.frames-1e-7){
            const tail=make("img",box,"cut-end-thumb");
            tail.src=media(job.output.last_frame_url);tail.alt="";tail.loading="lazy";
          }
          if(clip.dissolve) make("i",box,"cut-overlap").style.width=px(clip.dissolve)+"px";
          box.onpointerdown=e=>{
            if(e.button!==0) return;
            e.preventDefault();
            const x=e.clientX;
            const rect=box.getBoundingClientRect();
            const trim=rect.width<28?null:x<rect.left+8?"start":x>rect.right-8?"end":null;
            box.setPointerCapture(e.pointerId);
            let delta=0;
            box.onpointermove=event=>{
              delta = Math.round((event.clientX-x)*fps()/zoom);
              if(Math.abs(event.clientX-x)<4) delta=0;
              if(!event.altKey && delta) {
                const anchors=[tick,...doc().clips.filter(c=>c.id!==clip.id).flatMap(c=>[c.at,end(c)])];
                const edges=trim==="start"?[clip.at]:trim==="end"?[end(clip)]:[clip.at,end(clip)];
                const distance=anchors.flatMap(a=>edges.map(b=>a-b-delta)).sort((a,b)=>Math.abs(a)-Math.abs(b))[0];
                if(Math.abs(px(distance))<6) delta+=distance;
              }
              box.style.transform="translateX("+px(delta)+"px)";
            };
            box.onpointercancel=()=>drawTracks();
            box.onpointerup=()=>{
              box.onpointermove=null;
              if(!delta) {select(clip.id);return;}
              selected=clip.id;
              edit((d,c)=>{
                if(sound(k))delete c.linkedTo;
                if(trim==="start") {
                  delta=clamp(delta,Math.max(-c.at,sourceStep(c)?-Math.floor((c.offset||0)/sourceStep(c)):-c.at),c.duration-1);
                  c.at+=delta;c.duration-=delta;
                  if(c.asset||sound(k)) c.offset=(c.offset||0)+delta*sourceStep(c);
                } else if(trim==="end") {
                  const limit=c.asset&&sourceStep(c)?Math.ceil((job.output.frames-(c.offset||0))/sourceStep(c)):300*fps();
                  c.duration=clamp(c.duration+delta,1,limit);
                  if(c.speed!==0)delete c.sourceEnd;
                  if(c.asset)c.sourceEnd=sourceOut(c,job.output,d.fps);
                } else {
                  const at=Math.max(0,c.at+delta);
                  const dest=d.clips.find(other=>other.id!==c.id&&other.track===k&&at>=other.at&&at<end(other));
                  if(dest&&!sound(k)) {
                    const list=d.clips.filter(x=>x.track===k).sort((a,b)=>a.at-b.at);
                    const start=list[0].at, target=list.indexOf(dest);
                    list.splice(list.indexOf(c),1); list.splice(target,0,c);
                    let pos=start;
                    for(const item of list){item.at=pos;item.dissolve=0;pos=end(item);}
                  } else c.at=at;
                }
                c.fadeIn=Math.min(c.fadeIn||0,c.duration);c.fadeOut=Math.min(c.fadeOut||0,c.duration-c.fadeIn);
              });
              drawTracks();
            };
          };
        }
      }
      if(lane&&focusIndex>=0) {
        const track=lanes.querySelector('[data-track="'+lane.dataset.track+'"]');
        track?.querySelectorAll(".cut-track button,.cut-track input")[focusIndex]?.focus({preventScroll:true});
      } else if(lane&&focus.dataset.clip) {
        const item=[...lanes.querySelectorAll("[data-clip]")].find(el=>el.dataset.clip===focus.dataset.clip);
        (item||scroll).focus({preventScroll:true});
      }
      scroll.scrollLeft=left;scroll.scrollTop=top;
      playhead.style.left=100+px(tick)+"px";
    }
    let scrollPaint;
    scroll.onscroll=()=>{cancelAnimationFrame(scrollPaint);scrollPaint=requestAnimationFrame(drawTracks);};
    ruler.onpointerdown=e=>{
      // Selecting a time label starts a native text drag on the next scrub,
      // which cancels pointer capture before the playhead reaches the target.
      e.preventDefault();
      ruler.setPointerCapture(e.pointerId);
      seek(fromClient(e.clientX));
      ruler.onpointermove=event=>{if(event.buttons)seek(fromClient(event.clientX));};
    };
    // Keep an independent decoder for each placement, including two trims of
    // the same take. Only the active layers and a bounded lookahead own media.
    const players=new Map(),presented=new WeakMap();
    const buffer=make("div",previewFrame,"cut-empty cut-buffer");
    buffer.setAttribute("role","status");
    Object.assign(buffer.style,{background:"#101621ed",color:"white",borderRadius:"8px",pointerEvents:"none"});
    buffer.hidden=true;
    let animation;
    function status(message="") {
      if(buffer.textContent!==message)buffer.textContent=message;
      buffer.hidden=!message;
    }
    function release(id) {
      const p=players.get(id);
      players.delete(id);
      const frame=presented.get(p);
      if(frame)p.cancelVideoFrameCallback(frame.callback);
      clearTimeout(p.seekGuard);
      p.onloadedmetadata=p.onloadeddata=p.oncanplay=p.onseeked=p.onload=p.onerror=null;
      p.pause?.();
      p.removeAttribute("src");
      // Abort outstanding transfers. An idle, detached video has no listeners
      // or owners left. Forcing load() on it synchronously tears down the old
      // decoder on the media thread that needs to present the incoming frame.
      if(!playing||!p.videoWidth||p.networkState===p.NETWORK_LOADING)p.load?.();
    }
    function pause() {
      cancelAnimationFrame(animation);
      playing=false;
      startTime=undefined;
      playBtn.textContent="Play";
      for(const p of players.values()) p.pause?.();
      status();
    }
    function followPlayhead() {
      const x=px(tick), room=scroll.clientWidth-128;
      if(room>0&&(x<scroll.scrollLeft||x>scroll.scrollLeft+room))
        scroll.scrollLeft=Math.max(0,x-room*.3);
    }
    function seek(frame) { pause();tick=clamp(Math.round(frame),0,max());followPlayhead();draw(); }
    function toggle() {
      if(playing) return pause();
      if(!max()) return;
      if(tick>=max()) tick=0;
      cancelAnimationFrame(animation);
      for(const [id,p] of players)if(p.error||p.dataset.failed)release(id);
      playing=true;playBtn.textContent="Pause";loop();
    }
    function loop() {
      if(!playing)return;
      if(startTime!==undefined)tick=Math.min(max(),Math.floor((performance.now()-startTime)*fps()/1000));
      followPlayhead();
      if(tick>=max()){pause();draw();return;}
      draw();
      if(playing)animation=requestAnimationFrame(loop);
    }
    function refreshStill() {
      if(playing)return;
      cancelAnimationFrame(animation);
      animation=requestAnimationFrame(()=>{if(!playing)draw();});
    }
    function player(c) {
      const job=assets.get(c.asset);
      const url=c.asset?job&&media(job.output.url):inputUrl(c.file);
      let p=players.get(c.id);
      if(p&&p.dataset.url!==url){release(c.id);p=null;}
      if(p||!url)return p;
      p=node(job?"video":sound(c.track)?"audio":"img");
      p.dataset.url=url;p.muted=!!job;p.playsInline=true;p.preload="auto";
      p.onloadedmetadata=p.onloadeddata=p.oncanplay=p.onload=refreshStill;
      p.onseeked=()=>{clearTimeout(p.seekGuard);p.seekRetried=false;refreshStill();};
      p.onerror=()=>{p.dataset.failed="true";refreshStill();};
      players.set(c.id,p);
      p.src=url;
      if(job&&p.requestVideoFrameCallback) {
        const frame={};
        presented.set(p,frame);
        const mark=(_,data)=>{
          if(players.get(c.id)!==p)return;
          frame.time=data.mediaTime;
          frame.callback=p.requestVideoFrameCallback(mark);
        };
        frame.callback=p.requestVideoFrameCallback(mark);
      }
      return p;
    }
    // A native decoder can advance just before the next animation callback.
    // Once the last allowed sample has been presented, stop only that muted
    // decoder. The project clock still owns the cut, the other layers and audio.
    function atTrim(c,p,frame) {
      if(!playing||!c.asset||frame!==end(c)-1||c.speed===0)return false;
      const output=assets.get(c.asset).output;
      return Math.round(presented.get(p)?.time*output.fps)===sampleIndex(c,frame-c.at,output,fps());
    }
    function prepare(c,p,frame,upcoming=false) {
      if(!p.play)return p.complete&&p.naturalWidth>0;
      // Correct an audio device clock independently once transport has started.
      // Pausing all decoders for that seek compounds drift on slow-motion clips.
      const runningSound=sound(c.track)&&playing&&!upcoming&&!p.paused&&startTime!==undefined;
      // A decoder may never signal seeked for a seek inside the last PCM
      // packet. Let the linked stem finish while the picture lands on its out point.
      if(sound(c.track)&&!upcoming&&playing&&!c.loop&&p.readyState>=2&&
         p.duration-p.currentTime<=.1&&Math.abs(p.currentTime-timeOf(c,frame,fps(),fps()))<.1)return true;
      if(p.readyState<1)return runningSound;
      if(!upcoming&&p.readyState>=2&&atTrim(c,p,frame)) {
        if(!p.paused)p.pause();
        return true;
      }
      const rate=assets.get(c.asset)?.output.fps||fps();
      let target=timeOf(c,frame,fps(),rate);
      const exact=c.asset&&(!playing||upcoming||frame===end(c)-1||c.speed===0);
      if(exact)target=(sampleIndex(c,frame-c.at,assets.get(c.asset).output,fps())+.1)/rate;
      const offset=(c.offset||0)/rate;
      if(c.loop&&p.duration>offset)target=offset+(target-offset)%(p.duration-offset);
      // The audio file may be shorter than its non-looping timeline region.
      if(sound(c.track)&&target>=p.duration){p.pause();return true;}
      // A paused or cued shot must have completed the exact source seek.
      // Native decoders also report time in quantized packets. Scaling that
      // jitter down with the playback rate causes a seek/pause loop at 0.25×.
      const tolerance=exact||upcoming||p.paused||p.playbackRate===0 ? .002 :
        Math.max(.080,(1/fps()+.035)*(c.speed||1));
      // An earlier seek can stall in the last packet on WebKit. A new playhead
      // request supersedes that seek, even if the old decoder still says seeking.
      if(p.seeking&&Math.abs(p.currentTime-target)<=tolerance)return runningSound;
      const finalSample=!upcoming&&c.asset&&frame===end(c)-1&&p.readyState>=2&&
        (Math.round(presented.get(p)?.time*rate)===Math.floor(target*rate)||
         (playing&&Math.floor(p.currentTime*rate)===Math.floor(target*rate)));
      if(!finalSample&&Math.abs(p.currentTime-target)>tolerance && target<p.duration) {
        const sample=presented.get(p);
        if(sample)sample.time=undefined;
        clearTimeout(p.seekGuard);
        p.currentTime=target;
        p.seekGuard=setTimeout(()=>{
          if(players.get(c.id)!==p||!p.seeking)return;
          // Re-open this media element once. The timeline and queue stay intact.
          if(p.seekRetried)p.dataset.failed="true";
          else {p.seekRetried=true;p.load();}
          refreshStill();
        },3000);
        return runningSound;
      }
      if(p.seeking)return runningSound;
      if(c.asset&&(!p.videoWidth||!p.videoHeight))return false;
      if(p.readyState<2)return false;
      if(!playing||c.speed===0||p.readyState>=3||p.duration-target<=1/rate)return true;
      if(p.readyState===2&&p.duration-target<=.1&&!upcoming)return true;
      // WebKit can stay at HAVE_CURRENT_DATA after a paused seek until play().
      // A decoded frame and buffered continuation are sufficient to resume.
      const ranges=p.buffered;
      for(let i=0;i<ranges.length;i++)
        if(ranges.start(i)<=target&&ranges.end(i)>=target+1/rate)return true;
      return false;
    }
    function cue(c,warm) {
      const p=player(c);
      if(!p||p.error||p.dataset.failed||!prepare(c,p,c.at,true))return;
      if(!warm||!c.asset||c.speed===0||!p.paused||p.dataset.cold)return;
      // Prime the muted playback pipeline at the trim without advancing it.
      // Engines without zero-rate playback keep the decoded, paused frame.
      try {
        p.playbackRate=0;
        if(p.playbackRate===0)void p.play().catch(()=>{p.dataset.cold="true";});
        else p.dataset.cold="true";
      } catch {p.dataset.cold="true";}
    }
    function schedule(now) {
      const solo=Object.entries(doc().tracks).some(([k,p])=>sound(k)&&p.solo);
      const eligible=doc().clips.filter(c=>now<end(c)&&!(sound(c.track)&&c.speed===0)&&!doc().tracks[c.track]?.muted&&
        (!sound(c.track)||!solo||doc().tracks[c.track]?.solo));
      const visible=eligible.filter(c=>c.at<=now).sort((a,b)=>
        Object.keys(tracks).indexOf(a.track)-Object.keys(tracks).indexOf(b.track)||a.at-b.at);
      const future=eligible.filter(c=>c.at>now&&!c.text).sort((a,b)=>a.at-b.at);
      const next=[...future.filter(c=>c.track==="video").slice(0,2),
        ...future.filter(c=>c.track==="overlay").slice(0,1),...future.filter(c=>sound(c.track)).slice(0,2)];
      const keep=new Set([...visible,...next].map(c=>c.id));
      for(const id of players.keys())if(!keep.has(id))release(id);
      let ready=true,failed=false;
      for(const c of visible) {
        if(c.text)continue;
        const p=player(c);
        if(!p||p.error||p.dataset.failed)failed=true;
        else if(!prepare(c,p,now)&&(playing||!sound(c.track)))ready=false;
      }
      for(const c of next)cue(c,playing&&ready&&!failed);
      if(failed) {
        pause();
        status("Preview unavailable. Check the media in this workspace and press Play to retry.");
        return;
      }
      if(!ready) {
        // Freeze transport at the pending edit before touching the canvas.
        for(const p of players.values())if(p.paused===false)p.pause();
        startTime=undefined;
        status("Buffering preview…");
        return;
      }
      if(!buffer.hidden)status();
      return visible;
    }
    function positionHead() {
      timecode.textContent=clock(tick/fps())+" / "+clock(max()/fps());
      playhead.style.left=100+px(tick)+"px";
    }
    function draw() {
      if(!doc()) return;
      positionHead();
      refreshEdit();
      if(currentPane==="Enhance")refreshEnhance();
      empty.hidden=!!max();
      scrub.max=max();scrub.value=tick;scrub.disabled=!max();
      playBtn.disabled=!max();
      const current=monitorClip(), showing=assets.get(current?.asset);
      shots.hidden=!showing;
      if(showing){
        const index=shotOrder.findIndex(c=>c.id===current.id);
        const label=(index>=0?(index+1)+" / "+shotOrder.length+"  ·  ":"")+displayName(showing);
        const matched=selected===current.id;
        const name=(matched?"Selected":"Select")+"  ·  "+label;
        if(selectShot.textContent!==name){
          selectShot.textContent=name;
          selectShot.title="Inspect "+label+" at the current frame";
          selectShot.setAttribute("aria-label","Inspect shot in preview, "+label);
          selectShot.setAttribute("aria-pressed",String(matched));
        }
        previousShot.hidden=nextShot.hidden=shotOrder.length<2;
        previousShot.disabled=index<=0;
        nextShot.disabled=index<0||index>=shotOrder.length-1;
      }
      nextBtn.hidden=!showing?.output.last_frame_url;
      const hint=showing?"Continue "+displayName(showing):"";
      if(nextBtn.title!==hint)nextBtn.title=hint;
      if(!fromTimeline.hidden)for(const control of fromTimeline.children)if(control!==resetFrame)control.hidden=nextBtn.hidden;
      const now=Math.min(tick,Math.max(0,max()-1));
      const visible=schedule(now);
      if(!visible)return;
      if(playing&&startTime===undefined)startTime=performance.now()-1000*tick/fps();
      const W=canvas.width,H=canvas.height;
      ctx.fillStyle="#000";ctx.fillRect(0,0,W,H);
      for(const c of visible) {
        let opacity=c.opacity??1;
        for(const [fade,position] of [[c.fadeIn,now-c.at],[c.fadeOut,end(c)-now],[c.dissolve,now-c.at]]) if(fade) opacity*=Math.min(1,position/fade);
        ctx.globalAlpha=opacity;
        const x=W*(c.x??50)/100,y=H*(c.y??50)/100;
        if(c.text) {
          const size=Math.max(8,Math.round(H*(c.size||6)/100));
          ctx.font=size+"px sans-serif";ctx.textAlign=c.align||"center";ctx.textBaseline="middle";
          ctx.strokeStyle="#111";ctx.lineWidth=2;ctx.fillStyle=c.color||"#fff";
          const lines=c.text.split("\n");
          lines.forEach((text,i)=>{const y0=y+(i-(lines.length-1)/2)*(size+4);ctx.strokeText(text,x,y0);ctx.fillText(text,x,y0);});
          continue;
        }
        const job=assets.get(c.asset),p=players.get(c.id);
        if(p.play) {
          // Promote only after all layers are ready, in the same paint as the cut.
          if(p.playbackRate!==(c.speed||1))p.playbackRate=c.speed||1;
          if(sound(c.track))p.preservesPitch=true;
          if(sound(c.track)) p.volume=Math.min(1,(c.gain??1)*(doc().tracks[c.track]?.gain??1)*opacity);
          if(playing&&p.paused&&c.speed!==0&&(!job||now!==end(c)-1)&&!atTrim(c,p,now)&&(!p.ended||c.loop)&&
              (job||c.loop||timeOf(c,now,fps(),fps())<p.duration)) {
            void p.play().catch(error=>{
              if(players.get(c.id)===p&&error.name!=="AbortError"){p.dataset.failed="true";refreshStill();}
            });
          }
          if(!job)continue;
        }
        const w=p.videoWidth||p.naturalWidth,h=p.videoHeight||p.naturalHeight;
        const scale=(c.scale??100)/100;
        const factor=job?(c.framing==="contain"?Math.min:Math.max)(W/w,H/h)*scale:Math.min(1,W*scale/w,H/h);
        ctx.save();
        if(job){ctx.beginPath();ctx.rect(x-W*scale/2,y-H*scale/2,W*scale,H*scale);ctx.clip();}
        if(job&&c.reframe) {
          const [sx,sy,part]=cropWindow(c.reframe,(now-c.at)/Math.max(1,c.duration-1));
          const vw=Math.min(w,W*scale/factor),vh=Math.min(h,H*scale/factor);
          ctx.drawImage(p,(w-vw)/2+vw*sx,(h-vh)/2+vh*sy,vw*part,vh*part,
            x-vw*factor/2,y-vh*factor/2,vw*factor,vh*factor);
        }else ctx.drawImage(p,x-w*factor/2,y-h*factor/2,w*factor,h*factor);
        ctx.restore();
      }
      ctx.globalAlpha=1;
    }
    function paint() {
      if(!doc()) return;
      shotOrder=doc().clips.filter(c=>c.track==="video"&&c.opacity!==0).sort((a,b)=>a.at-b.at);
      controls();drawTracks();draw();
      detail.textContent= (active()?tracks[active().track]+" · "+active().duration+" frames":"No clip selected")+
        "   /   "+fps()+" fps timeline   /   "+doc().clips.length+" clips";
    }
    command(board,"Append rendered scenes",()=>{
      const rendered=project().scenes.filter(s=>s.job?.output&&!s.stale);
      if(!rendered.length)return announce("Generate a storyboard scene first.");
      edit(d=>{
        let at=Math.max(0,...d.clips.filter(c=>c.track==="video").map(end));
        for(const s of rendered) {
          if(d.clips.some(c=>c.asset===s.job.id))continue;
          remember(s.job);
          const duration=Math.max(1,Math.round(s.job.output.frames*fps()/s.job.output.fps));
          d.clips.push({id:uid(),track:"video",asset:s.job.id,at,duration});
          if(s.caption) {
            const start=Math.round(s.caption_start_ms*fps()/1000);
            d.clips.push({id:uid(),track:"caption",at:at+start,text:s.caption,y:85,
              duration:Math.max(1,Math.round(s.caption_end_ms*fps()/1000)-start)});
          }
          at+=duration;
        }
      });
    });
    const importer = field(library,"Import media","file");
    importer.accept=".mp4,.mov,.webm,.jpg,.jpeg,.png,.webp,.mp3,.wav,.m4a,.flac,.ogg,.opus,.aac";
    const drop=importer.parentElement;
    drop.classList.add("studio-drop");
    make("small",drop,"","Drop a file here or browse. H.264 MP4/MOV or VP8/VP9 WebM · 128 MiB · 2 min · 16, 24, 25 or 30 fps.");
    const importing=make("progress",library,"");
    importing.setAttribute("aria-label","Upload progress");
    let transfer;
    const abort=command(library,"Cancel upload",()=>transfer?.abort());
    importing.hidden=abort.hidden=true;
    function ingest(file) {
      if(!file||transfer)return;
      const owner=project();
      run(importer,async()=>{
        const limit=fileVideo.test(file.name)?128:fileAudio.test(file.name)?32:16;
        if(!importer.accept.split(",").some(ext=>file.name.toLowerCase().endsWith(ext)))throw new Error("Choose a supported media file.");
        if(file.size>limit*1024**2)throw new Error("Choose a file up to "+limit+" MiB.");
        // The general file manager permits replacement by name. Each video
        // import is a fresh take and must not overwrite a previous input.
        if(fileVideo.test(file.name)){
          const ext=file.name.substring(file.name.lastIndexOf(".")).toLowerCase();
          const title=file.name.slice(0,-ext.length).replace(/[^a-z0-9. _-]/gi,"_").slice(0,110);
          file=new File([file],"Take-"+title+"-"+uid()+ext,{type:file.type,lastModified:file.lastModified});
        }
        transfer=new AbortController();
        importing.max=file.size;importing.value=0;
        importing.hidden=abort.hidden=false;
        try {
          const result=await uploadFile(file,({uploaded,total})=>{
            importing.value=uploaded;announce("Uploading · "+Math.round(uploaded*100/total)+"%");
          },transfer.signal);
          abort.hidden=true;
          announce("Uploaded "+result.entry.name);
          await refreshMedia();
          if(fileVideo.test(result.entry.name)) {
            if(owner.id!==project()?.id)announce("Upload saved in Files. Open the intended project to import it.");
            else await importVideo(result.entry.name);
          }
        } finally {
          importing.hidden=abort.hidden=true;transfer=null;importer.value="";
        }
      });
    }
    importer.onchange=()=>ingest(importer.files[0]);
    drop.ondragover=e=>{e.preventDefault();drop.classList.add("over");};
    drop.ondragleave=()=>drop.classList.remove("over");
    drop.ondrop=e=>{
      e.preventDefault();drop.classList.remove("over");
      if(e.dataTransfer.files.length!==1)return announce("Drop one file at a time.",true);
      ingest(e.dataTransfer.files[0]);
    };
    if(caps.project_portability&&caps.image_reference_transfer){
      const panel=make("details",library,"cut-camera cut-image-transfer");
      make("summary",panel,"","From Image Studio");
      make("small",panel,"","Choose an editable .csproject exported on this account. The archive stays in Inputs. Select original images to use as references.");
      const source=field(panel,"Image Studio project","file","");
      source.accept=".csproject";
      const status=make("small",panel,"");
      status.setAttribute("role","status");
      const options=make("div",panel,"cut-export-picks");
      const submit=command(panel,"Import images",()=>run(submit,async()=>{
        const images=checked();
        if(!pending||!images.length||images.length>8)throw new Error("Choose one to eight images.");
        const job=pending;
        source.disabled=true;
        try {
          status.textContent="Verifying the selected originals…";
          const result=await post("portable/import",{...job,images,confirm:true});
          pending=null;
          options.hidden=submit.hidden=true;
          status.textContent=result.files.length+" imported. Choose Use as reference to start a shot.";
          search.value=currentSearch="";
          kind.value=filter="image";
          await refreshMedia();
        } finally {source.disabled=false;}
      }));
      let pending;
      const checked=()=>Array.from(options.querySelectorAll("input:checked"),input=>Number(input.value));
      options.hidden=submit.hidden=true;
      options.onchange=()=>{
        const n=checked().length;
        submit.disabled=!n||n>8;
        submit.textContent=n>8?"Choose up to eight images":n?"Import selected ("+n+")":"Import images";
      };
      source.onchange=()=>{
        const file=source.files[0];
        if(!file)return;
        source.value="";
        pending=null;
        options.replaceChildren();options.hidden=submit.hidden=true;
        run(source,async()=>{
          status.textContent="Checking file…";
          const head=new TextDecoder().decode(await file.slice(0,72).arrayBuffer());
          if(!/^CORESI01[a-f0-9]{64}$/.test(head)||file.size>513*1024**2||!file.name.endsWith(".csproject")){
            status.textContent="Choose an Image Studio project with up to 512 MiB of media.";
            return;
          }
          try{
            const uploaded=await uploadFile(file,({uploaded,total})=>{status.textContent="Uploading · "+Math.round(uploaded*100/total)+"%";});
            status.textContent="Checking ownership and images…";
            const request={kind:"image-v1",file:uploaded.entry.name,digest:head.slice(8)};
            const result=await post("portable/inspect",request);
            status.textContent=result.title+" · "+result.images.length+" eligible"+
              (result.skipped?" · "+result.skipped+" exceed 16 MiB or 4096 px per side.":"");
            if(!result.images.length)return;
            pending=request;
            for(const image of result.images){
              const label=(image.name||"Image "+(image.index+1))+" · "+image.width+" × "+image.height;
              const input=field(options,label,"checkbox",image.index);
              input.checked=result.images.length===1;
            }
            options.hidden=submit.hidden=false;options.onchange();
          }catch(error){status.textContent=error.message;throw error;}
        });
      };
    }
    const search=field(library,"Search media","search");
    const kind=choices(library,"Filter",[["","All media"],["video","Clips"],["export","Exports"],["image","Images"],["audio","Audio"],["input","Source files"]]);
    const grid=make("div",library,"cut-grid cut-bin");
    search.oninput=kind.onchange=()=>{currentSearch=search.value.toLowerCase();filter=kind.value;list();};
    const files = new Map();
    const layoutTools=make("div",library,"cut-bin-tools");
    grid.before(layoutTools);layoutTools.append(kind.parentElement);
    const librarySwitch=command(layoutTools,"List / grid",()=>{
      librarySwitch.setAttribute("aria-pressed",String(grid.classList.toggle("list")));
    });
    librarySwitch.setAttribute("aria-pressed","false");
    const expandedMedia=new Set();
    function replacePicture(job, withSound) {
      if(!active()?.asset)return announce("Select a video clip first.",true);
      const o=job.output, target=active(), rate=target.speed??1;
      const stop=target.duration*rate*o.fps/fps();
      if(rate && (stop-o.frames)*fps()/(rate*o.fps)>.5)
        return announce("This take is shorter than the selection. Trim the selection first or add the take to the timeline.",true);
      edit((d,c)=>{
        const audio=d.clips.find(x=>x.linkedTo===c.id);
        if(withSound&&o.audio_file) {
          if(audio)audio.file=o.audio_file;
          else d.clips.push({track:"audio",file:o.audio_file,id:uid(),linkedTo:c.id});
        } else if(audio) {
          // Picture-only changes preserve the original mix at its exact time.
          delete audio.linkedTo;
        }
        c.asset=job.id;c.offset=0;
        c.sourceEnd=rate?Math.min(o.frames,stop):o.frames;
      });
    }
    async function importVideo(file) {
      await save();
      await post("projects/import-video",{id:project().id,version:project().version,file});
      announce("");
      await poll();
    }
    function addAudio(file,lane="music",dropAt) {
      const owner=project()?.id, fit=file.startsWith("Soundtrack-") ? musicFit : "full";
      const at=dropAt??(fit==="project"?0:fit==="clip"&&active()?active().at:tick);
      const span=fit==="project"?max():fit==="clip"?active()?.duration:0;
      const target=fit==="clip"?active()?.id:null;
      const insertAudio=data=>{
        if(!owner||owner!==project()?.id)return;
        if(target&&target!==active()?.id)return announce("Select the clip again before adding its music.",true);
        peaks.set(file,data);
        insert({id:uid(),file,track:lane,at,offset:0,duration:Math.min(span||Infinity,Math.max(1,Math.round(data.seconds*fps()))),gain:.7});
      };
      if(peaks.get(file))insertAudio(peaks.get(file));
      else {
        void readWaveform(file)
          .then(insertAudio)
          .catch(e=>announce(e.message,true));
      }
    }
    const displayName=job=>(job.settings.title||job.output.filename)
      .replace(/^Take-(.+)-[0-9a-f]{8}-[0-9a-f-]{27}(\.(?:mov|webm|mp4))$/i,"$1$2");
    function list() {
      grid.replaceChildren();
      const imported=new Set(), stems=new Map();
      for(const job of assets.values())if(job.kind==="import"&&job.output?.url){
        imported.add(job.settings.file);
        if(job.output.audio_file)stems.set(job.output.audio_file,displayName(job));
      }
      function card(title,category,url,download,filename="") {
        if((filter==="input"?!filename:filter&&category!==filter)||!(title+" "+filename).toLowerCase().includes(currentSearch))return;
        const box=make("article",grid,"cut-asset");
        box.setAttribute("aria-label",title);
        if(category==="image"||category==="video"||category==="export") {
          if(url){const img=make("img",box,"");img.loading="lazy";img.alt="";img.src=url;}
        } else {
          const player=make("audio",box,"");player.controls=true;player.preload="none";player.src=url;
        }
        const head=make("div",box,"cut-bin-head");
        make("strong",head,"",title).title=title;
        const link=make("a",head,"","↓");link.href=download;link.download="";
        link.title="Download";link.setAttribute("aria-label","Download");
        return box;
      }
      for(const job of [...assets.values()].reverse()) {
        const {output:o,settings:s}=job;
        if(!o?.url||job.kind==="ambient") continue;
        const box=card((o.enhancement?.preview?"Sample · ":"")+displayName(job),job.kind==="video"||job.kind==="import"?"video":"export",
          o.start_frame_url?media(o.start_frame_url):"",media(o.url,true));
        if(!box) continue;
        box.draggable=true;box.ondragstart=e=>e.dataTransfer.setData("application/x-creator-asset",job.id);
        const image=box.querySelector("img");
        const show=command(box,"Preview",()=>{preview(job);pane("Source");},"secondary cut-bin-preview");
        if(image){
          show.replaceChildren(image);box.prepend(show);
          show.setAttribute("aria-label","Preview");show.title="Preview "+displayName(job);
          make("span",show,"",clock(o.frames/o.fps));
        }
        make("small",box,"",describe(o)+(image?"":" · "+clock(o.frames/o.fps)));
        for(const warning of o.review||[])make("small",box,"",warning);
        command(box,"Add to timeline",()=>add(job),"secondary cut-bin-add");
        enhancementActions(box,job);
        const more=make("details",box,"cut-bin-more");
        make("summary",more,"","Clip options");
        more.open=expandedMedia.has(job.id);
        more.ontoggle=()=>{
          if(more.isConnected)more.open?expandedMedia.add(job.id):expandedMedia.delete(job.id);
        };
        if(o.last_frame_url)command(more,"Continue this shot",()=>next(job));
        if(active()?.asset&&!o.enhancement?.original){
          command(more,"Replace selected",()=>replacePicture(job,false));
          make("small",more,"","Keep the current timing and soundtrack.");
          if(o.audio_file)command(more,"Replace with sound",()=>replacePicture(job,true));
        }
        if(o.source_info){
          const m=o.source_info;
          const matrix=({1:"BT.709",5:"BT.470 BG",6:"SMPTE 170M"})[m.matrix]||"Matrix unspecified";
          const range=({1:"limited",2:"full"})[m.color_range]||"range unspecified";
          make("small",more,"",[m.aspect,m.container.toUpperCase(),m.codec.toUpperCase(),
            m.audio?m.audio_codec.toUpperCase()+" · "+m.channels+" ch":"Silent",matrix,range].join(" · "));
        }
        if(more.childElementCount===1)more.remove();
      }
      for(const file of files.values()) {
        const audio=fileAudio.test(file.name),video=fileVideo.test(file.name);
        if(!audio&&!video&&!/\.(jpe?g|png|webp)$/i.test(file.name))continue;
        if(!filter&&!currentSearch&&(imported.has(file.name)||stems.has(file.name)))continue;
        const job=audio&&audioTakes.get(file.name);
        const title=stems.has(file.name)?"Audio · "+stems.get(file.name):takeLabel(job,true)||
          file.name.replace(/^ImageStudio-([0-9a-f]{6})[0-9a-f]{58}\.png$/,"Image Studio · $1");
        const box=card(title,audio?"audio":video?"video":"image",video?"":inputUrl(file.name),fileDownloadUrl(file.path,false),file.name);
        if(!box)continue;
        if(audio) {
          box.draggable=true;
          box.ondragstart=e=>e.dataTransfer.setData("application/x-creator-audio",file.name);
          if(job&&job.kind!=="mixdown"){
            box.title=file.name+" · "+job.settings.prompt;
            make("small",box,"","Seed "+job.settings.seed);
          }
          const effect=job?.kind==="effect";
          command(box,"Add audio",()=>addAudio(file.name,effect?"effects":"music"));
          if(effect)command(box,"Add as ambience",()=>addAudio(file.name,"ambience"));
          if(job && job.kind!=="mixdown" && (effect?caps.effects:caps.music))command(box,"Regenerate",e=>run(e.currentTarget,async()=>{
            const {prompt,seconds,intensity,bpm}=job.settings;
            if(!seconds)throw new Error("Open Audio and choose a duration for this older take.");
            await save();
            await post(effect?"projects/effect":"projects/soundtrack",{id:project().id,version:project().version,prompt,seconds,intensity,bpm});
            pane("Queue");await poll();
          }));
        }
        else if(video)command(box,"Import video track",e=>run(e.currentTarget,()=>importVideo(file.name)));
        else {
          command(box,"Add logo",()=>insert({id:uid(),file:file.name,at:tick,duration:fps()*3,scale:20,x:80,y:18,track:"overlay"}));
          if(models.some(m=>m.image_conditioning))command(box,"Use as reference",e=>run(e.currentTarget,async()=>{
            reference(await importReference(file.name));
          }));
        }
      }
      if(!grid.children.length)make("small",grid,"","No matching media. Import files or generate a clip.");
    }
    async function refreshMedia() {
      list();
      try {
        const result=await fileRequest("/list?path="+encodeURIComponent(roots.input));
        files.clear();
        for(const f of result.entries) if(f.type==="file"&&f.path===roots.input+"/"+f.name)files.set(f.name,f);
        list();
      } catch {announce("Workspace files unavailable. Reopen Media to retry.",true);}
    }
    function narration(track,cues) {
      edit(d=>{
        const at=Math.round(track.offset_ms*fps()/1000);
        d.clips.push({track:"voice",id:uid(),at,file:track.file,duration:Math.ceil(track.length_ms*fps()/1000),gain:1});
        for(const cue of cues) {
          const start=at+Math.round(cue.start_ms*fps()/1000);
          d.clips.push({track:"caption",id:uid(),text:cue.text,at:start,y:85,
            duration:Math.max(1,at+Math.round(cue.end_ms*fps()/1000)-start)});
        }
      });
    }
    if(caps.effects) {
      const tools=make("section",audio,"cut-fields");
      audio.prepend(tools);
      make("strong",tools,"","Generate sound effect");
      make("small",tools,"","AI-directed procedural synthesis · "+caps.effects.layers.join(", ")+". Uses this paid workspace.");
      const idea=field(tools,"Sound description","textarea");idea.maxLength=360;
      const seconds=field(tools,"Effect duration (seconds)","number");
      seconds.min=1;seconds.max=caps.effects.max_seconds;seconds.value=12;
      const intensity=field(tools,"Intensity","range");intensity.min=1;intensity.max=100;intensity.value=50;
      const seed=field(tools,"Effect seed (optional)","number");
      const create=command(tools,"Generate sound effect",()=>run(create,async()=>{
        if(!idea.value.trim()||!seconds.value||!seconds.checkValidity())throw new Error("Describe the sound and choose 1–60 whole seconds.");
        await save();
        await post("projects/effect",{id:project().id,version:project().version,prompt:idea.value.trim(),seconds:Number(seconds.value),
          intensity:Number(intensity.value),seed:seed.value?Number(seed.value):null});
        pane("Queue");await poll();
      }),"primary");
    }
    if(caps.music) {
      const tools=make("section",audio,"cut-fields");
      audio.prepend(tools);
      make("strong",tools,"","Generate soundtrack");
      make("small",tools,"",caps.music.name+" · Original instrumental · current paid workspace");
      const idea=field(tools,"Music prompt","textarea");idea.maxLength=360;
      const mood=field(tools,"Mood");mood.maxLength=45;
      const genre=field(tools,"Genre");genre.maxLength=45;
      const energy=choices(tools,"Energy",["Gentle","Moderate","High"].map(x=>[x,x]));
      const seconds=choices(tools,"Music duration",caps.music.seconds.map(n=>[n,n+" s"]));
      const match=choices(tools,"When adding to timeline",[["full","Full track"],["project","Trim to project"],["clip","Trim to selected clip"]]);
      const tempo=field(tools,"Tempo · BPM","number",88);
      Object.assign(tempo,{min:60,max:160,step:1});
      const styles=[
        ["Deep house","Deep house","Confident","High",120,"Driving four-on-the-floor groove, offbeat chords, a rounded bass line and a clean eight-bar lift. Finish with a resolved chord."],
        ["Tropical house","Tropical house","Sunlit","Moderate",112,"Syncopated mallets over warm bass, hand percussion and a spacious melodic refrain. Close with a short natural decay."],
        ["Cinematic ambient","Cinematic ambient","Reflective","Gentle",72,"Slow strings under airy granular textures, one gradual harmonic rise, then a soft landing with space for narration."],
        ["Luxury advertising","Contemporary classical","Poised","Gentle",96,"Felt piano, a delicate metallic pulse and restrained strings. One clear reveal and a resonant ending."],
        ["Electronic","Electronic","Kinetic","High",128,"A precise breakbeat, evolving modular arpeggio and deep analog bass. Drop the drums for a moment before the final phrase."]
      ];
      const style=choices(tools,"Start from a style",[["","Custom"],...styles.map(([t])=>[t,t])]);
      idea.parentElement.before(style.parentElement);
      const suggestion=make("small",tools,"note");
      style.parentElement.after(suggestion);
      const useStyle=command(tools,"Apply style",()=>{
        const row=styles.find(([t])=>t===style.value);
        if(!row)return;
        genre.value=row[1];mood.value=row[2];energy.value=row[3];tempo.value=row[4];idea.value=row[5];
        gridRate.value=row[4];updateGuide();idea.focus();
      });
      suggestion.after(useStyle);
      style.onchange=()=>{
        const row=styles.find(([t])=>t===style.value);
        suggestion.hidden=useStyle.hidden=!row;
        suggestion.textContent=row?row[4]+" BPM · "+row[2]+" · Replaces the prompt, mood, genre, energy and tempo.":"";
      };
      style.onchange();
      const musicSeed=field(tools,"Music seed (optional)","number");
      const create=command(tools,"Generate soundtrack",()=>run(create,async()=>{
        if(!idea.value.trim())throw new Error("Describe the music to generate.");
        if(!tempo.value||!tempo.checkValidity())throw new Error("Choose a tempo between 60 and 160 BPM.");
        const prompt=[idea.value.trim(),mood.value.trim(),genre.value.trim(),energy.value+" energy"].filter(Boolean).join(", ");
        await save();
        await post("projects/soundtrack",{id:project().id,version:project().version,prompt,seconds:Number(seconds.value),
          bpm:tempo.valueAsNumber,seed:musicSeed.value?Number(musicSeed.value):null});
        pane("Queue");await poll();
      }),"primary");
      seconds.value=caps.music.seconds.includes(30)?"30":seconds.value;
      match.onchange=()=>{
        musicFit=match.value;
        const target=musicFit==="project"?max():musicFit==="clip"?active()?.duration:0;
        if(target) {
          const fits=[...caps.music.seconds].sort((a,b)=>a-b);
          seconds.value=String(fits.find(n=>n*fps()>=target)??fits.at(-1));
          if(Number(seconds.value)*fps()<target)announce("The longest qualified track is shorter than this selection. Add another take to cover it.");
        }
      };
      make("small",tools,"","Find completed WAVs in Media. Matching trims available music without repeating it.");
    }
    let musicFit="full";
    command(audio,"Browse or import audio",()=>{kind.value="audio";filter="audio";pane("Media");});
    make("small",audio,"","Mix files you have rights to use. The export lowers background audio under narration and limits peaks.");
    const exports=make("dialog",shell,"creator-review cut-export");
    const heading=make("h2",exports,"","Export timeline");
    const exportScope=choices(exports,"Export range",[["timeline","Complete timeline"],["selected","Selected clip"],["choose","Choose main clips"]]);
    const pickClips=make("div",exports,"cut-export-picks");
    const scopeNote=make("small",exports,"note");
    const includeSound=field(exports,"Include sound","checkbox");
    const flow=make("div",exports,"delivery-flow");
    function spec(label) {
      const area=make("div",flow,"");
      make("small",area,"",label);
      return make("strong",area,"");
    }
    const before=spec("Source media");
    make("span",flow,"","→");
    const after=spec("Delivery");
    const format=make("div",exports,"cut-pair");
    const resolution=choices(format,"Resolution",[[0,"Project size"],[720,"HD · 720p"],[1080,"Full HD · 1080p"],
      [1440,"QHD · 1440p"],[2160,"4K UHD · 2160p"]]);
    const rate=choices(format,"Frame rate",[[0,"Timeline clock"],...[24,25,30,50,60].map(n=>[n,n+" fps"])]);
    const switches=make("div",exports,"delivery-switches");
    const spatial=field(switches,"AI Super Resolution","checkbox");
    const interpolation=field(switches,"AI Frame Interpolation","checkbox");
    const restore=field(switches,"AI noise reduction","checkbox");
    const modelNote=make("small",exports,"note");
    const quality=choices(exports,"Quality",[]);
    const more=make("details",exports,"");
    make("summary",more,"","Advanced settings");
    const extra=make("div",more,"cut-pair");
    const exportName=field(exports,"Output name");exportName.maxLength=90;more.before(exportName.parentElement);
    const ratio=choices(extra,"Aspect",[["project","Project"],["landscape","16:9"],["vertical","9:16"],["square","1:1"]]);
    const framing=choices(extra,"Framing",[["contain","Fit · pad edges"],["cover","Fill · crop edges"]]);
    const previewStart=field(extra,"Preview start (s)","number",0);
    previewStart.min="0";previewStart.step="0.01";
    const burn=field(more,"Burn in captions","checkbox");burn.checked=true;
    make("small",more,"note","H.264 · 4:2:0 · Stereo AAC at 160 kbps for active audio tracks. Captions include SRT and VTT.");
    const summary=make("div",exports,"delivery-summary");
    const warning=make("div",exports,"delivery-warning");
    warning.setAttribute("role","status");
    const actions=make("div",exports,"delivery-actions");
    command(actions,"Cancel",()=>exports.close());
    let clipSource=null, profile=null, selectedMode="", estimateVersion=0, deliveryBudget=null;
    const short=command(actions,"Preview 2 s",()=>deliver(true));
    const mixExport=command(actions,"Queue WAV",()=>deliver(false,true));
    const submitExport=command(actions,"Queue MP4",()=>deliver(false),"primary");
    const packageOptions=make("details",exports,"");
    make("summary",packageOptions,"","Project files");
    const packages=make("div",packageOptions,"cut-fields");
    make("small",packages,"note","Save a private copy in Outputs. Editable projects include prompts, linked media and the latest delivery. Limit 512 MiB.");
    const packageActions=make("div",packages,"cut-actions");
    const packageStatus=make("small",packages,"note");
    packageStatus.setAttribute("role","status");
    function pack(label,zip=false){
      const button=command(packageActions,label,()=>run(button,async()=>{
        try {
          const owner=project();
          packageStatus.textContent="Checking the saved project and media…";
          await save();
          if(owner.id!==project()?.id||isDirty())throw new Error("Save this project and try again.");
          const identity={id:project().id,version:project().version,...(zip?{format:"media-zip"}:{})};
          const plan=await post("portable/prepare",identity);
          if(!exports.open||identity.id!==project()?.id||identity.version!==project()?.version||isDirty())
            throw new Error("The project changed. Prepare it again.");
          packageStatus.textContent="Packing "+plan.files+" files…";
          const file=await post("portable/export",{...identity,digest:plan.digest});
          const valid=zip?/^media-[0-9a-f]{64}\.zip$/:/^project-[0-9a-f]{64}\.csproject$/;
          if(!valid.test(file.filename))throw new Error("Download unavailable.");
          if(identity.id!==project()?.id||!exports.open)return;
          packageStatus.replaceChildren();
          const link=make("a",packageStatus,"download","Download "+(zip?"ZIP":"project")+" · "+
            (file.bytes/1048576).toFixed(1)+" MiB");
          link.href=fileDownloadUrl(roots.output+"/"+file.filename,false);
          link.download=file.filename;
          link.focus();
        }catch(error){packageStatus.textContent=error.message;}
      }));
    }
    if(caps.project_portability){
      pack("Editable project");
      if(caps.asset_packages){
        pack("Project media ZIP",true);
        make("small",packages,"note","The ZIP includes referenced media, completed takes and exports in their saved formats.");
      }
    }
    function outputClips() {
      if(clipSource||exportScope.value==="timeline")return null;
      const ids=new Set(exportScope.value==="selected"?[exportScope.dataset.clip]:
        [...pickClips.querySelectorAll("input:checked")].map(x=>x.value));
      return doc().clips.filter(c=>c.track==="video"&&c.asset&&ids.has(c.id)).sort((a,b)=>a.at-b.at);
    }
    function deliver(preview,audioOnly=false) {
      const mode=audioOnly?"":selectedMode;
      const chosen=outputClips();
      const scope=clipSource||queue?.export_selection!==1?{}:{include_sound:includeSound.checked,...(chosen?{clip_ids:chosen.map(c=>c.id)}:{})};
      const snapshot=JSON.stringify(doc());
      const options=audioOnly?{format:"wav"}:{resolution:Number(resolution.value),fps:Number(rate.value),preset:ratio.value,quality:quality.value,burn:burn.checked};
      if(mode)Object.assign(options,{mode,profile:profile.id,preview,...(clipSource?{asset:clipSource.id}:{})});
      if(mode&&restore.checked&&mode!=="restore")options.restore=true;
      if(clipSource)options.framing=framing.value;
      if(preview&&clipSource)options.preview_start=clamp(Math.round(+previewStart.value*clipSource.output.fps),0,clipSource.output.frames-1);
      const owner=project();
      run(audioOnly?mixExport:preview?short:submitExport,async()=>{
        try {
          if(!clipSource&&!owner.timeline) {owner.timeline=clone(doc());changed();}
          await save();
          if(owner.id!==project().id||(!clipSource&&JSON.stringify(doc())!==snapshot))
            throw new Error("The project changed. Reopen Export.");
          const result=await post("projects/export-timeline",{id:project().id,version:project().version,title:exportName.value,options,...scope});
          exports.close();
          await poll();
          if(result.output?.enhancement?.original)compare(result);
          else pane("Queue");
        } catch(e) {warning.textContent=e.message;}
      });
    }
    const describe=o=>o.width+" × "+o.height+" · "+o.fps+" fps";
    function configure() {
      const chosen=outputClips();
      const visible=chosen||doc().clips;
      pickClips.hidden=!!clipSource||exportScope.value!=="choose";
      scopeNote.hidden=!!clipSource||!chosen;
      burn.parentElement.hidden=!!clipSource||!!chosen;
      if(chosen){
        const title=chosen.length===1&&assets.has(chosen[0].asset)?displayName(assets.get(chosen[0].asset)):chosen.length+" clips";
        scopeNote.textContent=title+" · In timeline order, with trims and speed. "+
          (includeSound.checked?"Linked sound only. ":"Silent. ")+"No transitions, overlays or separate tracks.";
      }
      const sources=clipSource?[clipSource]:[...new Set(visible.filter(c=>c.asset&&!doc().tracks[c.track]?.muted)
        .map(c=>assets.get(c.asset)))].filter(Boolean);
      const samples=sources.map(s=>s.output);
      const input=clipSource?.output||{width:canvas.width,height:canvas.height,fps:fps()};
      const baseRate=input.fps, seconds=clipSource?input.frames/baseRate:
        (chosen?chosen.reduce((n,c)=>n+c.duration,0):max())/fps();
      const specs=[...new Set(samples.map(describe))];
      before.textContent=specs.length>1?specs.length+" source formats":specs[0]||describe(input);
      before.title=specs.join(" · ");
      const mode=spatial.checked?(interpolation.checked?"combined":"spatial"):interpolation.checked?"motion":restore.checked?"restore":"";
      const reduction=restore.checked&&mode!=="restore";
      const names={fast:"Fast",balanced:"Balanced",high:mode?"Maximum Quality":"High Quality",compact:"Compact"};
      const presets=mode?profile.presets:["high","compact"];
      if(quality.dataset.mode!==mode||!quality.options.length) {
        quality.replaceChildren(...presets.map(key=>option(key,names[key])));
        quality.dataset.mode=mode;
        if(mode&&presets.includes("balanced"))quality.value="balanced";
      }
      selectedMode=mode;
      const edge=Number(resolution.value)||Math.min(input.width,input.height);
      const [x,y]=({landscape:[16,9],vertical:[9,16],square:[1,1]})[ratio.value]||[input.width,input.height];
      const [w,h]=[x,y].map(n=>Math.round(n*edge/Math.min(x,y)/2)*2);
      const target=Number(rate.value)||baseRate;
      after.textContent=describe({width:w,height:h,fps:target});
      for(const opt of resolution.options)opt.disabled=+opt.value>1080&&!profile?.resolutions.includes(+opt.value);
      for(const opt of rate.options)opt.disabled=[25,50,60].includes(+opt.value)&&!profile?.rates.includes(+opt.value);
      const models=[restore.checked&&profile.models.restore,spatial.checked&&profile.models.spatial,interpolation.checked&&profile.models.motion].filter(Boolean).join(" + ");
      const native=[...new Set(sources.filter(s=>s.native_canvas).map(s=>s.native_canvas.join(" × ")+" at "+s.output.fps+" fps"))];
      modelNote.textContent=[native.length?"Native generation · "+native.join(", "):"",models||"Standard export uses resizing and frame sampling.",
        !spatial.checked&&samples.some(o=>w*h>o.width*o.height)?"Size changes use standard scaling.":"",
        restore.checked?"Noise reduction can soften clean textures. Preview a moving section first.":"",
        interpolation.checked?"Preview fast traffic and time-lapses. Small moving objects can blur or shift.":"",
        !profile?"AI enhancement is not qualified for this workspace.":""].filter(Boolean).join(" ");
      const reason=chosen&&(!chosen.length||doc().tracks.video?.muted)?"Select an unmuted main video clip.":
        chosen&&seconds>300?"Choose clips totaling five minutes or less.":
        !seconds?"Add media to the timeline before exporting.":
        clipSource&&!mode?"Choose an enhancement for this clip.":
        !spatial.checked&&(edge>1080||Math.max(w,h)>(mode?1920:2560))?"Enable AI Super Resolution for this size.":
        !interpolation.checked&&target>30?"Enable AI Frame Interpolation for 50 or 60 fps.":
        !mode&&target===25?"Choose a standard frame rate or enable enhancement.":
        reduction&&!profile.restoration?.includes(mode)?"Turn off noise reduction for this combination.":
        mode&&Number(rate.value)&&!profile.rates.includes(target)?"Choose an available output frame rate.":
        mode&&Number(resolution.value)&&!profile.resolutions.includes(edge)?"Choose an available output resolution.":
        mode&&!profile.modes.includes(mode)?"This combination is unavailable on this workspace.":
        mode&&(!samples.length||sources.some(s=>s.output.enhancement||!["video","import"].includes(s.kind)))?"Restore the original takes before enhancing.":
        mode&&samples.some(o=>o.width*o.height>profile.max_pixels||Math.min(o.width,o.height)<64||Math.max(o.width,o.height)>1920||!profile.inputs.includes(o.fps))?"Use a smaller source or a supported source rate.":
        mode&&(Math.max(w,h)>3840||w*h>3840*2160)?"Choose an aspect ratio that fits inside UHD.":
        interpolation.checked&&!(clipSource?target>clipSource.output.fps:visible.some(c=>c.asset&&!doc().tracks[c.track]?.muted&&
          c.speed!==0&&target>assets.get(c.asset).output.fps*(c.speed??1)))?"Choose a rate above the effective playback rate.":
        spatial.checked&&!samples.some(o=>w*h>o.width*o.height)?"Choose a larger resolution for super resolution.":"";
      const long=mode&&seconds>profile.max_seconds;
      short.hidden=!clipSource||seconds<=2;
      const badStart=!short.hidden&&(!Number.isFinite(previewStart.valueAsNumber)||previewStart.valueAsNumber<0||
        Math.round(previewStart.valueAsNumber*baseRate)>=input.frames);
      short.disabled=!!reason||badStart;
      previewStart.setAttribute("aria-invalid",String(badStart));
      submitExport.disabled=!!reason||!!long;
      const solo=Object.entries(doc().tracks).some(([k,p])=>sound(k)&&p.solo);
      const audible=doc().clips.some(c=>sound(c.track)&&c.speed!==0&&c.gain!==0&&
        (!chosen||chosen.some(z=>z.id===c.linkedTo))&&!doc().tracks[c.track]?.muted&&
        doc().tracks[c.track]?.gain!==0&&(!solo||doc().tracks[c.track]?.solo));
      mixExport.hidden=queue?.audio_mixdown!==1||queue?.export_selection!==1||!!clipSource||!audible||
        !includeSound.checked||!seconds||seconds>300||!!(chosen&&doc().tracks.video?.muted);
      warning.textContent=reason||(badStart?"Choose a preview start inside the clip.":long?"This profile supports up to "+profile.max_seconds+" seconds. Shorten the edit or preview a clip.":"");
      const limit=mode?profile.max_mbps[quality.value]:8;
      const budget=deliveryBudget;
      const size=Math.ceil((limit+.16)*seconds/8);
      summary.textContent=clock(seconds)+" · MP4 · "+limit+" Mbps video cap · Allow about "+size+" MB. "+
        (budget?"$"+budget.instance_hourly_usd.toFixed(2)+"/hr. ":"Rate unavailable. ")+
        "Processing and previews use paid READY time. No separate fee.";
      if(!mixExport.hidden)summary.textContent+=" WAV · audio only, 48 kHz stereo · "+Math.ceil(seconds*.192+.000044)+" MB.";
      if(!short.hidden&&!short.disabled) {
        const sampleSeconds=Math.min(2,(input.frames-Math.round(previewStart.valueAsNumber*baseRate))/baseRate);
        summary.textContent+=" Sample · "+sampleSeconds.toFixed(2)+" s · allow about "+Math.ceil((limit+.16)*sampleSeconds/8)+" MB.";
      }
      const revision=++estimateVersion;
      if(mode&&!reason&&!long) {
        const match=queue.jobs.filter(j=>j.state==="completed"&&j.output?.enhancement?.profile===profile.id&&
          j.output.enhancement.mode===mode&&!!j.output.enhancement.restore===restore.checked&&j.output.enhancement.quality===quality.value&&
          j.output.width===w&&j.output.height===h&&j.output.fps===target&&
          JSON.stringify(j.output.enhancement.sources.map(describe).sort())===JSON.stringify([...specs].sort())&&
          j.output.enhancement.processing_seconds>0&&j.output.frames>0);
        if(match.length<2)summary.textContent+=" No timing range yet for these settings.";
        else {
          const estimates=match.map(j=>j.output.enhancement.processing_seconds*target*seconds/j.output.frames);
          const range=[Math.floor(Math.min(...estimates)),Math.ceil(Math.max(...estimates))];
          summary.textContent+=" Estimated processing time "+range.join("–")+" s from recent workspace exports.";
          Promise.all(range.map(s=>fetch(base+"/creator-budget?seconds="+s,{credentials:"same-origin"})
            .then(r=>r.ok?r.json():null))).then(values=>{
              if(revision!==estimateVersion||!values.every(b=>Number.isFinite(b?.estimated_cost_usd)))return;
              summary.textContent+=" Estimated rental time cost $"+values.map(v=>v.estimated_cost_usd.toFixed(3)).join("–$")+".";
              if(Number.isFinite(values[1].estimated_remaining_seconds)&&values[1].estimated_remaining_seconds<range[1])
                warning.textContent="Credit may run out before export finishes. Shorten the edit or check Billing.";
            }).catch(()=>{});
        }
      }
    }
    for(const input of [exportScope,includeSound,resolution,rate,spatial,interpolation,quality,ratio,restore,framing])input.onchange=configure;
    previewStart.oninput=configure;
    spatial.onchange=()=>{
      if(!spatial.checked)resolution.value="0";
      configure();
    };
    interpolation.onchange=()=>{
      if(!interpolation.checked)rate.value="0";
      configure();
    };
    function openExport(job) {
      pause();clipSource=job?.output?job:null;profile=queue?.enhancement;
      packageOptions.hidden=!!clipSource||!caps.project_portability;
      packageOptions.open=false;packageStatus.replaceChildren();
      heading.textContent=clipSource?"Enhance clip":"Export timeline";
      exportScope.parentElement.hidden=includeSound.parentElement.hidden=!!clipSource||queue?.export_selection!==1;
      exportScope.value="timeline";
      includeSound.checked=true;
      pickClips.replaceChildren();
      const main=doc().clips.filter(c=>c.track==="video"&&c.asset).sort((a,b)=>a.at-b.at);
      const current=main.find(c=>c.id===selected);
      exportScope.options[1].disabled=!current;
      exportScope.options[2].disabled=!main.length;
      exportScope.dataset.clip=current?.id||"";
      if(!clipSource)for(const c of main){
        const name=assets.has(c.asset)?displayName(assets.get(c.asset)):"Unavailable clip";
        const box=field(pickClips,clock(c.at/fps())+" · "+name+" · "+(c.duration/fps()).toFixed(2)+" s","checkbox");
        box.value=c.id;box.checked=c.id===current?.id;box.onchange=configure;
      }
      exports.setAttribute("aria-label",heading.textContent);
      exportName.value=clipSource?((displayName(clipSource)||"Clip")+" · Enhanced").slice(0,90):project().title;
      ratio.value="project";ratio.disabled=false;
      framing.value="contain";framing.parentElement.hidden=!clipSource;
      previewStart.parentElement.hidden=!clipSource||clipSource.output.frames<=clipSource.output.fps*2;
      if(clipSource)previewStart.max=Math.max(0,(clipSource.output.frames-1)/clipSource.output.fps);
      previewStart.value=0;
      restore.checked=false;
      restore.parentElement.hidden=restore.disabled=!(profile?.modes.includes("restore")||profile?.restoration?.length);
      burn.parentElement.hidden=!!clipSource;
      more.open=false;
      spatial.disabled=!profile?.modes.some(m=>m==="spatial"||m==="combined");
      interpolation.disabled=!profile?.modes.some(m=>m==="motion"||m==="combined");
      spatial.checked=!!clipSource&&!spatial.disabled;
      interpolation.checked=!!clipSource&&!interpolation.disabled&&(!spatial.checked||profile.modes.includes("combined"));
      quality.replaceChildren();
      resolution.options[0].textContent=clipSource?"Source size":"Project size";
      rate.options[0].textContent=clipSource?"Source rate":"Timeline clock";
      resolution.value=spatial.checked?String(profile.resolutions.find(n=>n>=1080&&n>Math.min(job.output.width,job.output.height))||profile.resolutions.at(-1)):"0";
      rate.value=interpolation.checked?String(profile.rates.at(-1)):"0";
      submitExport.textContent=clipSource?"Enhance clip":"Queue MP4";
      configure();exports.showModal();
    }

    function replaceSource(job) {
      const clip=active(),old=assets.get(clip?.asset);
      if(!old||!job)return;
      const offset=(clip.offset||0)*job.output.fps/old.output.fps;
      if(offset+(clip.duration-1)*(clip.speed??1)*job.output.fps/fps()>=job.output.frames)
        return announce("Trim the selected clip to fit this version first.",true);
      edit((d,c)=>{
        c.sourceEnd=Math.min(job.output.frames,sourceOut(c,old.output,fps())*job.output.fps/old.output.fps);
        c.asset=job.id;c.offset=offset;
      });
    }
    function deliveryReport(box,out) {
      const data=out.enhancement;
      if(!data?.metrics)return;
      const stats=data.metrics;
      const info=make("details",box,"");
      make("summary",info,"","Processing details");
      make("small",info,"",[
        [stats.source_samples,"source"],[stats.intermediate_frames,"synthesized"],
        [stats.endpoint_holds,"endpoint holds"],[stats.cut_holds,"cut holds"],
        [stats.duplicate_holds,"duplicate holds"]
      ].filter(([value])=>Number.isInteger(value)).map(([value,label])=>value+" "+label).join(" · ")+
        ". Counts are per video layer. Overlaps can include two pictures.");
      command(info,"Save processing report",()=>{
        const report={schema:1,enhancement:data.label,preset:data.quality,models:data.models,sources:data.sources,
          preview:data.preview,preview_start_frame:data.preview_start,processing_seconds:data.processing_seconds,
          layer_samples:stats,output:{width:out.width,height:out.height,fps:out.fps,frames:out.frames,
            bytes:out.bytes,sha256:out.sha256,codec:out.codec,crf:data.crf,max_mbps:data.max_mbps}};
        const url=URL.createObjectURL(new Blob([JSON.stringify(report,null,2)],{type:"application/json"}));
        const link=document.createElement("a");
        link.href=url;link.download="Studio-processing-report.json";link.click();
        setTimeout(()=>URL.revokeObjectURL(url),30000);
      });
    }
    function enhancementActions(box,job) {
      const data=job.output.enhancement;
      if(data) {
        make("small",box,"",data.label+" · "+data.quality+" · "+data.models.map(m=>m.name).join(" + "));
        deliveryReport(box,job.output);
        if(data.original&&assets.has(data.original)){
          command(box,data.preview?"Compare sample":"Compare",()=>compare(job));
          if(active()?.asset===job.id)command(box,"Restore original",()=>replaceSource(assets.get(data.original)));
          if(active()?.asset===data.original&&!data.preview)command(box,"Use enhanced clip",()=>replaceSource(job));
        }
      } else if(queue?.enhancement&&["video","import"].includes(job.kind)) {
        command(box,"Enhance clip",()=>openExport(job));
      }
    }

    function compare(job,range=null) {
      pause();
      const original=range&&assets.get(range.clip.asset);
      const out=job.output,data=range?{}:out.enhancement,source=range?original:assets.get(data.original);
      const afterLabel=original?"Take":"Enhanced";
      if(!source)return announce("Open the project containing this source.",true);
      const modal=make("dialog",shell,"creator-review compare-video");
      modal.setAttribute("aria-label","Compare versions");
      const top=make("div",modal,"delivery-actions");
      make("h2",top,"",data.preview?"Compare sample":"Compare versions");
      command(top,"Close",()=>modal.close());
      const pair=make("div",modal,"compare-pair");
      const [left,right]=[source.output,out].map((o,i)=>{
        const panel=make("div",pair,"");
        make("strong",panel,"",(i?afterLabel:"Original")+" · "+describe(o));
        const viewport=make("div",panel,"compare-viewport");
        const video=make("video",viewport,"");
        video.muted=true;video.playsInline=true;video.preload="auto";video.src=media(o.url);
        video.setAttribute("aria-label",i?afterLabel+" video":"Original video");
        return video;
      });
      const tools=make("div",modal,"delivery-actions review-transport");
      const rate=range?.rate??out.fps, last=range?range.b-range.a-1:out.frames-1;
      const speed=range?.clip.speed??1, input=source.output;
      const replacementClip=range&&{speed:1,duration:last+1,sourceEnd:Math.min(out.frames,(last+1)*out.fps/rate)};
      const originalFrame=i=>range?sampleIndex(range.clip,range.a+i,input,rate):
        Math.min(input.frames-1,(data.preview_start||0)+Math.floor(i*input.fps/rate+1e-8));
      const takeFrame=i=>range?sampleIndex(replacementClip,i,out,rate):i;
      const timecode=make("output",tools,"compare-time");
      const display=i=>{
        slider.value=i;
        timecode.value=clock(i/rate)+"  ·  "+(i+1)+" / "+(last+1);
        slider.setAttribute("aria-valuetext","Frame "+(i+1)+" of "+(last+1));
      };
      let animation, generation=0, running=false;
      function stop(){
        ++generation;running=false;cancelAnimationFrame(animation);
        left.pause();right.pause();play.textContent="Play";
      }
      function seekBoth(frame) {
        stop();
        const i=clamp(frame,0,last);
        left.currentTime=originalFrame(i)/input.fps;
        right.currentTime=takeFrame(i)/out.fps;
        display(i);
      }
      function complete(){
        if(!running)return;
        if(loop.getAttribute("aria-pressed")==="true"&&last>0) {
          seekBoth(0);begin();
        } else seekBoth(last);
      }
      function follow(){
        if(!modal.open||!running)return;
        const i=Math.floor(right.currentTime*rate+1e-6);
        if(i>last||right.ended)return complete();
        display(i);
        const target=originalFrame(i)/input.fps;
        if(Math.abs(left.currentTime-target)>Math.max(1/input.fps,speed/rate)+.002&&!left.seeking)left.currentTime=target;
        animation=requestAnimationFrame(follow);
      }
      async function begin(){
        if(+slider.value>=last)seekBoth(0);
        const token=++generation;
        running=true;play.textContent="Pause";
        try{
          const slow=Number(reviewRate.value);
          right.playbackRate=slow;
          if(speed)left.playbackRate=speed*slow;
          // Start on the project clock even when a take uses a different fps.
          right.currentTime=Math.min(+slider.value/rate,(out.frames-1)/out.fps);
          // A secondary decoder can leave play() pending even while the
          // master advances. Enforce the selected out point independently.
          const starting=Promise.all([speed?left.play():null,right.play()]);
          animation=requestAnimationFrame(follow);
          await starting;
        }catch{
          if(token!==generation)return;
          stop();feedback.textContent="Playback unavailable. Download the files to compare.";
        }
      }
      const play=command(tools,"Play",()=>running?seekBoth(+slider.value):begin(),"primary");
      for(const [name,step] of [["Previous frame",-1],["Next frame",1]]){
        const key=command(tools,name,()=>seekBoth(+slider.value+step));
        key.setAttribute("aria-label",name);key.title=name;
        key.dataset.short=step===-1?"−1f":"+1f";
      }
      const loop=command(tools,"Loop",()=>loop.setAttribute("aria-pressed",String(loop.getAttribute("aria-pressed")!=="true")));
      loop.setAttribute("aria-pressed","false");
      const reviewRate=choices(tools,"Review speed",[[1,"1×"],[.5,"0.5×"],[.25,"0.25×"]]);
      for(const o of reviewRate.options)o.disabled=!!speed&&speed*Number(o.value)<.25;
      reviewRate.onchange=()=>{if(running){seekBoth(+slider.value);begin();}};
      const layout=choices(tools,"View",[["pair","Side by side"],["split","Split screen"],["before","Original only"],["after",afterLabel+" only"]]);
      const zoom=choices(tools,"Detail",[[1,"Fit"],[2,"2×"],[4,"4×"]]);
      const divider=field(modal,"Split position","range",50);
      Object.assign(divider,{min:0,max:100,step:1});
      divider.parentElement.hidden=true;
      const split=()=>pair.style.setProperty("--split",divider.value+"%");
      divider.oninput=split;
      layout.onchange=()=>{
        pair.classList.toggle("compare-split",layout.value==="split");
        pair.classList.toggle("compare-single",["before","after"].includes(layout.value));
        left.parentElement.parentElement.hidden=layout.value==="after";
        right.parentElement.parentElement.hidden=layout.value==="before";
        divider.parentElement.hidden=layout.value!=="split";
        split();
      };
      zoom.onchange=()=>{
        pair.classList.toggle("magnified",zoom.value!=="1");
        for(const video of [left,right]){
          video.style.transform="scale("+zoom.value+")";
          video.style.transformOrigin="50% 50%";
        }
      };
      let gesture;
      const pan=(x,y)=>{
        left.style.transformOrigin=right.style.transformOrigin=clamp(x,0,100)+"% "+clamp(y,0,100)+"%";
      };
      for(const viewport of pair.querySelectorAll(".compare-viewport")){
        viewport.onpointerdown=e=>{
          const box=viewport.getBoundingClientRect();
          const x=(e.clientX-box.left)/box.width*100;
          const near=layout.value==="split"&&(zoom.value==="1"||Math.abs(x-divider.value)*box.width/100<24);
          if(!near&&zoom.value==="1")return;
          viewport.setPointerCapture(e.pointerId);
          gesture={divider:near,x:e.clientX,y:e.clientY,origin:left.style.transformOrigin.split(" ").map(parseFloat)};
          viewport.onpointermove(e);
        };
        viewport.onlostpointercapture=()=>{gesture=null;};
        viewport.onpointermove=e=>{
          const box=viewport.getBoundingClientRect();
          const x=(e.clientX-box.left)/box.width*100,y=(e.clientY-box.top)/box.height*100;
          if(gesture?.divider){divider.value=clamp(x,0,100);split();return;}
          if(zoom.value==="1")return;
          if(gesture){
            pan(gesture.origin[0]+(gesture.x-e.clientX)/box.width*100/(zoom.value-1),
                gesture.origin[1]+(gesture.y-e.clientY)/box.height*100/(zoom.value-1));
          } else if(e.pointerType==="mouse"&&!e.buttons)pan(x,y);
        };
      }
      if(document.fullscreenEnabled)command(top,"Fullscreen",async()=>{
        try {
          if(document.fullscreenElement)await document.exitFullscreen();
          else await pair.requestFullscreen();
        } catch {feedback.textContent="Fullscreen is unavailable in this browser.";}
      });
      modal.onkeydown=e=>{
        if(e.target.closest("input,select")||e.altKey||e.ctrlKey||e.metaKey)return;
        if(e.key==="ArrowLeft"||e.key==="ArrowRight"){
          e.preventDefault();seekBoth(+slider.value+(e.key==="ArrowLeft"?-1:1));
        }else if(e.key===" "&&!e.target.closest("button,a")){e.preventDefault();play.click();}
      };
      const slider=field(modal,"Output frame","range",0);
      Object.assign(slider,{min:0,max:last,step:1});slider.oninput=()=>seekBoth(+slider.value);
      const tracking=range&&range.take.output.tracking;
      if(tracking&&tracking.minimum_support!=null){
        const detail=tracking.held_frames?
          "Skipped "+tracking.held_frames+" frames · First pause at "+clock(tracking.first_hold/rate):
          "No pauses detected";
        make("small",modal,"note","Colour tracking · "+detail+" · Lowest support "+
          Math.round(tracking.minimum_support*100)+"% · Check the edges before replacing.");
      }
      const feedback=make("p",modal,"note",range?"Selected range · "+clock(range.a/rate)+" – "+clock(range.b/rate)+" · "+(speed?speed+"× source":"Frozen source")+" · Before timeline effects":data.models.map(m=>m.name).join(" + ")+" · "+data.quality+
        " · "+Number(data.processing_seconds).toFixed(1)+" s processing · "+(out.bytes/1048576).toFixed(2)+" MiB");
      const download=make("a",modal,"download",original?"Download take":data.preview?"Download sample":"Download enhanced MP4");download.href=media(out.url,true);download.download="";
      if(!original)deliveryReport(modal,out);
      right.onended=()=>{if(right.ended)complete();};
      modal.onclose=()=>{stop();for(const video of [left,right]){video.removeAttribute("src");video.load();}modal.remove();};
      modal.showModal();seekBoth(0);
    }
    async function budget() {
      try {
        const response=await fetch(base+"/creator-budget",{credentials:"same-origin"});
        if(!response.ok)throw new Error();
        const b=await response.json();
        if(!Number.isFinite(b.instance_hourly_usd))throw new Error();
        deliveryBudget=b;
        cost.textContent="$"+b.instance_hourly_usd.toFixed(2)+"/hr · READY includes idle time";
        if(Number.isFinite(b.ready_seconds)&&Number.isFinite(b.ready_estimate_usd))
          cost.textContent+=" · "+clock(b.ready_seconds).split(".")[0]+" · ≈ $"+b.ready_estimate_usd.toFixed(3);
      } catch {deliveryBudget=null;cost.textContent="Rate unavailable · READY time is billed";}
    }
    void budget(); setInterval(()=>{if(!document.hidden)void budget();},30000);
    window.addEventListener("keydown",event=>{
      if(event.defaultPrevented||event.target.closest("input,textarea,select,button,a,[contenteditable]")||document.querySelector("dialog[open]")||!doc())return;
      const mod=event.ctrlKey||event.metaKey;
      const shortcut=mod?{z:()=>event.shiftKey?history(redo,undo):history(undo,redo),y:()=>history(redo,undo),c:copy,
        v:()=>paste(),x:()=>{copy();remove(false);}}:
        {" ":toggle,s:split,arrowleft:()=>seek(tick-1),arrowright:()=>seek(tick+1),delete:()=>remove(false)};
      const fn=shortcut[event.key.toLowerCase()];
      if(!event.altKey&&fn&&(!mod||!["x","c","v"].includes(event.key.toLowerCase())||active()||clipboard)){
        event.preventDefault();fn();
      }
    });
    new ResizeObserver(drawTracks).observe(scroll);
    return {sync,remember,add,next,reference,narration,pane,queue(snapshot){
      const refresh=JSON.stringify(queue?.projects)!==JSON.stringify(snapshot.projects);
      const toolsChanged=queue?.retiming!==snapshot.retiming||queue?.reframe!==snapshot.reframe;
      queue=snapshot;
      const offered=snapshot.video_tools?.clip_profiles||{};
      if(JSON.stringify(offered)!==JSON.stringify(profilesHD)){
        const previous=renderMode.value;
        profilesHD=offered;
        renderMode.replaceChildren(option("","Standard"),...Object.values(offered).map(p=>option(p.id,p.title)));
        if(profilesHD[previous])renderMode.value=previous;
        if(model)generationType();
        if(previous&&!profilesHD[previous])announce("That render mode is no longer available. Review the current options.",true);
      }
      $("vs-director-mode").classList.toggle("hidden",!caps.local_storyboard||!snapshot.video_tools?.auto_assemble);
      const limit=snapshot.video_tools?.variants||1;
      if(variants.options.length!==limit){
        variants.replaceChildren(...Array.from({length:limit},(_,i)=>option(i+1,i?i+1+" takes":"One take")));
        variants.parentElement.hidden=limit<=1;
      }
      const total=snapshot.jobs.filter(j=>["queued","preparing","generating","encoding"].includes(j.state)).length;
      tabs.get("Queue")[1].dataset.count=total||"";
      progress(snapshot);
      if(currentPane==="Edit")refreshEdit();
      if(refresh&&currentPane==="Projects")recentProjects();
      snapshot.jobs.slice().reverse().forEach(remember);
      checkLocal(snapshot);
      // The selected clip can be restored before its first capability snapshot.
      // Do not rebuild focused controls on ordinary progress polls.
      if(toolsChanged&&active()?.asset)controls();
      for(const item of snapshot.jobs)if(item.error||item.state==="cancelled"||item.placement_notice)pendingInserts.delete(item.id);
      if (currentPane==="Media" && !(grid.contains(document.activeElement)||[...grid.querySelectorAll("audio")].some(a=>!a.paused))) list();
      const last=snapshot.jobs.find(j=>j.placement_notice||j.error);
      if(last&&last.id!==lastMark) {lastMark=last.id;detail.textContent=last.placement_notice||last.error;}
    }};
  }
  window.mountCreatorEditor=mount;
})();
