import React, { useEffect, useState } from "react";
import {
  ArrowRight,
  CheckCircle2,
  Eye,
  EyeOff,
  KeyRound,
  LockKeyhole,
  Mail,
  ShieldCheck
} from "lucide-react";
import { api, ApiError } from "./api";
import { Button, Card, Field, Logo, Notice, ThemeToggle } from "./components";
import { Link, useRouter } from "./router";

type Mode = "login" | "register" | "forgot" | "reset" | "verify";

type RegistrationLegalDocument = {
  slug: string;
  title: string;
  version: string;
  language: string;
  public_path: string;
};

type RegistrationLegalCatalog = {
  registration_requirements: RegistrationLegalDocument[];
};

function safePostLoginDestination(raw: string | null): string {
  if (!raw || !raw.startsWith("/") || raw.startsWith("//")) {
    return "/dashboard";
  }
  try {
    const destination = new URL(raw, window.location.origin);
    if (destination.origin !== window.location.origin) return "/dashboard";
    if (
      ["/login", "/register", "/forgot-password", "/reset-password", "/verify-email"].includes(
        destination.pathname,
      )
    ) {
      return "/dashboard";
    }
    return destination.pathname + destination.search + destination.hash;
  } catch {
    return "/dashboard";
  }
}

function passwordMeetsRequirements(password: string): boolean {
  if (password.length < 12 || password.length > 128) return false;
  const classes = [
    /\p{Ll}/u,
    /\p{Lu}/u,
    /\p{N}/u,
    /[^\p{L}\p{N}]/u
  ].filter((pattern) => pattern.test(password)).length;
  return classes >= 3;
}

function PasswordControl({
  id,
  name,
  label,
  value,
  onChange,
  autoComplete,
  minLength,
  maxLength = 128,
  required = true,
  hint,
  error
}: {
  id: string;
  name: string;
  label: string;
  value: string;
  onChange: (value: string) => void;
  autoComplete: string;
  minLength?: number;
  maxLength?: number;
  required?: boolean;
  hint?: string;
  error?: string;
}) {
  const [visible, setVisible] = useState(false);
  const descriptionId = error ? `${id}-error` : hint ? `${id}-hint` : undefined;

  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <div className="password-input">
        <div className="input-with-icon">
          <LockKeyhole size={16} aria-hidden="true" />
          <input
            id={id}
            name={name}
            type={visible ? "text" : "password"}
            autoComplete={autoComplete}
            minLength={minLength}
            maxLength={maxLength}
            required={required}
            aria-invalid={error ? true : undefined}
            aria-describedby={descriptionId}
            value={value}
            onChange={(event) => onChange(event.target.value)}
          />
        </div>
        <button
          type="button"
          className="password-visibility-toggle"
          aria-controls={id}
          aria-label={`${visible ? "Hide" : "Show"} ${label.toLowerCase()}`}
          aria-pressed={visible}
          onClick={() => setVisible((current) => !current)}
        >
          {visible ? (
            <EyeOff size={18} aria-hidden="true" />
          ) : (
            <Eye size={18} aria-hidden="true" />
          )}
        </button>
      </div>
      {error ? (
        <p id={`${id}-error`} className="field-error" role="alert">
          {error}
        </p>
      ) : hint ? (
        <p id={`${id}-hint`} className="field-hint">
          {hint}
        </p>
      ) : null}
    </div>
  );
}

export function AuthPage({
  mode,
  refreshSession,
}: {
  mode: Mode;
  refreshSession: () => Promise<void>;
}) {
  const { navigate, query } = useRouter();
  const [form, setForm] = useState({
    email: "",
    password: "",
    confirm_password: "",
    display_name: "",
    invite_code: "",
    new_password: "",
    token: "",
    mfa_code: ""
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [bound,setBound] = useState(false);
  const [posted,setPosted] = useState(false);
  const [pendingVerification, setPendingVerification] = useState(false);
  const [complete, setComplete] = useState(false);
  const [mfaRequired, setMfaRequired] = useState(false);
  const [acceptTerms, setAcceptTerms] = useState(false);
  const [acknowledgePrivacy, setAcknowledgePrivacy] = useState(false);
  const [legalCatalog, setLegalCatalog] = useState<RegistrationLegalCatalog | null>(null);
  const [legalError, setLegalError] = useState("");
  const registrationPasswordValid = passwordMeetsRequirements(form.password);
  const passwordMismatch =
    mode === "register" &&
    form.confirm_password.length > 0 &&
    form.password !== form.confirm_password;
  const resetPasswordValid = passwordMeetsRequirements(form.new_password);

  useEffect(() => {
    const fragment = mode === "verify" && new URLSearchParams(location.hash.slice(1)).get("token");
    const token = fragment || query.get("token");
    if (token) {
      setForm((current) => ({ ...current, token }));
      history.replaceState(null, "", location.pathname);
    }
  }, [query, mode]);

  useEffect(() => {
    if (mode !== "register" || !window.location.hash) return;
    const fragment = new URLSearchParams(window.location.hash.slice(1));
    const invite = fragment.get("invite")?.trim();
    if (!invite) return;
    setForm((current) => ({ ...current, invite_code: invite }));
    void api<{bound:boolean;email?:string;name?:string}>("/api/v1/public/early-access/invitation",{
      method:"POST",body:{invite}
    }).then(details=>{
      if(details?.bound && details.email){
        setBound(true);
        setForm(current=>({...current, email:details.email!,display_name:current.display_name||details.name||"",invite_code:invite}));
      }
    }).catch(()=>{ /* Manual, email-bound registration remains available. */ });
    // Remove the one-time secret from browser history after moving it into
    // component state. URL fragments are never sent to the server.
    window.history.replaceState(
      null,
      "",
      window.location.pathname + window.location.search,
    );
  }, [mode]);

  useEffect(() => {
    if (mode !== "register") return;
    let active = true;
    setLegalCatalog(null);
    setLegalError("");
    void api<RegistrationLegalCatalog>("/api/v1/public/legal-documents")
      .then((catalog) => {
        if (!active) return;
        if (!Array.isArray(catalog.registration_requirements)) {
          setLegalCatalog(null);
          setLegalError(
            "Current legal document versions could not be loaded.",
          );
          return;
        }
        setLegalCatalog(catalog);
      })
      .catch((caught) => {
        if (active) {
          setLegalError(
            caught instanceof ApiError
              ? caught.message
              : "Current legal document versions could not be loaded.",
          );
        }
      });
    return () => {
      active = false;
    };
  }, [mode]);

  useEffect(() => {
    setError("");
    setMessage("");
    setComplete(false);
    setMfaRequired(false);
    setAcceptTerms(false);
    setAcknowledgePrivacy(false);
    if (mode !== "register") {setBound(false);setLegalCatalog(null);}
  }, [mode]);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (mode === "register") {
      if (!registrationPasswordValid) {
        setError(
          "Use 12–128 characters with at least three of: lowercase, uppercase, numbers and symbols."
        );
        return;
      }
      if (form.password !== form.confirm_password) {
        setError("Passwords do not match.");
        return;
      }
    }
    if (mode === "reset" && !resetPasswordValid) {
      setError(
        "Use 12–128 characters with at least three of: lowercase, uppercase, numbers and symbols."
      );
      return;
    }
    setBusy(true);
    setError("");
    setMessage("");
    try {
      if (mode === "login") {
        await api("/api/v1/auth/login", {
          method: "POST",
          body: {
            email: form.email,
            password: form.password,
            mfa_code: form.mfa_code
          }
        });
        await refreshSession();
        navigate(safePostLoginDestination(query.get("next")), {
          replace: true,
        });
        return;
      }
      if (mode === "register") {
        const terms = legalCatalog?.registration_requirements.find((item) => item.slug === "terms");
        const privacy = legalCatalog?.registration_requirements.find((item) => item.slug === "privacy");
        if (!legalCatalog || !terms || !privacy || !acceptTerms || !acknowledgePrivacy) {
          setError("Review and accept the current legal documents before creating an account.");
          setBusy(false);
          return;
        }
        const result = await api<{ message: string; pending_verification?: boolean }>(
          "/api/v1/auth/register",
          {
            method: "POST",
            body: {
              email: form.email,
              display_name: form.display_name,
              password: form.password,
              confirm_password: form.confirm_password,
              invite_code: form.invite_code,
              accept_terms: acceptTerms,
              acknowledge_privacy: acknowledgePrivacy,
              terms_version: terms.version,
              privacy_version: privacy.version
            }
          }
        );
        if(result.pending_verification){
          // Use the ordinary credential check. Verification never acts as a login token.
          await api("/api/v1/auth/login",{method:"POST",body:{email:form.email,password:form.password}}).catch(()=>undefined);
          setForm(current=>({...current,password:"",confirm_password:"",invite_code:""}));
        }
        setMessage(result.message);
        setPendingVerification(result.pending_verification === true);
        setComplete(true);
        return;
      }
      if (mode === "forgot") {
        const result = await api<{ message: string }>(
          "/api/v1/auth/forgot-password",
          { method: "POST", body: { email: form.email } }
        );
        setMessage(result.message);
        setComplete(true);
        return;
      }
      if (mode === "reset") {
        await api("/api/v1/auth/reset-password", {
          method: "POST",
          body: { token: form.token, new_password: form.new_password }
        });
        setMessage("Password updated. Sign in with your new password.");
        setComplete(true);
        return;
      }
      if (mode === "verify") {
        const result = await api<{welcome_credit_usd?:number;activated_user_id?:string}>("/api/v1/auth/verify-email", {
          method: "POST",
          body: { token: form.token }
        });
        if(result.welcome_credit_usd===10){
          const session=await api<{user?:{id:string}}>("/api/v1/auth/session").catch(()=>null);
          const same=session?.user?.id===result.activated_user_id && Boolean(result.activated_user_id);
          setMessage("Your $10 in complimentary compute credits are ready.");
          setPosted(same);
        }else setMessage("Email verified.");
        setComplete(true);
      }
    } catch (caught) {
      if (caught instanceof ApiError && caught.code === "MFA_REQUIRED") {
        setMfaRequired(true);
        setError("Enter your authenticator code or a one-time recovery code.");
      } else {
        setError(
          caught instanceof ApiError ? caught.message : "The request failed."
        );
      }
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    if (mfaRequired) document.getElementById("auth-mfa-code")?.focus();
  }, [mfaRequired]);
  useEffect(()=>{
    if(!posted||mode!=="verify")return;
    const timer=setTimeout(()=>window.location.replace("/dashboard"),3200);
    return ()=>clearTimeout(timer);
  },[posted,mode]);
  const copy = {
    login: {
      eyebrow: "Welcome back",
      title: "Sign in to Coresome",
      description: "Continue to your instances, projects and billing.",
      button: "Sign in"
    },
    register: {
      eyebrow: "Invitation access",
      title: bound ? "Welcome to Coresome" : "Accept your invitation",
      description: bound ? "Create your account to start exploring dedicated GPUs and AI tools." : "Create your account with an invitation that includes $10 in complimentary GPU compute credit.",
      button: "Create account"
    },
    forgot: {
      eyebrow: "Account recovery",
      title: "Reset your password",
      description:
        "We record a time-limited reset request without exposing whether the email exists.",
      button: "Send reset request"
    },
    reset: {
      eyebrow: "Account recovery",
      title: "Choose a new password",
      description: "Use the one-time reset token supplied through your private support channel.",
      button: "Update password"
    },
    verify: {
      eyebrow: "Account security",
      title: "Verify your email",
      description: form.token ? "Confirm your email address to activate your account." : "Enter the one-time verification token sent to your registered email address.",
      button: "Verify email"
    }
  }[mode];

  return (
    <main className={`auth-page auth-${mode}`}>
      <ThemeToggle />
      <div className="auth-brand">
        <Logo />
      </div>
      <section className={"auth-panel"+(mode==="register"&&bound?" invited-account":"")}>
        <Card className="auth-card">
          {complete ? (
            <div className="auth-complete">
              <CheckCircle2 size={36} />
              <h1>
                {mode === "register" ? (pendingVerification ? "Check your inbox" : "Account activated") : mode === "verify" ? "Email verified" : "Done"}
              </h1>
              <p>{message}</p>
              {posted?<Button onClick={()=>window.location.replace("/dashboard")}>Open workspace <ArrowRight size={16}/></Button>:
                !pendingVerification?<Button onClick={() => navigate("/login?next=/dashboard")}>Continue to sign in <ArrowRight size={16} /></Button>:null}
            </div>
          ) : (
            <>
              <p className="eyebrow">{copy.eyebrow}</p>
              <h1>{copy.title}</h1>
              <p className="auth-description">{copy.description}</p>
              {mode === "register" && (bound?<div className="invited-gift"><strong>$10</strong><span>Complimentary compute credits<small>Added automatically after email verification.</small></span></div>:
                <Notice tone="info" title="Coresome Founding Beta">
                  Use your invitation email address. Verify your account email before using your compute credits.
                </Notice>
              )}
              {error && (
                <Notice tone="danger" title="Request not completed">
                  {error}
                </Notice>
              )}
              <form onSubmit={submit} className="auth-form">
                {(mode === "login" ||
                  mode === "register" ||
                  mode === "forgot") && (
                  <Field label="Email address" htmlFor="auth-email">
                    <div className="input-with-icon">
                      <Mail size={16} />
                      <input
                        id="auth-email"
                        readOnly={mode==="register"&&bound}
                        name="email"
                        type="email"
                        autoComplete="email"
                        required
                        value={form.email}
                        onChange={(event) =>
                          setForm({ ...form, email: event.target.value })
                        }
                      />
                    </div>
                  </Field>
                )}
                {mode === "register" && (
                  <>
                    <Field label="Display name" htmlFor="auth-name">
                      <input
                        id="auth-name"
                        name="display_name"
                        autoComplete="name"
                        minLength={2}
                        maxLength={80}
                        required
                        value={form.display_name}
                        onChange={(event) =>
                          setForm({ ...form, display_name: event.target.value })
                        }
                      />
                    </Field>
                    {!bound&&<Field
                      label="Invitation code"
                      htmlFor="auth-invite"
                      hint="Use the code from your Founding Beta invitation."
                    >
                      <div className="input-with-icon">
                        <KeyRound size={16} />
                        <input
                          type="password"
                          id="auth-invite"
                          name="invite_code"
                          autoComplete="off"
                          required
                          value={form.invite_code}
                          onChange={(event) =>
                            setForm({ ...form, invite_code: event.target.value })
                          }
                        />
                      </div>
                    </Field>}
                    {legalError && (
                      <Notice tone="danger" title="Legal documents unavailable">
                        {legalError}
                      </Notice>
                    )}
                    {legalCatalog && (
                      <div className="auth-legal-consent">
                        <label className="check-field">
                          <input
                            type="checkbox"
                            checked={acceptTerms}
                            onChange={(event) => setAcceptTerms(event.target.checked)}
                          />
                          <span>
                            I accept the current <a href={legalCatalog.registration_requirements.find((item) => item.slug === "terms")?.public_path ?? "/legal/en/terms"} target="_blank" rel="noreferrer">Terms of Service</a>{" "}
                            (version <code>{legalCatalog.registration_requirements.find((item) => item.slug === "terms")?.version}</code>).
                          </span>
                        </label>
                        <label className="check-field">
                          <input
                            type="checkbox"
                            checked={acknowledgePrivacy}
                            onChange={(event) => setAcknowledgePrivacy(event.target.checked)}
                          />
                          <span>
                            I acknowledge the current <a href={legalCatalog.registration_requirements.find((item) => item.slug === "privacy")?.public_path ?? "/legal/en/privacy"} target="_blank" rel="noreferrer">Privacy Policy</a>{" "}
                            (version <code>{legalCatalog.registration_requirements.find((item) => item.slug === "privacy")?.version}</code>).
                          </span>
                        </label>
                        <p className="field-hint">
                          The Terms of Service incorporate the other approved policies.
                          Review all 15 English and Romanian documents in the{" "}
                          <Link to="/legal-center">Legal Centre</Link>.
                        </p>
                      </div>
                    )}
                    </>
                )}
                {(mode === "login" || mode === "register") && (
                  <PasswordControl
                    id="auth-password"
                    name="password"
                    label="Password"
                    value={form.password}
                    onChange={(value) => setForm({ ...form, password: value })}
                    autoComplete={
                      mode === "login" ? "current-password" : "new-password"
                    }
                    minLength={mode === "register" ? 12 : undefined}
                    hint={
                      mode === "register"
                        ? form.password.length > 0 && !registrationPasswordValid
                          ? undefined
                          : "12–128 characters with at least three of: lowercase, uppercase, numbers and symbols."
                        : undefined
                    }
                    error={
                      mode === "register" &&
                      form.password.length > 0 &&
                      !registrationPasswordValid
                        ? "Use 12–128 characters with at least three of: lowercase, uppercase, numbers and symbols."
                        : undefined
                    }
                  />
                )}
                {mode === "register" && (
                  <PasswordControl
                    id="auth-confirm-password"
                    name="confirm_password"
                    label="Confirm password"
                    value={form.confirm_password}
                    onChange={(value) =>
                      setForm({ ...form, confirm_password: value })
                    }
                    autoComplete="new-password"
                    minLength={12}
                    hint="Re-enter the password to confirm it."
                    error={passwordMismatch ? "Passwords do not match." : undefined}
                  />
                )}
                {mode === "login" && mfaRequired && (
                  <Field
                    label="Authenticator or recovery code"
                    htmlFor="auth-mfa-code"
                    hint="Use a six-digit authenticator code or one unused recovery code."
                  >
                    <div className="input-with-icon">
                      <ShieldCheck size={16} />
                      <input
                        id="auth-mfa-code"
                        name="mfa_code"
                        autoComplete="one-time-code"
                        inputMode="text"
                        maxLength={64}
                        required
                        value={form.mfa_code}
                        onChange={(event) =>
                          setForm({ ...form, mfa_code: event.target.value })
                        }
                      />
                    </div>
                  </Field>
                )}
                {(mode === "reset" || mode === "verify") && (
                  <Field label="One-time token" htmlFor="auth-token">
                    <div className="input-with-icon">
                      <KeyRound size={16} />
                      <input
                        type="password"
                        id="auth-token"
                        name="token"
                        autoComplete="off"
                        required
                        value={form.token}
                        onChange={(event) =>
                          setForm({ ...form, token: event.target.value })
                        }
                      />
                    </div>
                  </Field>
                )}
                {mode === "reset" && (
                  <PasswordControl
                    id="auth-new-password"
                    name="new_password"
                    label="New password"
                    value={form.new_password}
                    onChange={(value) =>
                      setForm({ ...form, new_password: value })
                    }
                    autoComplete="new-password"
                    minLength={12}
                    hint="12–128 characters with at least three of: lowercase, uppercase, numbers and symbols."
                    error={
                      form.new_password.length > 0 && !resetPasswordValid
                        ? "Use 12–128 characters with at least three of: lowercase, uppercase, numbers and symbols."
                        : undefined
                    }
                  />
                )}
                <Button
                  size="lg"
                  type="submit"
                  disabled={
                    busy ||
                    (mode === "register" &&
                      (!legalCatalog ||
                        !acceptTerms ||
                        !acknowledgePrivacy ||
                        !registrationPasswordValid ||
                        !form.confirm_password ||
                        passwordMismatch)) ||
                    (mode === "reset" && !resetPasswordValid)
                  }
                >
                  {busy ? "Working…" : copy.button}
                  {!busy && <ArrowRight size={16} />}
                </Button>
              </form>
              <div className="auth-links">
                {mode === "login" && (
                  <>
                    <Link to="/register">Have an invitation?</Link>
                    <Link to="/forgot-password">Forgot password?</Link>
                  </>
                )}
                {mode !== "login" && <Link to="/login">Back to sign in</Link>}
              </div>
            </>
          )}
        </Card>
      </section>
    </main>
  );
}
