import { useEffect, useState } from "react";
import { api } from "../api";
import { Button, Card, Notice } from "../components";
import { ProjectView, type Project } from "./Gallery";
import { useApi } from "../hooks";

import Applications from "./Applications";

type Overview = {
  sources:{source:string;requests:number;verified:number;invitations:number;redeemed:number}[];
  measurement:boolean; events:{event:string;channel:string;hits:number}[];
};
const leads="/api/v1/admin/early-access";
const portfolio="/api/v1/admin/showcase";
const errorText = (error:unknown) => error instanceof Error ? error.message : "The action failed.";

function Conversions() {
  const [data,setData] = useState<Overview>();
  const [error,warn] = useState("");
  useEffect(()=>{
    const controller=new AbortController();
    void api<Overview>(leads+"/search",{method:"POST",body:{},signal:controller.signal})
      .then(setData).catch(e=>{if(!controller.signal.aborted)warn(errorText(e));});
    return ()=>controller.abort();
  },[]);
  if(!data) return <p role="status">{error||"Loading access requests…"}</p>;
  return <div className="discovery-admin"><Card>
    <h2>Request conversions</h2><p>Retained requests, including historical referral sources. Counts fall when records expire or are withdrawn.</p>
    <div className="owner-scroll"><table><thead><tr>{["Source","Requests","Verified","Invitations","Redeemed"].map(x=><th key={x}>{x}</th>)}</tr></thead>
      <tbody>{data.sources.map(s=><tr key={s.source}><td>{s.source||"Unspecified"}</td><td>{s.requests}</td><td>{s.verified}</td><td>{s.invitations}</td><td>{s.redeemed}</td></tr>)}</tbody></table></div>
      {!data.sources.length && <p>No requests yet.</p>}</Card>
    <Card><h2>Public interactions</h2>{data.measurement ?
      <><p>Consented events over the last 30 days. Counts are interactions, not unique visitors.</p>
        {data.events.map(e=><p key={e.channel+e.event}>{e.event} · {e.channel||"direct"} · {e.hits}</p>)}</> :
      <p>Optional measurement is off. No visitor tracking or campaign cookies are active.</p>}</Card></div>;
}

type Book = {projects:{project:Project;revision:number;live:boolean}[];media:Record<string,Project>;categories:string[];products:string[];limits:Record<string,number>};
const blank={slug:"",media:"ridge",category:"Video",product:"/apps/video"};
const fieldNames:Record<string,string>={native:"Native canvas",export:"Export resolution",generation:"Generation time",rental:"Total READY time",cost:"Verified rental-equivalent cost",provenance:"Public provenance",prompt:"Approved prompt"};
function GalleryAdmin() {
  const book=useApi<Book>(portfolio);
  const [p,edit]=useState<Project>(blank);
  const [revision,setRevision]=useState(0);
  const [editing,lockSlug]=useState(false);
  const [saved,save]=useState(false);
  const [preview,show]=useState(false);
  const [rights,attest]=useState(false);
  const [error,warn]=useState("");
  const [busy,wait]=useState(false);
  const [message,tell]=useState("");
  function open(project:Project=blank,v=0){edit(project);lockSlug(project!==blank);setRevision(v);save(project!==blank);attest(false);show(false);warn("");tell("");}
  function update(key:string,value:string){edit({...p,[key]:value});save(false);attest(false);tell("");}
  const data=book.data;
  if(!data) return <p>{book.error?.message||"Loading showcase…"}</p>;
  async function send(action:string){
    wait(true);warn("");tell("");
    try{
      const response=await api<Book>(portfolio,{method:"POST",body:{action,slug:p.slug,revision,rights_confirmed:rights,project:action==="save"?p:undefined}});
      book.setData(response);
      const item=response.projects.find(x=>x.project.slug===p.slug)!;
      open(item.project,item.revision);
      tell(action==="save"?"Draft saved privately.":action==="publish"?"Project published.":"Project removed from the gallery.");
    }catch(e){warn(errorText(e));}finally{wait(false);}
  }
  const live=data.projects.some(item=>item.project.slug===p.slug && item.live);
  return <fieldset className="discovery-admin" aria-label="Showcase editor" disabled={busy} aria-busy={busy}><div className="owner-columns"><Card>
    <Button onClick={()=>open()}>New project</Button>
    {data.projects.map(item=><button className="owner-item" key={item.project.slug} aria-pressed={p.slug===item.project.slug}
      onClick={()=>open(item.project,item.revision)}><strong>{item.project.title}</strong><small>{item.live?"Published":"Private"} · {item.project.category}</small></button>)}
  </Card><Card><h2>{p.title||"New showcase project"}</h2>
    <p>Choose only reviewed media from the public library. Saving edits does not change the published version. Removing an entry leaves the original public benchmark available.</p>
    <label>Public slug<input disabled={editing} value={p.slug} maxLength={64} onChange={e=>update("slug",e.target.value)}/></label>
    {(["category","media","product"] as const).map(key=><label key={key}>{key==="media"?"Approved media":key==="category"?"Category":"Destination"}<select value={p[key]} onChange={e=>update(key,e.target.value)}>
      {(key==="media"?Object.keys(data.media):key==="category"?data.categories:data.products).map(v=><option value={v} key={v}>{key==="media"?data.media[v].alt:v}</option>)}</select></label>)}
    <div className="form-two">{["title","description","models","hardware","native","export","duration","generation","rental","cost","settings","prompt","provenance"].map(k=>{
      const limit=data.limits[k];
      const Field=limit>200?"textarea":"input";
      return <label key={k}>{fieldNames[k]||k.charAt(0).toUpperCase()+k.slice(1)}
        <Field maxLength={limit} value={p[k]??""} onChange={e=>update(k,e.target.value)}/></label>;
    })}</div>
    <div className="owner-actions"><Button disabled={busy} onClick={()=>send("save")}>Save draft</Button>
      <Button variant="secondary" onClick={()=>show(!preview)}>{preview?"Close preview":"Preview draft"}</Button>
      {live&&<Button variant="danger" disabled={busy||!saved} onClick={()=>send("unpublish")}>Unpublish</Button>}</div>
    {preview&&<div className="home owner-preview"><ProjectView key={p.media} p={{...p,...data.media[p.media]}} preview/></div>}
    <label className="owner-rights"><input type="checkbox" checked={rights} disabled={!saved} onChange={e=>attest(e.target.checked)}/>I verified the measurements, provenance, publication rights and public copy.</label>
    <Button disabled={busy||!rights||!saved} onClick={()=>send("publish")}>Publish project</Button>
    {error&&<Notice tone="danger">{error}</Notice>}<p role="status">{message}</p>
  </Card></div></fieldset>;
}
export default function Owner({tab}:{tab:string}) {
  return tab==="showcase"?<GalleryAdmin/>:tab==="conversions"?<Conversions/>:<Applications/>;
}
