import { accessPath } from "./home/interest";
import { Activity } from "./Activity";
import React, { useEffect, useId, useRef } from "react";
import {
  AlertCircle,
  ArrowRight,
  Check,
  ChevronDown,
  CircleDashed,
  Clock3,
  Cpu,
  LoaderCircle,
  Menu,
  Moon,
  Sun,
  X
} from "lucide-react";
import { Link, useRouter } from "./router";
import {
  preferredThemePreference,
  setThemePreference,
  THEME_EVENT,
  type ThemePreference
} from "./theme";

export function Logo({ to = "/", wordmark = false }: { to?: string; wordmark?: boolean }) {
  return (
    <Link className="logo" to={to} aria-label="Coresome — European GPU Cloud">
      <span className={`brand-art${wordmark ? " brand-art-wordmark" : ""}`} aria-hidden="true" />
    </Link>
  );
}

export function Button({
  variant = "primary",
  size = "md",
  className = "",
  children,
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "ghost" | "danger" | "quiet";
  size?: "sm" | "md" | "lg";
}) {
  return (
    <button
      className={`button button-${variant} button-${size} ${className}`}
      {...props}
    >
      {children}
    </button>
  );
}

export function LinkButton({
  to,
  variant = "primary",
  size = "md",
  children,
  className = "",
  "aria-label": label,
}: {
  to: string;
  variant?: "primary" | "secondary" | "ghost" | "quiet";
  size?: "sm" | "md" | "lg";
  children: React.ReactNode;
  className?: string;
  "aria-label"?: string;
}) {
  return (
    <Link className={`button button-${variant} button-${size} ${className}`} to={to} aria-label={label}>
      {children}
    </Link>
  );
}

export function Badge({
  tone = "neutral",
  children,
  className = ""
}: {
  tone?: "neutral" | "blue" | "green" | "amber" | "red" | "cyan";
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <span className={`badge badge-${tone} ${className}`}>{children}</span>
  );
}

export function Card({
  children,
  className = "",
  as: Component = "div"
}: {
  children: React.ReactNode;
  className?: string;
  as?: "div" | "article" | "section";
}) {
  return <Component className={`card ${className}`}>{children}</Component>;
}

export function PageHeader({
  eyebrow,
  title,
  description,
  actions
}: {
  eyebrow?: string;
  title: string;
  description?: string;
  actions?: React.ReactNode;
}) {
  return (
    <header className="page-header">
      <div>
        {eyebrow && <p className="eyebrow">{eyebrow}</p>}
        <h1>{title}</h1>
        {description && <p className="page-description">{description}</p>}
      </div>
      {actions && <div className="page-actions">{actions}</div>}
    </header>
  );
}

export function Field({
  label,
  hint,
  error,
  children,
  htmlFor
}: {
  label: string;
  hint?: string;
  error?: string;
  children: React.ReactNode;
  htmlFor?: string;
}) {
  return (
    <div className="field">
      <label htmlFor={htmlFor}>{label}</label>
      {children}
      {error ? (
        <p className="field-error" role="alert">{error}</p>
      ) : hint ? (
        <p className="field-hint">{hint}</p>
      ) : null}
    </div>
  );
}

export function Spinner({ label = "Loading" }: { label?: string }) {
  return (
    <span className="spinner" role="status" aria-label={label}>
      <LoaderCircle size={18} aria-hidden="true" />
    </span>
  );
}

export function LoadingBlock({ label = "Loading data" }: { label?: string }) {
  return (
    <div className="state-block loading-state">
      <Activity label={label}/>
    </div>
  );
}

export function ErrorState({
  title = "Something went wrong",
  message,
  retry
}: {
  title?: string;
  message: string;
  retry?: () => void;
}) {
  return (
    <div className="state-block state-error" role="alert">
      <AlertCircle size={24} aria-hidden="true" />
      <h3>{title}</h3>
      <p>{message}</p>
      {retry && (
        <Button variant="secondary" size="sm" onClick={retry}>
          Try again
        </Button>
      )}
    </div>
  );
}

export function EmptyState({
  icon,
  title,
  description,
  action
}: {
  icon?: React.ReactNode;
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="state-block">
      {icon ?? <CircleDashed size={28} aria-hidden="true" />}
      <h3>{title}</h3>
      <p>{description}</p>
      {action}
    </div>
  );
}

export function Modal({
  open,
  title,
  description,
  onClose,
  children,
  footer,
  size = "default"
}: {
  open: boolean;
  title: string;
  description?: string;
  onClose: () => void;
  children?: React.ReactNode;
  footer?: React.ReactNode;
  size?: "default" | "wide";
}) {
  const titleId = useId();
  const dialogRef = useRef<HTMLDivElement>(null);
  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose;
  useEffect(() => {
    if (!open) return;
    const dialog = dialogRef.current;
    if (!dialog) return;
    const previous = document.activeElement as HTMLElement | null;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onCloseRef.current();
      if (event.key !== "Tab") return;
      const focusable = Array.from(
        dialog.querySelectorAll<HTMLElement>(
          'button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])'
        )
      ).filter((element) => !element.hasAttribute("disabled") && element.getClientRects().length > 0 && element.tabIndex >= 0);
      if (!focusable.length) return;
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };
    document.addEventListener("keydown", onKey);
    const focusTarget =
      dialog.querySelector<HTMLElement>("[data-autofocus]") ??
      dialog.querySelector<HTMLElement>("input, button");
    focusTarget?.focus();
    return () => {
      document.removeEventListener("keydown", onKey);
      previous?.focus();
    };
  }, [open]);

  if (!open) return null;
  return (
    <div className="modal-backdrop" onMouseDown={onClose}>
      <div
        ref={dialogRef}
        className={`modal ${size === "wide" ? "modal-wide" : ""}`}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        onMouseDown={(event) => event.stopPropagation()}
      >
        <div className="modal-head">
          <div>
            <h2 id={titleId}>{title}</h2>
            {description && <p>{description}</p>}
          </div>
          <button className="icon-button" onClick={onClose} aria-label="Close dialog">
            <X size={18} />
          </button>
        </div>
        {children && <div className="modal-body">{children}</div>}
        {footer && <div className="modal-footer">{footer}</div>}
      </div>
    </div>
  );
}

export function StatusBadge({ status }: { status: string }) {
  const normalized = status.toUpperCase();
  const tone =
    normalized === "READY"
      ? "green"
      : normalized === "FAILED" || normalized === "TERMINATED"
        ? "red"
        : normalized === "STOPPED" || normalized === "SUSPENDED"
          ? "amber"
          : normalized === "PROVISIONING" ||
              normalized === "REQUESTING" ||
              normalized === "STARTING" ||
              normalized === "STOPPING" ||
              normalized === "RESTARTING" ||
              normalized === "TERMINATING"
            ? "blue"
            : "neutral";
  return <Badge tone={tone}>{normalized.replaceAll("_", " ")}</Badge>;
}

export function Stat({
  label,
  value,
  detail,
  icon
}: {
  label: string;
  value: React.ReactNode;
  detail?: React.ReactNode;
  icon?: React.ReactNode;
}) {
  return (
    <div className="stat">
      <div className="stat-top">
        <span>{label}</span>
        {icon}
      </div>
      <strong>{value}</strong>
      {detail && <p>{detail}</p>}
    </div>
  );
}

export function Tabs({
  tabs,
  active,
  onChange
}: {
  tabs: Array<{ id: string; label: string; count?: number }>;
  active: string;
  onChange: (id: string) => void;
}) {
  return (
    <div className="tabs" role="tablist" aria-label="Section navigation">
      {tabs.map((tab) => (
        <button
          key={tab.id}
          role="tab"
          aria-selected={active === tab.id}
          tabIndex={active === tab.id ? 0 : -1}
          onKeyDown={event => {
            const index = tabs.indexOf(tab);
            const next = { ArrowRight: index + 1, ArrowLeft: index - 1, Home: 0, End: tabs.length - 1 }[event.key];
            if (next === undefined) return;
            event.preventDefault();
            const target = (next + tabs.length) % tabs.length;
            (event.currentTarget.parentElement?.children[target] as HTMLButtonElement)?.focus();
            onChange(tabs[target].id);
          }}
          className={active === tab.id ? "active" : ""}
          onClick={() => onChange(tab.id)}
        >
          {tab.label}
          {tab.count !== undefined && <span>{tab.count}</span>}
        </button>
      ))}
    </div>
  );
}

export function Notice({
  tone = "info",
  title,
  onDismiss,
  children
}: {
  tone?: "info" | "warning" | "danger" | "success";
  title?: string;
  onDismiss?: () => void;
  children: React.ReactNode;
}) {
  return (
    <div className={`notice notice-${tone}`} role={tone === "danger" ? "alert" : tone === "success" ? "status" : undefined}>
      {tone === "success" ? (
        <Check size={18} aria-hidden="true" />
      ) : tone === "warning" || tone === "danger" ? (
        <AlertCircle size={18} aria-hidden="true" />
      ) : (
        <Clock3 size={18} aria-hidden="true" />
      )}
      <div>
        {title && <strong>{title}</strong>}
        <div>{children}</div>
      </div>
      {onDismiss && (
        <button
          type="button"
          className="notice-dismiss"
          aria-label="Dismiss notification"
          onClick={onDismiss}
        >
          <X size={16} />
        </button>
      )}
    </div>
  );
}

export function SimpleLineChart({
  values,
  label,
  color = "blue",
  suffix = ""
}: {
  values: (number | null)[];
  label: string;
  color?: "blue" | "green" | "amber";
  suffix?: string;
}) {
  const valid = values.filter((x): x is number => x !== null);
  const ceiling = Math.max(...valid, suffix === "%" ? 100 : 1);
  const latest = values[values.length - 1];
  const samples = values.map((value,i) => value === null ? null : {
    x: values.length === 1 ? 50 : i * 100 / (values.length - 1),
    y: 33 - 30 * value / ceiling
  });
  const path = samples.map((p,i) => p ? (samples[i-1] ? "L" : "M") + p.x + "," + p.y : "").join(" ");
  return <div className={`mini-chart mini-chart-${color}`}>
    <div className="mini-chart-head"><span>{label}</span>
      <strong>{latest == null ? "Unavailable" : latest.toFixed(1) + suffix}</strong>
    </div>
    {valid.length > 0 && <>
      <small>0 – {ceiling.toFixed(1)}{suffix}</small>
      <svg viewBox="0 0 100 36" preserveAspectRatio="none" role="img" aria-label={label + " in sample order"}>
        {[3,18,33].map(y=><line key={y} x1={0} x2={100} y1={y} y2={y} className="chart-baseline"/>)}
        <path d={path} fill="none" stroke="currentColor" strokeWidth="2" vectorEffect="non-scaling-stroke"/>
        {samples.map((p,i)=>p && !samples[i-1] && !samples[i+1] && <circle key={i} cx={p.x} cy={p.y} r=".8" fill="currentColor"/>)}
      </svg>
    </>}
  </div>;
}

export function ThemeToggle() {
  const [preference, setPreference] = React.useState<ThemePreference>(preferredThemePreference);
  const order: ThemePreference[] = ["light", "dark"];
  const next = order[(order.indexOf(preference) + 1) % order.length];

  React.useEffect(() => {
    const update = () => setPreference(preferredThemePreference());
    window.addEventListener(THEME_EVENT, update);
    window.addEventListener("storage", update);
    return () => {
      window.removeEventListener(THEME_EVENT, update);
      window.removeEventListener("storage", update);
    };
  }, []);

  function toggle() {
    setThemePreference(preferredThemePreference() === "light" ? "dark" : "light");
  }

  const Label = preference === "light" ? Sun : Moon;

  return (
    <button
      type="button"
      className="icon-button theme-toggle"
      aria-label={`Switch to ${next} mode`}
      onClick={toggle}
    >
      <Label size={17} />
    </button>
  );
}

export function SiteHeader({ authenticated }: { authenticated: boolean }) {
  const { pathname } = useRouter();
  const [mobileOpen, setMobileOpen] = React.useState(false);
  useEffect(() => setMobileOpen(false), [pathname]);

  useEffect(() => {
    if (!mobileOpen) return;
    function close(e: KeyboardEvent) {
      if (e.key === "Escape") {
        setMobileOpen(false);
        document.querySelector<HTMLButtonElement>(".mobile-menu-button")?.focus();
      }
    }
    document.addEventListener("keydown", close);
    return () => document.removeEventListener("keydown", close);
  }, [mobileOpen]);
  const home = pathname === "/";
  const marketing = home || ["/gpu-cloud","/early-access","/about","/showcase"].includes(pathname) || pathname.startsWith("/showcase/");
  const requestAccess = (marketing && pathname !== "/early-access") || pathname === "/gpus"
    || pathname === "/pricing" || pathname === "/apps" || pathname.startsWith("/apps/");
  const primary = marketing ? [
    ["/apps","AI Apps"], ["/gpu-cloud","GPU Cloud"], ["/pricing","Pricing"], ["/showcase","Showcase"], ["/docs","Docs"]
  ] : [
    ["/apps", "Apps"],
    ["/gpus", "GPU Cloud"],
    ["/pricing", "Pricing"],
    ["/docs/compute-benchmarks", "Benchmarks"],
    ["/docs", "Docs"],
    ["/status", "Status"]
  ];
  return (
    <header className={marketing ? "site-header home-header" : requestAccess ? "site-header product-header" : "site-header"}>
      <div className="container header-inner">
        <Logo />
        <nav className="desktop-nav" aria-label="Primary navigation">
          {marketing && <a href={home ? "#infrastructure" : "/#infrastructure"} onClick={() => setMobileOpen(false)}>Infrastructure</a>}
          {primary.map(([to, label]) => (
            <Link key={to} to={to} aria-current={pathname === to ? "page" : undefined} className={pathname === to || pathname.startsWith(to + "/") ? "active" : ""}>
              {label}
            </Link>
          ))}
        </nav>
        <div className="header-actions">
          <ThemeToggle />
          {authenticated ? (
            <LinkButton to="/dashboard" size="sm">
              Dashboard <ArrowRight size={15} />
            </LinkButton>
          ) : (
            <>
              <Link className="header-login" to="/login">
                Sign in
              </Link>
              <LinkButton to={requestAccess ? accessPath(pathname) : "/register"} size="sm">
                {requestAccess ? "Request Early Access" : "Use invitation"}
              </LinkButton>
            </>
          )}
          <button
            className="icon-button mobile-menu-button"
            aria-label={mobileOpen ? "Close navigation" : "Open navigation"}
            aria-expanded={mobileOpen}
            onClick={() => setMobileOpen((value) => !value)}
          >
            {mobileOpen ? <X size={20} /> : <Menu size={20} />}
          </button>
        </div>
      </div>
      {mobileOpen && (
        <nav className="mobile-nav" aria-label="Mobile navigation">
          {marketing && <a href={home ? "#infrastructure" : "/#infrastructure"} onClick={() => setMobileOpen(false)}>Infrastructure</a>}
          {primary.map(([to, label]) => (
            <Link key={to} to={to}>
              {label}
            </Link>
          ))}
          {marketing && <><Link to="/docs/compute-benchmarks">Benchmarks</Link><Link to="/status">Status</Link></>}
          {!authenticated && requestAccess && <Link to="/register">Use invitation</Link>}
          {!authenticated && <Link to="/login">Sign in</Link>}
          <Link to="/about">About</Link>
          <Link to="/faq">FAQ</Link>
          <Link to="/contact">Support</Link>
        </nav>
      )}
    </header>
  );
}

export function SiteFooter() {
  const { pathname } = useRouter();
  return (
    <footer className="site-footer">
      <div className="container footer-grid">
        <div>
          <Logo />
          <p className="footer-tagline">
            GPU cloud infrastructure operated in Europe · Romania.
          </p>
          <p className="footer-status">
            <span className="status-dot" /> Public site · approved accounts
          </p>
        </div>
        <div>
          <h2>Product</h2>
          <Link to="/apps">Apps</Link>
          <Link to="/gpu-cloud">GPU Cloud</Link>
          <Link to="/gpus">Configure GPUs</Link>
          <Link to="/showcase">Showcase</Link>
          <Link to="/docs/compute-benchmarks">Benchmarks</Link>
          <Link to="/pricing">Pricing</Link>
          <Link to="/docs">Documentation</Link>
          <Link to="/status">Service status</Link>
        </div>
        <div>
          <h2>Company</h2>
          <Link to={accessPath(pathname)}>Request Early Access</Link>
          <Link to="/register">Use invitation</Link>
          <Link to="/about">About</Link>
          <Link to="/faq">FAQ</Link>
          <Link to="/contact">Support</Link>
        </div>
        <div>
          <h2>Legal</h2>
          <Link to="/legal-center">Legal Centre</Link>
          <Link to="/withdraw">Withdraw a contract</Link>
          <Link to="/legal/en/terms">Terms of Service</Link>
          <Link to="/legal/en/privacy">Privacy Policy</Link>
          <Link to="/legal/en/payment-billing-credit-policy">Payments &amp; credits</Link>
          <Link to="/legal/en/refund-service-compensation-policy">Refunds &amp; compensation</Link>
          <Link to="/legal/en/storage-retention-deletion-policy">Storage retention</Link>
          <Link to="/legal/en/shared-responsibility-security-policy">Security</Link>
          <Link to="/legal/en/legal-notice-consumer-information">Company &amp; consumer notice</Link>
          <Link to="/legal-center?lang=ro">Legal Centre · Română</Link>
          <span className="footer-note">Commercial payments · approved accounts</span>
        </div>
      </div>
      <div className="container footer-bottom">
        <span>© {new Date().getFullYear()} Coresome</span>
        <span>European GPU Cloud · Romania</span>
      </div>
    </footer>
  );
}

/** In-page navigation keeps forms, filter values and live subscriptions mounted. */
export function SectionLinks({label, sections}: {label:string; sections: Record<string,string>}) {
  return <nav className="section-links" aria-label={label}>
    {Object.entries(sections).map(([id,title]) =>
      <a key={id} href={`#${id}`} onClick={event => {
        const heading = document.getElementById(id);
        if (!heading) return;
        event.preventDefault();
        heading.tabIndex = -1;
        heading.focus({preventScroll:true});
        heading.scrollIntoView({block:"start"});
      }}>{title}</a>)}
  </nav>;
}
