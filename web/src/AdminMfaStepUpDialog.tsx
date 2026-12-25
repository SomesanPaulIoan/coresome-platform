import React, { useEffect, useId, useRef, useState } from "react";
import { ShieldCheck, X } from "lucide-react";
import { api, ApiError, registerMfaStepUpHandler } from "./api";
import { Button, Field } from "./components";

type Request = {
  message: string;
  validForSeconds: number;
};

export function AdminMfaStepUpDialog() {
  const [request, setRequest] = useState<Request | null>(null);
  const [code, setCode] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const titleId = useId();
  const inputRef = useRef<HTMLInputElement>(null);
  const resolverRef = useRef<((verified: boolean) => void) | null>(null);

  function finish(verified: boolean) {
    const resolve = resolverRef.current;
    resolverRef.current = null;
    setRequest(null);
    setCode("");
    setError("");
    setBusy(false);
    resolve?.(verified);
  }

  useEffect(
    () =>
      registerMfaStepUpHandler(
        (context) =>
          new Promise<boolean>((resolve) => {
            resolverRef.current = resolve;
            setRequest(context);
            setCode("");
            setError("");
            setBusy(false);
          })
      ),
    []
  );

  useEffect(() => {
    if (!request) return;
    const previous = document.activeElement as HTMLElement | null;
    inputRef.current?.focus();
    const onKey = (event: KeyboardEvent) => {
      event.stopImmediatePropagation();
      if (event.key === "Escape") {
        event.preventDefault();
        finish(false);
        return;
      }
      if (event.key !== "Tab") return;
      const container = inputRef.current?.closest<HTMLElement>("[role='dialog']");
      if (!container) return;
      const focusable = Array.from(
        container.querySelectorAll<HTMLElement>(
          "button, [href], input, select, textarea, [tabindex]:not([tabindex='-1'])"
        )
      ).filter((element) => !element.hasAttribute("disabled"));
      if (!focusable.length) return;
      event.preventDefault();
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) last.focus();
      else if (!event.shiftKey && document.activeElement === last) first.focus();
      else {
        const current = focusable.indexOf(document.activeElement as HTMLElement);
        const next = event.shiftKey ? current - 1 : current + 1;
        focusable[(next + focusable.length) % focusable.length]?.focus();
      }
    };
    window.addEventListener("keydown", onKey, true);
    return () => {
      window.removeEventListener("keydown", onKey, true);
      previous?.focus();
    };
  }, [request]);

  async function verify(event?: React.FormEvent) {
    event?.preventDefault();
    const value = code.trim();
    if (!value) {
      setError("Enter a six-digit authenticator code or a recovery code.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      await api("/api/v1/admin/mfa/step-up", {
        method: "POST",
        body: { mfa_code: value },
        allowMfaStepUp: false
      });
      finish(true);
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? caught.message
          : "Administrator MFA could not be confirmed."
      );
      setBusy(false);
    }
  }

  const minutes = Math.max(
    1,
    Math.round((request?.validForSeconds ?? 600) / 60)
  );

  if (!request) return null;

  return (
    <div
      className="modal-backdrop admin-mfa-step-up-backdrop"
      onMouseDown={() => finish(false)}
    >
      <div
        className="modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        onMouseDown={(event) => event.stopPropagation()}
      >
        <div className="modal-head">
          <div>
            <h2 id={titleId}>Confirm administrator MFA</h2>
            <p>This sensitive action requires a fresh second-factor confirmation.</p>
          </div>
          <button
            type="button"
            className="icon-button"
            onClick={() => finish(false)}
            aria-label="Cancel MFA confirmation"
            disabled={busy}
          >
            <X size={18} aria-hidden="true" />
          </button>
        </div>
        <div className="modal-body">
          <form className="admin-mfa-step-up" onSubmit={verify}>
            <Field
              label="Authenticator or recovery code"
              htmlFor="admin-mfa-step-up-code"
              hint={`Confirmation remains valid for sensitive actions for ${minutes} minute${minutes === 1 ? "" : "s"}. Ordinary administration navigation continues to use the existing authenticated session.`}
              error={error || undefined}
            >
              <input
                ref={inputRef}
                id="admin-mfa-step-up-code"
                type="text"
                inputMode="text"
                autoComplete="one-time-code"
                autoCapitalize="none"
                spellCheck={false}
                maxLength={64}
                value={code}
                onChange={(event) => setCode(event.target.value)}
                disabled={busy}
              />
            </Field>
            <p className="field-hint">
              Use the current code from your authenticator or one unused recovery
              code. The confirmation extends this administrator session and does
              not create another login.
            </p>
          </form>
        </div>
        <div className="modal-footer">
          <Button
            type="button"
            variant="quiet"
            onClick={() => finish(false)}
            disabled={busy}
          >
            Cancel
          </Button>
          <Button
            type="button"
            onClick={() => void verify()}
            disabled={busy || !code.trim()}
          >
            <ShieldCheck size={16} aria-hidden="true" />
            {busy ? "Confirming…" : "Confirm and continue"}
          </Button>
        </div>
      </div>
    </div>
  );
}
