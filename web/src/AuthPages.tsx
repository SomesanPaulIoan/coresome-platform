import React, { useEffect, useState } from "react";
import {
  ArrowRight,
  CheckCircle2,
  KeyRound,
  LockKeyhole,
  Mail,
  ShieldCheck
} from "lucide-react";
import { api, ApiError } from "./api";
import { Button, Card, Field, Logo, Notice } from "./components";
import { Link, useRouter } from "./router";
import type { SessionResponse } from "./types";

type Mode = "login" | "register" | "forgot" | "reset" | "verify";

export function AuthPage({
  mode,
  refreshSession
}: {
  mode: Mode;
  refreshSession: () => Promise<void>;
}) {
  const { navigate, query } = useRouter();
  const [form, setForm] = useState({
    email: "",
    password: "",
    display_name: "",
    invite_code: "",
    new_password: "",
    token: ""
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [complete, setComplete] = useState(false);

  useEffect(() => {
    const token = query.get("token");
    if (token) setForm((current) => ({ ...current, token }));
  }, [query]);

  useEffect(() => {
    setError("");
    setMessage("");
    setComplete(false);
  }, [mode]);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setMessage("");
    try {
      if (mode === "login") {
        await api("/api/v1/auth/login", {
          method: "POST",
          body: { email: form.email, password: form.password }
        });
        await refreshSession();
        navigate("/dashboard");
        return;
      }
      if (mode === "register") {
        const result = await api<{ message: string }>(
          "/api/v1/auth/register",
          {
            method: "POST",
            body: {
              email: form.email,
              display_name: form.display_name,
              password: form.password,
              invite_code: form.invite_code
            }
          }
        );
        setMessage(result.message);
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
        await api("/api/v1/auth/verify-email", {
          method: "POST",
          body: { token: form.token }
        });
        setMessage("Email verified.");
        setComplete(true);
      }
    } catch (caught) {
      setError(
        caught instanceof ApiError ? caught.message : "The request failed."
      );
    } finally {
      setBusy(false);
    }
  }

  const copy = {
    login: {
      eyebrow: "Welcome back",
      title: "Sign in to Coresome",
      description: "Access your approved Coresome customer dashboard.",
      button: "Sign in"
    },
    register: {
      eyebrow: "Invitation access",
      title: "Create a customer account",
      description:
        "Registration requires an invitation. New accounts remain pending until an administrator approves them.",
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
      description: "Enter the one-time verification token supplied with your invitation.",
      button: "Verify email"
    }
  }[mode];

  return (
    <main className="auth-page">
      <div className="auth-brand">
        <Logo />
        <div className="auth-brand-content">
          <span className="icon-tile"><ShieldCheck /></span>
          <h2>Private infrastructure. Deliberate access.</h2>
          <p>
            Coresome keeps customer permissions separate from infrastructure
            administration. No control-plane credential ever reaches your browser.
          </p>
          <ul>
            <li><CheckCircle2 size={16} /> Invitation-only registration</li>
            <li><CheckCircle2 size={16} /> Scrypt password hashing</li>
            <li><CheckCircle2 size={16} /> HttpOnly, Secure sessions</li>
            <li><CheckCircle2 size={16} /> Login rate limiting and security history</li>
          </ul>
        </div>
        <p className="auth-brand-footer">Coresome.ai · Power something awesome.</p>
      </div>
      <section className="auth-panel">
        <Card className="auth-card">
          {complete ? (
            <div className="auth-complete">
              <CheckCircle2 size={36} />
              <h1>{mode === "register" ? "Registration received" : "Done"}</h1>
              <p>{message}</p>
              <Button onClick={() => navigate(mode === "reset" ? "/login" : "/login")}>
                Continue to sign in <ArrowRight size={16} />
              </Button>
            </div>
          ) : (
            <>
              <p className="eyebrow">{copy.eyebrow}</p>
              <h1>{copy.title}</h1>
              <p className="auth-description">{copy.description}</p>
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
                    <Field
                      label="Invitation code"
                      htmlFor="auth-invite"
                      hint="One-time code issued by a Coresome administrator."
                    >
                      <div className="input-with-icon">
                        <KeyRound size={16} />
                        <input
                          id="auth-invite"
                          autoComplete="off"
                          required
                          value={form.invite_code}
                          onChange={(event) =>
                            setForm({ ...form, invite_code: event.target.value })
                          }
                        />
                      </div>
                    </Field>
                  </>
                )}
                {(mode === "login" || mode === "register") && (
                  <Field
                    label="Password"
                    htmlFor="auth-password"
                    hint={
                      mode === "register"
                        ? "At least 12 characters using three character classes."
                        : undefined
                    }
                  >
                    <div className="input-with-icon">
                      <LockKeyhole size={16} />
                      <input
                        id="auth-password"
                        type="password"
                        autoComplete={
                          mode === "login" ? "current-password" : "new-password"
                        }
                        minLength={mode === "register" ? 12 : undefined}
                        required
                        value={form.password}
                        onChange={(event) =>
                          setForm({ ...form, password: event.target.value })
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
                        id="auth-token"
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
                  <Field label="New password" htmlFor="auth-new-password">
                    <input
                      id="auth-new-password"
                      type="password"
                      autoComplete="new-password"
                      minLength={12}
                      required
                      value={form.new_password}
                      onChange={(event) =>
                        setForm({ ...form, new_password: event.target.value })
                      }
                    />
                  </Field>
                )}
                <Button size="lg" type="submit" disabled={busy}>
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
