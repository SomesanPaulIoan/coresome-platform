import { useEffect, useState } from "react";
import { useRouter } from "../router";

// Present only after policy activation on the server. No storage, identifiers, full referrers or free text.
const permitted = !!document.querySelector('meta[name="optional-measurement"][content="ask"]')
  && navigator.doNotTrack !== "1" && !(navigator as Navigator & {globalPrivacyControl?:boolean}).globalPrivacyControl;
const channel = new URLSearchParams(location.search).get("utm_source")?.toLowerCase();
const source = channel && ["linkedin","search","referral"].includes(channel) ? channel : "";
function count(event:string) {
  void fetch("/api/v1/public/interaction",{method:"POST",credentials:"omit",headers:{"Content-Type":"application/json"},
    keepalive:true,referrerPolicy:"no-referrer",body:JSON.stringify({event,channel:source,consent:true})}).catch(()=>{});
}
export function Measurement() {
  const {pathname}=useRouter();
  const [yes,accept]=useState(false);
  const scope=permitted && (["/","/showcase","/gpu-cloud","/pricing","/apps/video"].includes(pathname)||pathname.startsWith("/showcase/"));
  useEffect(()=>{
    if(!scope||!yes)return;
    if(pathname==="/") count("home");
    if(pathname==="/pricing") count("pricing");
    if(pathname.startsWith("/showcase/")) count("project");
    function click(e:MouseEvent){
      if(!(e.target instanceof Element))return;
      const path=e.target.closest("a")?.getAttribute("href");
      if(path==="/apps/video") count("studio");
      if(path==="/gpus"||path==="/gpu-cloud") count("cloud");
    }
    function playback(e:Event){if(e.target instanceof HTMLVideoElement && e.target.controls)count("video");}
    document.addEventListener("click",click);
    document.addEventListener("play",playback,true);
    return ()=>{document.removeEventListener("click",click);document.removeEventListener("play",playback,true);};
  },[scope,yes,pathname]);
  return scope?<aside className="container" aria-label="Optional measurement"><label>
    <input type="checkbox" checked={yes} onChange={e=>accept(e.target.checked)}/> Allow aggregate page, campaign source, video and product click counts for this tab until reload. Clear this box to stop.
  </label></aside>:null;
}
