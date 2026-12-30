import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import { Button, Card, Notice } from "../components";
import { ProjectView, type Project } from "./Gallery";
import { useApi } from "../hooks";

// Read historical requests without asking new customers for these fields.
const profiles: Record<string,string> = {
  developer:"Independent AI developer", researcher:"Machine learning researcher", startup:"AI startup",
  software:"Software development company", inference:"Professional inference customer", training:"AI training customer",
  creator:"Creator, agency or filmmaker", other:"Other",
};
const purposes: Record<string,string> = {video:"AI video and creative production",image:"Image generation",
  inference:"LLM inference",training:"Model training",development:"GPU development",other:"Other"};

type Lead = {
  id:string; revision:number; email:string|null; name:string; profile:string; purpose:string; company:string;
  notes:string; requirements:string; project:string; source:string; state:string; mail_status:string|null;
  created_at:number; duplicate_count:number; used_at:number|null; revoked_at:number|null; invitation_expires:number|null;
};
type Overview = {
  requests:Lead[];count:number; totals:Record<string,number>; campaigns:{id:string;name:string;slots:number}[];
  sources:{source:string;requests:number;verified:number;invitations:number;redeemed:number}[];
  measurement:boolean; events:{event:string;channel:string;hits:number}[];
};
const leads="/api/v1/admin/early-access";
const portfolio="/api/v1/admin/showcase";
const statusNames:Record<string,string> = {new:"Awaiting email",verified:"Verified",review:"Under review",approved:"Approved",invited:"Invited",declined:"Declined",withdrawn:"Withdrawn"};
const errorText = (error:unknown) => error instanceof Error ? error.message : "The action failed.";

function EarlyAdmin({report}:{report:boolean}) {
  const [data,setData] = useState<Overview>();
  const [selected,select] = useState("");
  const [draft,setDraft] = useState("");
  const [query,filter] = useState({q:"",state:"",offset:0});
  const [notes,note] = useState("");
  const [campaign,choose] = useState("");
  const [confirm,ask] = useState("");
  const [message,tell] = useState("");
  const [error,warn] = useState("");
  const [busy,wait] = useState(false);
  const [refreshing,refresh]=useState(false);
  const seq=useRef(0);
  function open(r?:Lead) {select(r?.id??"");note(r?.notes??"");choose("");ask("");}
  async function load(id="") {
    const run=++seq.current;
    refresh(true);
    try {
      const result=await api<Overview>(leads+"/search",{method:"POST",body:{...query,offset:String(query.offset)}});
      if (run!==seq.current) return;
      setData(result);open(result.requests.find(r=>r.id===id)??result.requests[0]);warn("");
    } catch (e) {if(run===seq.current) warn(errorText(e));}
    finally {if(run===seq.current) refresh(false);}
  }
  useEffect(()=>{void load();return ()=>{seq.current++;};},[query]);
  const current=data?.requests.find(r=>r.id===selected);
  async function change(action:string) {
    if(!current||busy||refreshing) return;
    if(["invited","approved","withdrawn","delete","declined"].includes(action)&&confirm!==action){ask(action);return;}
    wait(true);warn("");tell("");
    try {
      await api(leads,{method:"POST",body:{id:current.id,revision:current.revision,action,notes,campaign,authorize_campaign:confirm==="invited"}});
      tell(action==="invited"?"Invitation created and queued for delivery.":"Request updated.");
      await load(current.id);
    } catch(e){warn(errorText(e));}
    finally{wait(false);ask("");}
  }
  if(!data) return <p role="status">{error||"Loading access requests…"}</p>;
  if(report) return <div className="discovery-admin"><Card>
    <h2>Request conversions</h2><p>Retained requests, including historical referral sources. Counts fall when records expire or are withdrawn.</p>
    <div className="owner-scroll"><table><thead><tr>{["Source","Requests","Verified","Invitations","Redeemed"].map(x=><th key={x}>{x}</th>)}</tr></thead>
      <tbody>{data.sources.map(s=><tr key={s.source}><td>{s.source||"Unspecified"}</td><td>{s.requests}</td><td>{s.verified}</td><td>{s.invitations}</td><td>{s.redeemed}</td></tr>)}</tbody></table></div>
      {!data.sources.length && <p>No requests yet.</p>}</Card>
    <Card><h2>Public interactions</h2>{data.measurement ?
      <><p>Consented events over the last 30 days. Counts are interactions, not unique visitors.</p>
        {data.events.map(e=><p key={e.channel+e.event}>{e.event} · {e.channel||"direct"} · {e.hits}</p>)}</> :
      <p>Optional measurement is off. No visitor tracking or campaign cookies are active.</p>}</Card></div>;
  const r=current;
  return <fieldset className="discovery-admin" aria-label="Early access requests" disabled={busy||refreshing} aria-busy={busy||refreshing}>
    <Card><div className="owner-actions">{Object.entries(statusNames).map(([v,label])=><span key={v}>{label} <strong>{data.totals[v]??0}</strong></span>)}</div>
      <form className="owner-actions" onSubmit={e=>{e.preventDefault();filter({...query,q:draft,offset:0});}}>
        <input aria-label="Search requests" maxLength={100} placeholder="Name, company or email" value={draft} onChange={e=>setDraft(e.target.value)}/>
        <select aria-label="Filter by status" value={query.state} onChange={e=>filter({q:draft,state:e.target.value,offset:0})}>
          <option value="">All statuses</option>{Object.entries(statusNames).map(([v,label])=><option key={v} value={v}>{label}</option>)}</select>
        <Button type="submit">Search</Button><Button type="button" variant="secondary" onClick={()=>load(selected)}>Refresh</Button>
      </form></Card>
    {error&&<Notice tone="danger">{error}</Notice>}{message&&<p role="status">{message}</p>}
    <div className="owner-columns"><Card>
      <h2>{data.count} {data.count===1?"request":"requests"}</h2>
      {data.requests.map(i=><button className="owner-item" key={i.id} aria-pressed={i.id===selected} onClick={()=>{open(i);tell("");warn("");}}>
        <strong>{i.name||"Details removed"}</strong>{i.email}<small>{statusNames[i.state]} · {new Date(i.created_at*1000).toISOString().slice(0,10)}</small></button>)}
      <div className="owner-actions">{query.offset>0&&<Button onClick={()=>filter({...query,offset:query.offset-50})}>Previous</Button>}
        {query.offset+50<data.count&&<Button onClick={()=>filter({...query,offset:query.offset+50})}>Next</Button>}</div>
    </Card>
    {r&&<Card><h2>{r.name||"Withdrawn request"}</h2><p>{r.email} {r.company}</p>
      <p>{statusNames[r.state]} · {r.duplicate_count} duplicate submissions</p>
      {r.state!=="withdrawn"&&<>{r.purpose&&<h3>{purposes[r.purpose]}</h3>}
        {(r.profile||r.requirements)&&<p>{profiles[r.profile]} {r.requirements}</p>}
        {r.project&&<p>{r.project}</p>}
        <p>Source · {r.source||"Unspecified"} · Mail · {r.mail_status||"No delivery"}</p>
        {r.invitation_expires&&<p>{r.used_at?"Redeemed":r.revoked_at?"Revoked":r.invitation_expires*1000<Date.now()?"Expired":"Awaiting redemption"}</p>}
        <label>Internal review notes<textarea maxLength={1000} rows={3} value={notes} onChange={e=>note(e.target.value)}/></label>
        {["review","approved"].includes(r.state) && !data.campaigns.length && <Notice tone="info">
          No funded invitations available. Check activation, redemption controls and the face-value limit in Promotions.
        </Notice>}
        <div className="owner-actions"><Button disabled={busy} onClick={()=>change("notes")} variant="secondary">Save notes</Button>
          {r.state==="verified"&&<Button onClick={()=>change("review")}>Start review</Button>}
          {r.state==="review"&&<Button disabled={!data.campaigns.length} onClick={()=>change("approved")}>Approve request</Button>}
          {["verified","review","approved"].includes(r.state)&&<Button variant="secondary" onClick={()=>change("declined")}>Decline</Button>}
        </div>
        {r.state==="approved"&&<><label>Invitation campaign<select value={campaign} onChange={e=>{choose(e.target.value);ask("");}}>
          <option value="">Choose an active campaign</option>{data.campaigns.map(c=><option key={c.id} value={c.id}>{c.name} · {c.slots} available</option>)}</select></label>
          <p>Authorize one $10 grant for this new customer. The credit becomes available when they redeem the invitation and verify their account email.</p>
          <Button disabled={!campaign||busy} onClick={()=>change("invited")}>Issue invitation</Button></>}
        <hr/></>}
      <div className="owner-actions">{r.state!=="withdrawn"&&<Button variant="secondary" onClick={()=>change("withdrawn")}>Mark withdrawn</Button>}
        <Button variant="danger" onClick={()=>change("delete")}>Delete request</Button></div>
      {confirm&&<div className="owner-confirm" role="group" aria-label="Confirm action">
        <p>{confirm==="invited"?"Authorize the $10 campaign terms and email this applicant a seven-day invitation?":confirm==="approved"?"Email approval? No invitation, credit or account is created.":confirm==="declined"?"Decline this request?":"Remove these details and revoke any unused invitation? This cannot be undone."}</p>
        <div className="owner-actions"><Button disabled={busy} onClick={()=>change(confirm)}>Confirm action</Button><Button variant="secondary" onClick={()=>ask("")}>Cancel</Button></div>
      </div>}
    </Card>}</div>
  </fieldset>;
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
  return tab==="showcase"?<GalleryAdmin/>:<EarlyAdmin report={tab==="conversions"}/>;
}
