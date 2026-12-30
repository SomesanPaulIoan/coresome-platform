import { useEffect, useRef, useState } from "react";
import {
  ArrowUpRight, BadgeCheck, Check, ChevronDown, ChevronLeft, ChevronRight, CircleCheck,
  CircleDollarSign, Clock3, Copy, Ellipsis, Eye, Gift, Inbox, Mail, MailCheck, RefreshCw,
  Search, Send, Settings2, ShieldCheck, StickyNote, Trash2, UserRound, X
} from "lucide-react";
import { api, formatUsd } from "../api";
import { Button, Modal, Notice } from "../components";
import { Link } from "../router";
import "./applications.css";

const endpoint = "/api/v1/admin/early-access";
const settings = "/admin?tab=promotions&settings=founding-beta-001";
const labels = {
  ready:"Ready for approval", new:"Awaiting email verification", queued:"Invitation queued",
  sent:"Invitation sent", failed:"Email needs attention", registered:"Awaiting activation",
  activated:"Account activated", redeemed:"Welcome credit redeemed", existing:"Already registered",
  declined:"Declined", expired:"Expired", revoked:"Invitation revoked", withdrawn:"Withdrawn",
};
type Lead = {
  id:string; revision:number; email:string|null; name:string; notes:string; project:string;
  purpose:string; requirements:string; created_at:number; verified_at:number|null; stage:keyof typeof labels; state:string;
  mail_status:string|null; invitation_expires:number|null; revoked_at:number|null; used_at:number|null;
  account_id:string|null; account_role:string|null; account_verified:number|null; account_status:string|null;
  granted_at:number|null; grant_revoked:number|null; has_other_invite:boolean;
};
type Overview = {
  requests:Lead[]; count:number; totals:Record<string,number>;
  budget:{reason:string;slots:number;remaining_usd:number|null};
};
type Preview = {subject:string;html:string};
const actions:Record<string,string> = {declined:"Decline request",withdrawn:"Mark withdrawn",delete:"Delete request",revoke:"Revoke invitation"};
const date = (value:number, time=false) => new Date(value*1000).toLocaleString("en-GB",{
  day:"numeric",month:"short",year:"numeric",...(time?{hour:"2-digit",minute:"2-digit"}:{})
});
const stageLabel = (r:Lead) => r.stage==="existing" ? r.has_other_invite?"Invitation pending":r.account_role==="admin"?"Administrator":"Existing customer" : labels[r.stage];
const initials = (r:Lead) => r.name.trim().split(/\s+/).slice(0,2).map(n=>n[0]).join("").toUpperCase();
const issue = (e:unknown) => e instanceof Error ? e.message : "The request failed. Please try again.";
const mailStatus:Record<string,string> = {
  FAILED:"Sending failed. Retry with the same invitation.",
  DELIVERY_UNCERTAIN:"Delivery is uncertain. Check with the applicant before resending.",
  PENDING_CREDENTIALS:"Mail service unavailable. The invitation is queued until service resumes.",
  CANCELLED:"The last email was cancelled.",
};

export default function Applications() {
  const [data,setData] = useState<Overview>();
  const [selected,select] = useState("");
  const [draft,setDraft] = useState("");
  const [query,filter] = useState({q:"",state:"",offset:0});
  const [notes,note] = useState("");
  const [confirm,ask] = useState("");
  const [preview,show] = useState<Preview>();
  const [message,tell] = useState("");
  const [error,warn] = useState("");
  const [busy,wait] = useState(false);
  const [refreshing,refresh]=useState(false);
  const seq=useRef(0);
  const detail=useRef<HTMLElement>(null);
  const menu=useRef<HTMLDetailsElement>(null);
  const r=data?.requests.find(item=>item.id===selected);
  function open(row?:Lead) {
    select(row?.id??"");note(row?.notes??"");ask("");show(undefined);
    if(menu.current)menu.current.open=false;
  }
  async function load(id="",background=false) {
    const run=++seq.current;
    if(!background)refresh(true);
    try {
      const result=await api<Overview>(endpoint+"/search",{method:"POST",body:{...query,offset:String(query.offset)},allowMfaStepUp:!background});
      if(run!==seq.current)return;
      setData(result);
      const next=result.requests.find(item=>item.id===id)??result.requests[0];
      if(!background||next?.id!==id)open(next);
      if(!background)warn("");
      else if(next?.stage!==r?.stage)tell("");
    } catch(e){if(run===seq.current&&!background)warn(issue(e));}
    finally{if(run===seq.current)refresh(false);}
  }
  useEffect(()=>{
    const active=document.querySelector<HTMLElement>(".ea-page .tabs .active");
    const tabs=active?.parentElement;
    const narrow=window.matchMedia("(max-width:839px)");
    function revealTab(){
      if(active && tabs && narrow.matches)
        tabs.scrollLeft+=active.getBoundingClientRect().left-tabs.getBoundingClientRect().left-12;
    }
    revealTab();
    narrow.addEventListener("change",revealTab);
    return ()=>narrow.removeEventListener("change",revealTab);
  },[]);
  useEffect(()=>{tell("");void load();return ()=>{seq.current++;};},[query]);
  useEffect(()=>{
    if(!r||busy||refreshing||confirm||preview||!["queued","sent","registered","failed"].includes(r.stage))return;
    const timer=setInterval(()=>{if(!document.hidden)void load(r.id,true);},r.stage==="queued"?4500:20000);
    return ()=>clearInterval(timer);
  },[query,r?.id,r?.stage,refreshing,busy,confirm,preview]);
  async function change(action:string) {
    if(!r||busy||refreshing)return;
    if(menu.current)menu.current.open=false;
    if(actions[action]&&confirm!==action){ask(action);return;}
    seq.current++;wait(true);warn("");tell("");ask("");
    try {
      const response=await api<Preview & {link?:string;already_processed?:boolean}>(endpoint,
        {method:"POST",body:{id:r.id,revision:r.revision,action,...(action==="notes"?{notes}:{})}});
      if(action==="preview"){show(response);return;}
      if(action==="copy"){
        if(!response.link)throw new Error("Invitation unavailable.");
        try{await navigator.clipboard.writeText(response.link);}
        catch{throw new Error("Allow clipboard access to copy this private invitation.");}
        tell("Private invitation copied. Share it only with this applicant.");return;
      }
      await load(r.id);
      tell(response.already_processed?"Already approved. No second invitation was created.":
        action==="approve"?"Approved. Invitation queued.":action==="resend"?"Invitation queued again.":
        action==="notes"?"Note saved.":action==="revoke"?"Invitation revoked.":action==="delete"?"Request deleted.":"Request updated.");
    } catch(e){warn(issue(e));}
    finally{wait(false);}
  }
  if(!data)return error?<Notice tone="danger">{error} <button onClick={()=>load()}>Retry</button></Notice>:<p role="status">Loading applications…</p>;
  const {budget,totals}=data;
  const queuedNotice=message==="Approved. Invitation queued."||message==="Invitation queued again.";
  const project=r&&[r.project,r.requirements,r.purpose].filter(Boolean).join("\n");
  const live=r&&["sent","queued","failed"].includes(r.stage);
  const customer=r?.account_id&&r.account_role==="customer";
  const invitation=r?.used_at?"Accepted":r?.stage==="revoked"?"Revoked":r?.stage==="expired"?"Expired":r?.stage==="sent"?"Sent":
    r?.stage==="failed"?"Needs attention":r?.stage==="queued"?"Queued":r?.has_other_invite?"Already pending":"Not issued";
  const credit=r?.grant_revoked?"Reversed":r?.granted_at?"$10 redeemed":r?.stage==="existing"?"Not eligible":
    live||r?.stage==="registered"?"$10 reserved":"Not granted";
  const stats=[
    {name:"Ready for approval",value:totals.ready||0,icon:Inbox},
    {name:"Awaiting verification",value:totals.new||0,icon:Clock3},
    {name:"Invitations open",value:(totals.queued||0)+(totals.sent||0)+(totals.failed||0),icon:Mail},
    {name:"Credits redeemed",value:totals.redeemed||0,icon:Gift},
  ];
  return <fieldset className="ea" aria-label="Early access requests" disabled={busy||refreshing} aria-busy={busy||refreshing}>
    <div className="ea-stats">{stats.map(({name,value,icon:Icon})=><div key={name}><span><Icon size={16}/>{name}</span><strong>{value}</strong></div>)}</div>
    <div className={'ea-budget'+(budget.reason?' limited':'')}><CircleDollarSign size={19}/>
      <div><b>{budget.remaining_usd===null?"Budget not set":formatUsd(budget.remaining_usd,2)+" available"}</b>
      <span>{budget.slots} more $10 {budget.slots===1?"invitation":"invitations"}</span>
      {budget.reason&&<p>{budget.reason}</p>}</div>
      <Link to={settings}><Settings2 size={15}/>Campaign settings</Link>
    </div>
    <form className="ea-tools" onSubmit={e=>{e.preventDefault();filter({...query,q:draft,offset:0});}}>
      <div><Search size={16}/><input aria-label="Search requests" type="search" maxLength={100} placeholder="Search name or email" value={draft} onChange={e=>setDraft(e.target.value)}/></div>
      <select aria-label="Filter by status" value={query.state} onChange={e=>filter({q:draft,state:e.target.value,offset:0})}>
        <option value="">All statuses</option>{Object.entries(labels).map(([v,label])=><option key={v} value={v}>{v==="existing"?"Existing accounts or invitations":label}</option>)}</select>
      <Button type="submit" variant="secondary" size="sm">Search</Button>
      <button type="button" className="ea-icon" aria-label="Refresh applications" onClick={()=>load(selected)}><RefreshCw size={16}/></button>
    </form>
    {error&&<Notice tone="danger">{error}</Notice>}
    <div className="ea-grid">
      <section className="ea-list">
        <header><h2>Applications <small>{data.count}</small></h2><span>Ready first</span></header>
        <div className="ea-rows">{data.requests.map(i=><button type="button" className="ea-row" key={i.id} aria-pressed={i.id===selected}
          onClick={()=>{seq.current++;open(i);tell("");warn("");if(innerWidth<840)requestAnimationFrame(()=>detail.current?.scrollIntoView({block:"start"}));}}>
          <span className="ea-avatar">{initials(i)||<UserRound size={15}/>}</span>
          <span><b>{i.name||"Details removed"}</b><span>{i.email}</span><small data-stage={i.stage}>{stageLabel(i)}</small></span>
          <time>{date(i.created_at).slice(0,-5)}</time>
        </button>)}</div>
        {!data.count&&<div className="ea-empty"><Inbox/>No matching applications</div>}
        {(query.offset>0||query.offset+50<data.count)&&<footer>
          <button disabled={!query.offset} onClick={()=>filter({...query,offset:query.offset-50})}><ChevronLeft/>Previous</button>
          <button disabled={query.offset+50>=data.count} onClick={()=>filter({...query,offset:query.offset+50})}>Next<ChevronRight/></button>
        </footer>}
      </section>
      {r?<section className="ea-detail" ref={detail} key={r.id}>
        <header><span className="ea-avatar">{initials(r)||<UserRound/>}</span><div><h2>{r.name||"Withdrawn request"}</h2>
          {r.email&&<a href={"mailto:"+encodeURIComponent(r.email)}>{r.email}</a>}</div>
          <details className="ea-menu" ref={menu} onKeyDown={e=>{if(e.key==="Escape")e.currentTarget.open=false}}>
            <summary aria-label="More actions" className="ea-icon"><Ellipsis size={18}/></summary><div>
              {["ready","existing"].includes(r.stage)&&r.state!=="invited"&&r.verified_at&&<button onClick={()=>change("declined")}><X/>Decline request</button>}
              {live&&<button onClick={()=>change("revoke")}><X/>Revoke invitation</button>}
              {r.state!=="withdrawn"&&<button onClick={()=>change("withdrawn")}><UserRound/>Mark withdrawn</button>}
              <button onClick={()=>change("delete")}><Trash2/>Delete request</button>
            </div>
          </details>
        </header>
        <div className="ea-meta"><small data-stage={r.stage}>{stageLabel(r)}</small><span>Applied {date(r.created_at,true)}</span></div>
        {message&&(!queuedNotice||r.stage==="queued"||r.stage==="sent")&&<div className="ea-feedback" role="status"><Check size={16}/>{queuedNotice&&r.stage==="sent"?"Invitation sent to the mail server.":message}</div>}
        {project&&<div className="ea-project"><h3>What they want to build</h3><p>{project}</p></div>}
        {r.state!=="withdrawn"&&<>
          <dl>{([
            [ShieldCheck,"Email",r.verified_at?"Verified":"Awaiting verification"],
            [MailCheck,"Invitation",invitation],
            [BadgeCheck,"Account",r.account_role==="admin"?"Administrator":r.account_status&&r.account_status!=="APPROVED"?r.account_status:r.account_verified?"Activated":r.account_id?"Awaiting activation":"Not created"],
            [Gift,"Welcome credit",credit],
          ] as const).map(([Icon,label,value])=><div key={label}><dt><Icon size={16}/>{label}</dt><dd>{value}</dd></div>)}</dl>
          {r.stage==="existing"&&<p className="ea-hint">{r.has_other_invite?"An invitation already exists for this address.":"The welcome offer is available only to new customers."}</p>}
          {live&&r.invitation_expires&&<p className="ea-hint">Expires {date(r.invitation_expires,true)} · {r.stage==="sent"?"Accepted by the mail server. Inbox delivery is unconfirmed.":r.stage==="failed"?mailStatus[r.mail_status||""]:"Waiting for the mail service."}</p>}
          {r.stage==="ready"&&<Button disabled={!budget.slots||busy} onClick={()=>change("approve")}><Send size={16}/>Approve &amp; send invitation</Button>}
          {r.stage==="ready"&&!budget.slots&&<Link to={settings}>Review campaign limits <ArrowUpRight size={14}/></Link>}
          <div className="ea-links">
            {live&&<><button disabled={r.stage==="queued"||r.mail_status==="PENDING_CREDENTIALS"} onClick={()=>change("resend")}><RefreshCw/>Resend invitation</button>
              <button onClick={()=>change("copy")}><Copy/>Copy invitation link</button></>}
            {!!r.verified_at&&<button onClick={()=>change("preview")}><Eye/>Preview welcome email</button>}
            {customer&&<Link to={"/admin?tab=accounts&customer="+encodeURIComponent(r.account_id!)}>View customer account <ArrowUpRight/></Link>}
          </div>
          <details className="ea-notes"><summary><StickyNote size={15}/>Internal notes {r.notes&&<CircleCheck size={14}/>}<ChevronDown size={16}/></summary>
            <textarea maxLength={1000} rows={3} aria-label="Internal review notes" placeholder="Add a private note…" value={notes} onChange={e=>note(e.target.value)}/>
            <Button size="sm" variant="secondary" disabled={notes===r.notes} onClick={()=>change("notes")}>Save note</Button>
          </details>
        </>}
      </section>:<div className="ea-empty">{message||"Select an application to see its details."}</div>}
    </div>
    <Modal open={!!confirm} onClose={()=>ask("")} title={actions[confirm]+"?"}
      description={confirm==="declined"?"This request will leave the approval queue.":confirm==="revoke"?"The invitation link will stop working and its reserved credit will be released.":"Remove the request details and cancel any unused invitation. Existing accounts and ledger entries are preserved."}
      footer={<><Button variant="secondary" onClick={()=>ask("")}>Cancel</Button><Button variant="danger" onClick={()=>change(confirm)}>Confirm action</Button></>}/>
    <Modal open={!!preview} size="wide" title="Welcome email preview" description={preview?.subject} onClose={()=>show(undefined)}>
      {preview&&<iframe sandbox="" className="ea-preview" title="Welcome email" srcDoc={preview.html}/>}
    </Modal>
  </fieldset>;
}
