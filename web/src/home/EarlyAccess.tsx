import { useEffect, useRef, useState, type FormEvent } from "react";
import { ArrowRight, CheckCircle2, ChevronDown, MailCheck, ShieldCheck } from "lucide-react";
import { Link } from "../router";
import { api, ApiError } from "../api";
import { useApi } from "../hooks";
import "./welcome.css";

const endpoint = "/api/v1/public/early-access";
const terms = "/legal/en/promotional-credit-invitation-terms";

// A lightweight contour drawing echoes the mountain ridge on the homepage.
function Ridge() {
  return <div className="welcome-ridge" aria-hidden="true"><svg viewBox="0 0 1000 300" preserveAspectRatio="none">
    <defs>
      <linearGradient id="ridge-light" x1="0" x2="1" y1="0" y2="0">
        <stop stopColor="#1763fa"/><stop offset=".23" stopColor="#2b86ff"/>
        <stop offset=".43" stopColor="#58bfff"/><stop offset=".66" stopColor="#1763fa"/>
        <stop offset=".86" stopColor="#7367f5"/><stop offset="1" stopColor="#477cff" stopOpacity="0"/>
      </linearGradient>
    </defs>
    <g fill="none" stroke="url(#ridge-light)" strokeWidth=".95">
      {Array.from({length: 44}, (_, i) => <path key={i} opacity={.88 - i * .016}
        d={`M-8 ${110+i*3.4} C135 ${225+i*2}, 221 ${214-i*3.7}, 330 ${130+i*1.6}
          S470 ${73+i*5}, 578 ${127+i*1.9} S730 ${275-i*5.7}, 1016 ${62+i*2.7}`}/>)}
    </g>
  </svg></div>;
}

function Privacy() {
  return <div className="welcome-privacy">
    <p>Credit for eligible new customers at activation. No cash value. <Link to={terms}>Offer terms</Link></p>
    <div>
      <details>
        <summary><ShieldCheck size={16}/> How we use your details <ChevronDown size={14}/></summary>
        <p>ZECE LA GRILE S.R.L. uses your details to verify, review and answer your request. No newsletter.
          Unverified requests expire 24 hours after the latest verification email is requested. We keep verified requests for up to 90 days after verification.
          Withdraw through your email link or <Link to="/contact">contact support</Link>. We remove your details on withdrawal
          and keep the redacted request for seven days. Separate security, invitation and account records follow our Privacy Policy.</p>
      </details>
      <Link to="/legal/en/privacy">Privacy Policy</Link>
    </div>
  </div>;
}

export default function EarlyAccess() {
  const [link] = useState(() => {
    const params = new URLSearchParams(location.hash.slice(1));
    const action = params.has("withdraw") ? "withdraw" : "verify";
    const code = params.get(action);
    return code ? {action, code} : null;
  });
  const challenge = useApi<{challenge:string}>(link ? null : endpoint);
  const [address,setAddress] = useState("");
  const [cooldown,setCooldown] = useState(0);
  const [resent,setResent] = useState("");
  useEffect(()=>{
    if(!cooldown)return;
    const timer=setTimeout(()=>setCooldown(n=>Math.max(0,n-1)),1000);
    return ()=>clearTimeout(timer);
  },[cooldown]);
  async function resend(){
    if(!address||busy||cooldown)return;
    setBusy(true);
    try{
      await api(endpoint+"/resend",{method:"POST",body:{email:address}});
      setResent("If your request is still awaiting verification, check your inbox for the latest link.");
    }catch{setResent("Please wait a minute before trying again.");}
    finally{setCooldown(60);setBusy(false);}
  }
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [done, finish] = useState(false);
  const result = useRef<HTMLDivElement>(null);
  useEffect(() => { if (link) history.replaceState(null, "", location.pathname); }, [link]);
  useEffect(() => { if (done || error) result.current?.focus(); }, [done, error]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const email = String(new FormData(event.currentTarget).get("email")??"");
    const body = link ?? {...Object.fromEntries(new FormData(event.currentTarget)), challenge:challenge.data?.challenge};
    setBusy(true);
    setError("");
    try {
      await api(endpoint + (link ? "/confirm" : ""), {method:"POST", body});
      if(!link){setAddress(email);setCooldown(60);}
      finish(true);
    } catch (e) {
      setError(e instanceof ApiError && e.status ? e.message : "We couldn’t submit the form. Check your connection and try again.");
      if (!link) challenge.reload();
    } finally { setBusy(false); }
  }

  const withdrawal = link?.action === "withdraw";
  const action = withdrawal ? "Withdraw request" : link ? "Verify email" : "Request access & claim $10";
  const feedback = error && <div role="alert" ref={result} tabIndex={-1}>{error}</div>;
  const button = <button className="home-button" disabled={busy || (!link && !challenge.data)}>
    {busy ? "Sending…" : action}<ArrowRight aria-hidden="true"/>
  </button>;

  return <main className="home welcome">
    <Ridge/>
    {done || link ? <div className="welcome-message early-card" ref={done ? result : null} tabIndex={-1} role={done ? "status" : undefined}>
      {done && link ? <CheckCircle2 size={38}/> : <MailCheck size={38}/>}
      <h1>{!done ? action : withdrawal ? "Request withdrawn." : link ? "Email verified." : "You're one step closer to Coresome."}</h1>
      {done ? <>
        <p>{withdrawal ? "Your request details have been removed. Any unused invitation has been cancelled."
          : link ? "Thanks for confirming your email. We’ll review your request and contact you by email."
          : "Check your inbox to verify your email. Once your access is approved, we'll send your invitation and welcome you with $10 in complimentary compute credits."}</p>
        {!link && <><p className="welcome-help">Use your latest verification link within 24 hours.</p>
          <button type="button" className="welcome-resend" disabled={busy||cooldown>0} onClick={resend}>Resend verification email{cooldown>0?` (${cooldown}s)`:""}</button>
          {resent&&<p role="status" className="welcome-help">{resent}</p>}</>}
        <Link className="home-link" to="/contact">Contact support <ArrowRight/></Link>
      </> : <form onSubmit={submit}>
        <p>{withdrawal ? "This removes your request details and cancels any unused invitation. Existing accounts, balances and projects are unaffected."
          : "Confirm your email so we can review your Founding Beta request."}</p>
        {feedback}{button}
      </form>}
    </div> : <div className="home-width early-layout">
      <section>
        <p className="home-overline">Founding Beta</p>
        <h1>Your first <span>$10</span><br/> are on us.</h1>
        <p className="welcome-intro">We'd love to welcome you to Coresome.</p>
        <p>Join our Founding Beta and receive $10 in complimentary compute credits when your access is approved. Explore our dedicated GPUs, create with AI and bring your ideas to life.</p>
      </section>
      <form className="early-card" onSubmit={submit}>
        <label>Full name
          <input name="name" autoComplete="name" placeholder="Your full name" maxLength={80} minLength={2} required/>
        </label>
        <label>Email address
          <input name="email" autoComplete="email" type="email" placeholder="you@example.com" maxLength={254} required/>
        </label>
        <label><span>What would you like to build? <small>Optional</small></span>
          <textarea name="project" rows={3} maxLength={600}
            placeholder="AI video, image generation, model training, CUDA, inference or something else…"/>
        </label>
        <label hidden>Leave blank<input tabIndex={-1} autoComplete="off" name="website"/></label>
        {challenge.error && <p role="alert">Couldn’t load the form. <button type="button" onClick={challenge.reload}>Retry</button></p>}
        {feedback}{button}
        <Privacy/>
      </form>
    </div>}
  </main>;
}
