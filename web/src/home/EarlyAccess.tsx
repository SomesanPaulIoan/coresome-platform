import { useEffect, useRef, useState, type FormEvent } from "react";
import { ArrowRight, CheckCircle2, ChevronDown } from "lucide-react";
import { Link, useRouter } from "../router";
import { api, ApiError } from "../api";
import { useApi } from "../hooks";

export const profiles: Record<string,string> = {
  developer:"Independent AI developer", researcher:"Machine learning researcher", startup:"AI startup",
  software:"Software development company", inference:"Professional inference customer", training:"AI training customer",
  creator:"Creator, agency or filmmaker", other:"Other",
};
export const purposes: Record<string,string> = {video:"AI video and creative production",image:"Image generation",
  inference:"LLM inference",training:"Model training",development:"GPU development",other:"Other"};
const channels = {linkedin:"LinkedIn",search:"Search",referral:"Recommendation",other:"Other"};
const options = (values:Record<string,string>) => Object.entries(values).map(([v,label])=><option key={v} value={v}>{label}</option>);
const endpoint = "/api/v1/public/early-access";

export default function EarlyAccess() {
  const interest = useRouter().query.get("use") ?? "";
  const [purpose, setPurpose] = useState(() => Object.prototype.hasOwnProperty.call(purposes, interest) ? interest : "");
  const technical = ["development", "training", "inference"].includes(purpose);
  const [link] = useState(()=>{
    const params = new URLSearchParams(location.hash.slice(1));
    const action = params.has("withdraw") ? "withdraw" : "verify";
    const code = params.get(action);
    return code ? {action,code} : null;
  });
  const challenge = useApi<{challenge:string}>(link ? null : endpoint);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [done, finish] = useState(false);
  const result = useRef<HTMLDivElement>(null);
  useEffect(()=>{ if (link) history.replaceState(null,"",location.pathname); },[link]);
  useEffect(()=>{ if (done || error) result.current?.focus(); }, [done,error]);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const body = link ?? {...Object.fromEntries(new FormData(event.currentTarget)), challenge:challenge.data?.challenge};
    setBusy(true);setError("");
    try {
      await api(endpoint+(link?"/confirm":""), {method:"POST",body});
      finish(true);
    } catch (e) {
      setError(e instanceof ApiError && e.status ? e.message : "We couldn’t submit the form. Check your connection and try again.");
      if (!link) challenge.reload();
    } finally {setBusy(false);}
  }
  const action = link?.action === "withdraw" ? "Withdraw request" : link ? "Verify email" : "Request Early Access";
  return <main className="home">
    <div className="home-width home-section early-layout">
      <section>
        <p className="home-overline">Founding Beta</p>
        <h1>{action}</h1>
        <p>{link ? link.action === "withdraw" ? "This removes your request details and cancels any unused invitation issued from this request. Existing accounts and projects are unaffected." : "Confirm your email to send your request to the Coresome team for review." :
          "Tell us what you want to build, then verify your email. We review each request before sending an invitation."}</p>
        <p>Requesting access does not create an account, reserve hardware, grant credit or start a payment.</p>
        <div className="home-actions"><Link className="home-link" to="/register">Use invitation <ArrowRight/></Link><Link className="home-link" to="/login">Sign in</Link></div>
      </section>
      {done ? <div ref={result} className="early-card" role="status" tabIndex={-1}>
        <CheckCircle2 size={36}/><h2>{link ? link.action === "withdraw" ? "Request withdrawn." : "Email verified." : "Check your inbox."}</h2>
        <p>{link ? link.action === "withdraw" ? "Your request details have been removed." : "Your request is ready for review. We’ll contact you by email." :
          "For a new request, use the verification link within 24 hours. If you already applied, your original request is unchanged. Check spam or contact support if your message doesn’t arrive."}</p>
        <Link className="home-link" to="/contact">Contact support <ArrowRight/></Link>
      </div> : <form onSubmit={submit} className="early-card">
        {!link && <>
          <div className="form-two"><label>Name<input name="name" autoComplete="name" maxLength={80} minLength={2} required/></label>
          <label>Email address<input name="email" autoComplete="email" type="email" maxLength={254} required/></label></div>
          <label>Primary intended use<select name="purpose" required value={purpose} onChange={e=>setPurpose(e.target.value)}><option value="" disabled>Choose your workload</option>{options(purposes)}</select></label>
          <details className="early-details">
            <summary><span>Add {technical ? "GPU and project" : "project"} details <small>(optional)</small></span><ChevronDown size={18} aria-hidden="true"/></summary>
            <div>
              <div className="form-two">
                <label>Company<input name="company" maxLength={100} autoComplete="organization"/></label>
                <label>Professional profile<select name="profile" defaultValue=""><option value="">Select a profile</option>{options(profiles)}</select></label>
              </div>
              <label>GPU requirements<input name="requirements" maxLength={180}
                placeholder={technical ? "GPU count, model or VRAM" : "Leave blank if unsure"}/></label>
              <label>Project description<textarea name="project" rows={3} maxLength={600}
                placeholder={technical ? "Which models or tools will you use?" : "What would you like to create?"}/>
                <small>Leave out links and sensitive information.</small></label>
              <label>How did you find us?<select name="source"><option value="">Select a source</option>{options(channels)}</select></label>
            </div>
          </details>
          <label hidden>Leave blank<input tabIndex={-1} autoComplete="off" name="website"/></label>
          <p>ZECE LA GRILE S.R.L. uses these details to verify, assess and respond to your request. No newsletter. Unverified requests expire after 24 hours. Verified requests are kept up to 90 days. Withdraw using your email link or <Link to="/contact">contact support</Link>. Separate security and invitation records follow the <Link to="/legal/en/privacy">Privacy Policy</Link>.</p>
        </>}
        {challenge.error && !link && <p role="alert">Couldn’t load the form. <button type="button" onClick={challenge.reload}>Retry</button></p>}
        {error && <div role="alert" ref={result} tabIndex={-1}>{error}</div>}
        <button className="home-button" disabled={busy || (!link && !challenge.data)}>{busy ? "Sending…" : action}<ArrowRight/></button>
      </form>}
    </div>
  </main>;
}
