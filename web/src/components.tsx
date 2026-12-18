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

export function Logo({ compact = false }: { compact?: boolean }) {
  return (
    <Link className="logo" to="/" aria-label="Coresome.ai home">
      <span className="logo-mark" aria-hidden="true">
        <span />
        <span />
        <span />
      </span>
      {!compact && (
        <span className="logo-word">
          coresome<span>.ai</span>
        </span>
      )}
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
  className = ""
}: {
  to: string;
  variant?: "primary" | "secondary" | "ghost" | "quiet";
  size?: "sm" | "md" | "lg";
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <Link className={`button button-${variant} button-${size} ${className}`} to={to}>
      {children}
    </Link>
  );
}

export function Badge({
  tone = "neutral",
  children,
  className = ""
}: {
  tone?: "neutral" | "blue" | "green" | "amber" | "red" | "violet";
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
    <div className="state-block">
      <Spinner label={label} />
      <p>{label}</p>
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
  footer
}: {
  open: boolean;
  title: string;
  description?: string;
  onClose: () => void;
  children?: React.ReactNode;
  footer?: React.ReactNode;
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
      ).filter((element) => !element.hasAttribute("disabled"));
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
        className="modal"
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
              normalized === "STARTING" ||
              normalized === "STOPPING" ||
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
  children
}: {
  tone?: "info" | "warning" | "danger" | "success";
  title?: string;
  children: React.ReactNode;
}) {
  return (
    <div className={`notice notice-${tone}`} role={tone === "danger" ? "alert" : undefined}>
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
    </div>
  );
}

export function SimpleLineChart({
  values,
  label,
  color = "blue",
  suffix = ""
}: {
  values: number[];
  label: string;
  color?: "blue" | "green" | "amber";
  suffix?: string;
}) {
  const safe = values.length ? values : [0];
  const max = Math.max(...safe, 1);
  const min = Math.min(...safe, 0);
  const span = Math.max(max - min, 1);
  const points = safe
    .map((value, index) => {
      const x = safe.length === 1 ? 50 : (index / (safe.length - 1)) * 100;
      const y = 34 - ((value - min) / span) * 28;
      return `${x.toFixed(2)},${y.toFixed(2)}`;
    })
    .join(" ");
  const latest = safe[safe.length - 1] ?? 0;
  return (
    <div className={`mini-chart mini-chart-${color}`}>
      <div className="mini-chart-head">
        <span>{label}</span>
        <strong>
          {latest.toFixed(latest < 10 ? 1 : 0)}
          {suffix}
        </strong>
      </div>
      <svg viewBox="0 0 100 36" role="img" aria-label={`${label} trend`}>
        <line x1="0" y1="34" x2="100" y2="34" className="chart-baseline" />
        <polyline points={points} fill="none" vectorEffect="non-scaling-stroke" />
      </svg>
    </div>
  );
}

export function SiteHeader({ authenticated }: { authenticated: boolean }) {
  const { pathname } = useRouter();
  const [mobileOpen, setMobileOpen] = React.useState(false);
  const [theme, setTheme] = React.useState(
    () => localStorage.getItem("coresome-theme") ?? "dark"
  );

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem("coresome-theme", theme);
  }, [theme]);

  useEffect(() => setMobileOpen(false), [pathname]);

  const primary = [
    ["/gpus", "GPUs"],
    ["/pricing", "Pricing"],
    ["/docs", "Docs"],
    ["/status", "Status"]
  ];
  return (
    <header className="site-header">
      <div className="container header-inner">
        <Logo />
        <nav className="desktop-nav" aria-label="Primary navigation">
          {primary.map(([to, label]) => (
            <Link key={to} to={to} className={pathname === to ? "active" : ""}>
              {label}
            </Link>
          ))}
        </nav>
        <div className="header-actions">
          <button
            className="icon-button theme-toggle"
            aria-label={`Use ${theme === "dark" ? "light" : "dark"} mode`}
            onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
          >
            {theme === "dark" ? <Sun size={17} /> : <Moon size={17} />}
          </button>
          {authenticated ? (
            <LinkButton to="/dashboard" size="sm">
              Dashboard <ArrowRight size={15} />
            </LinkButton>
          ) : (
            <>
              <Link className="header-login" to="/login">
                Sign in
              </Link>
              <LinkButton to="/register" size="sm">
                Request access
              </LinkButton>
            </>
          )}
          <button
            className="icon-button mobile-menu-button"
            aria-label="Open navigation"
            aria-expanded={mobileOpen}
            onClick={() => setMobileOpen((value) => !value)}
          >
            {mobileOpen ? <X size={20} /> : <Menu size={20} />}
          </button>
        </div>
      </div>
      {mobileOpen && (
        <nav className="mobile-nav" aria-label="Mobile navigation">
          {primary.map(([to, label]) => (
            <Link key={to} to={to}>
              {label}
            </Link>
          ))}
          <Link to="/about">About</Link>
          <Link to="/faq">FAQ</Link>
          <Link to="/contact">Support</Link>
        </nav>
      )}
    </header>
  );
}

export function SiteFooter() {
  return (
    <footer className="site-footer">
      <div className="container footer-grid">
        <div>
          <Logo />
          <p className="footer-tagline">
            European GPU cloud infrastructure for serious compute.
          </p>
          <p className="footer-status">
            <span className="status-dot" /> Public site · approved accounts
          </p>
        </div>
        <div>
          <h3>Product</h3>
          <Link to="/gpus">GPU cloud</Link>
          <Link to="/pricing">Pricing</Link>
          <Link to="/docs">Documentation</Link>
          <Link to="/status">Service status</Link>
        </div>
        <div>
          <h3>Company</h3>
          <Link to="/about">About</Link>
          <Link to="/faq">FAQ</Link>
          <Link to="/contact">Support</Link>
        </div>
        <div>
          <h3>Legal</h3>
          <Link to="/privacy">Privacy</Link>
          <Link to="/terms">Terms</Link>
          <span className="footer-note">Draft placeholders · pending review</span>
        </div>
      </div>
      <div className="container footer-bottom">
        <span>© {new Date().getFullYear()} Coresome.ai</span>
        <span>Power something awesome.</span>
      </div>
    </footer>
  );
}
