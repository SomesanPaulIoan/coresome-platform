import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  AppWindow,
  Bell,
  BookOpen,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  CircuitBoard,
  CreditCard,
  FileCheck2,
  KeyRound,
  LayoutDashboard,
  LifeBuoy,
  LogOut,
  Menu,
  Server,
  Scale,
  ShieldCheck,
  Wallet,
  X,
} from "lucide-react";
import { api, formatUsd } from "./api";
import { Badge, Logo, ThemeToggle } from "./components";
import { Link, useRouter } from "./router";
import type { BillingSummary, SupportNotifications, User } from "./types";

type NavItem = {
  to: string;
  label: string;
  icon: React.ReactNode;
  exact?: boolean;
  badge?: number;
};

function isActive(pathname: string, item: Pick<NavItem, "to" | "exact">) {
  if (item.exact) return pathname === item.to;
  return pathname === item.to || pathname.startsWith(item.to + "/");
}

function SidebarLink({
  item,
  pathname,
  collapsed,
  onClick,
}: {
  item: NavItem;
  pathname: string;
  collapsed: boolean;
  onClick?: () => void;
}) {
  const active = isActive(pathname, item);
  return (
    <Link
      to={item.to}
      className={`app-nav-link ${active ? "active" : ""}`}
      aria-current={active ? "page" : undefined}
      aria-label={collapsed ? item.label : undefined}
      title={collapsed ? item.label : undefined}
      onClick={onClick}
    >
      <span className="app-nav-icon">{item.icon}</span>
      <span className="app-nav-label">{item.label}</span>
      {item.badge ? (
        <span className="app-nav-badge" aria-label={`${item.badge} unread`}>
          {item.badge > 99 ? "99+" : item.badge}
        </span>
      ) : null}
    </Link>
  );
}

export const WalletContext = React.createContext<BillingSummary | null>(null);

export function AppShell({
  user,
  adminVariant = false,
  children,
}: {
  user: User;
  adminVariant?: boolean;
  children: React.ReactNode;
}) {
  const { pathname, query } = useRouter();
  const [collapsed, setCollapsed] = useState(
    () => { try { return window.localStorage.getItem("coresome-sidebar-collapsed") === "1"; } catch { return false; } },
  );
  const [mobileOpen, setMobileOpen] = useState(false);
  const [notificationsOpen, setNotificationsOpen] = useState(false);
  const [accountOpen, setAccountOpen] = useState(false);
  const [notifications, setNotifications] = useState<SupportNotifications | null>(
    null,
  );
  const [notificationError, setNotificationError] = useState("");
  const [billingSummary, setBillingSummary] = useState<BillingSummary | null>(null);
  const notificationRef = useRef<HTMLDivElement>(null);
  const accountRef = useRef<HTMLDivElement>(null);

  const refreshNotifications = useCallback(async () => {
    try {
      const result = await api<SupportNotifications>(
        "/api/v1/account/notifications",
      );
      setNotifications(result);
      setNotificationError("");
    } catch {
      setNotificationError("Notifications are temporarily unavailable.");
    }
  }, []);

  const refreshHeaderBalance = useCallback(async () => {
    try {
      setBillingSummary(await api<BillingSummary>("/api/v1/billing/summary"));
    } catch {
      setBillingSummary(null);
    }
  }, []);

  useEffect(() => {
    setMobileOpen(false);
    setNotificationsOpen(false);
    setAccountOpen(false);
    if (!adminVariant) {
      void refreshNotifications();
      void refreshHeaderBalance();
    }
  }, [pathname, adminVariant, refreshNotifications, refreshHeaderBalance]);

  useEffect(() => {
    if (adminVariant) return;
    const timer = window.setInterval(() => void refreshHeaderBalance(), 30_000);
    return () => window.clearInterval(timer);
  }, [adminVariant, refreshHeaderBalance]);

  useEffect(() => {
    if (adminVariant) return;
    const onRefresh = () => void refreshNotifications();
    window.addEventListener("coresome:notifications", onRefresh);
    return () =>
      window.removeEventListener("coresome:notifications", onRefresh);
  }, [adminVariant, refreshNotifications]);

  useEffect(() => {
    const onPointerDown = (event: PointerEvent) => {
      const target = event.target as Node;
      if (!notificationRef.current?.contains(target)) {
        setNotificationsOpen(false);
      }
      if (!accountRef.current?.contains(target)) setAccountOpen(false);
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setNotificationsOpen(false);
      setAccountOpen(false);
      setMobileOpen(false);
    };
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, []);

  function toggleCollapsed() {
    setCollapsed((current) => {
      const next = !current;
      try { window.localStorage.setItem("coresome-sidebar-collapsed", next ? "1" : "0"); } catch { /* session only */ }
      return next;
    });
  }

  async function signOut() {
    await api("/api/v1/auth/logout", { method: "POST", body: {} }).catch(
      () => undefined,
    );
    window.location.assign("/");
  }

  const unreadCount = notifications?.unread_count ?? 0;
  const computeNav: NavItem[] = [
    {
      to: "/dashboard",
      label: "Overview",
      icon: <LayoutDashboard size={17} />,
      exact: true,
    },
    {
      to: "/dashboard/instances",
      label: "Instances",
      icon: <Server size={17} />,
    },
    {
      to: "/apps",
      label: "Apps",
      icon: <AppWindow size={17} />,
    },
    {
      to: "/gpus",
      label: "GPU Cloud",
      icon: <CircuitBoard size={17} />,
    },
  ];
  const accountNav: NavItem[] = [
    {
      to: "/dashboard/billing",
      label: "Usage & Billing",
      icon: <CreditCard size={17} />,
    },
    {
      to: "/dashboard/ssh-keys",
      label: "SSH Keys",
      icon: <KeyRound size={17} />,
    },
    {
      to: "/dashboard/security",
      label: "Security",
      icon: <ShieldCheck size={17} />,
    },
    {
      to: "/dashboard/legal",
      label: "Legal & privacy",
      icon: <FileCheck2 size={17} />,
    },
  ];
  const helpNav: NavItem[] = [
    {
      to: "/docs",
      label: "Documentation",
      icon: <BookOpen size={17} />,
    },
    {
      to: "/dashboard/support",
      label: "Support",
      icon: <LifeBuoy size={17} />,
      badge: unreadCount,
    },
  ];
  const adminDestination = "/admin";
  const section = [...computeNav, ...accountNav, ...helpNav].find(item => isActive(pathname, item))?.label;
  const menu = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!mobileOpen) return;
    const sidebar = document.getElementById("app-sidebar");
    const main = document.getElementById("main-content");
    const header = document.querySelector<HTMLElement>(".app-header");
    sidebar?.querySelector("button")?.focus();
    if (main) main.inert = true;
    if (header) header.inert = true;
    const wide = matchMedia("(min-width: 981px)");
    const close = () => setMobileOpen(false);
    wide.addEventListener("change", close);
    return () => {
      wide.removeEventListener("change", close);
      if (main) main.inert = false;
      if (header) header.inert = false;
      menu.current?.focus({preventScroll:true});
    };
  }, [mobileOpen]);


  const sidebar = (
    <aside id="app-sidebar" className="app-sidebar" aria-label="Workspace navigation">
      <div className="app-sidebar-mobile-head">
        <Logo to={adminVariant ? "/admin" : "/dashboard"} wordmark />
        <button
          type="button"
          className="icon-button"
          aria-label="Close navigation"
          onClick={() => setMobileOpen(false)}
        >
          <X size={18} />
        </button>
      </div>
      <div className="app-sidebar-scroll">
        {adminVariant ? (
          <nav className="app-nav-group" aria-label="Administration navigation">
            <span className="app-nav-heading">Administration</span>
            <Link
              to="/admin"
              className={`app-nav-link ${pathname === "/admin" && query.get("tab") !== "support" ? "active" : ""}`}
              aria-current={pathname === "/admin" && query.get("tab") !== "support" ? "page" : undefined}
              onClick={() => setMobileOpen(false)}
            >
              <span className="app-nav-icon"><ShieldCheck size={17} /></span>
              <span className="app-nav-label">Operations</span>
            </Link>
            <Link
              to="/admin?tab=support"
              className={`app-nav-link ${query.get("tab") === "support" ? "active" : ""}`}
              aria-current={query.get("tab") === "support" ? "page" : undefined}
              onClick={() => setMobileOpen(false)}
            >
              <span className="app-nav-icon"><LifeBuoy size={17} /></span>
              <span className="app-nav-label">Support queue</span>
            </Link>
            <Link
              to="/admin/legal-operations"
              className={`app-nav-link ${pathname === "/admin/legal-operations" ? "active" : ""}`}
              aria-current={pathname === "/admin/legal-operations" ? "page" : undefined}
              onClick={() => setMobileOpen(false)}
            >
              <span className="app-nav-icon"><Scale size={17} /></span>
              <span className="app-nav-label">Legal operations</span>
            </Link>
            <Link to="/dashboard" className="app-nav-link" onClick={() => setMobileOpen(false)}>
              <span className="app-nav-icon"><LayoutDashboard size={17} /></span>
              <span className="app-nav-label">Customer workspace</span>
            </Link>
          </nav>
        ) : (
          <>
            <nav className="app-nav-group" aria-label="Compute navigation">
              <span className="app-nav-heading">Compute</span>
              {computeNav.map((item) => (
                <SidebarLink
                  key={item.to}
                  item={item}
                  pathname={pathname}
                  collapsed={collapsed}
                  onClick={() => setMobileOpen(false)}
                />
              ))}
            </nav>
            <nav className="app-nav-group" aria-label="Account navigation">
              <span className="app-nav-heading">Account</span>
              {accountNav.map((item) => (
                <SidebarLink
                  key={item.to}
                  item={item}
                  pathname={pathname}
                  collapsed={collapsed}
                  onClick={() => setMobileOpen(false)}
                />
              ))}
            </nav>
            <nav className="app-nav-group" aria-label="Help navigation">
              <span className="app-nav-heading">Help</span>
              {helpNav.map((item) => (
                <SidebarLink
                  key={item.to}
                  item={item}
                  pathname={pathname}
                  collapsed={collapsed}
                  onClick={() => setMobileOpen(false)}
                />
              ))}
            </nav>
            {user.role === "admin" && (
              <nav className="app-nav-group app-admin-nav" aria-label="Administrator navigation">
                <span className="app-nav-heading">Administration</span>
                <SidebarLink
                  item={{
                    to: adminDestination,
                    label: "Operations",
                    icon: <ShieldCheck size={17} />,
                    exact: true,
                  }}
                  pathname={pathname}
                  collapsed={collapsed}
                  onClick={() => setMobileOpen(false)}
                />
              </nav>
            )}
          </>
        )}
      </div>
      <div className="app-sidebar-foot">
        <button
          type="button"
          className="app-sidebar-collapse"
          onClick={toggleCollapsed}
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
        >
          {collapsed ? <ChevronRight size={17} /> : <ChevronLeft size={17} />}
          <span>{collapsed ? "Expand" : "Collapse"}</span>
        </button>
        <button type="button" className="app-sidebar-signout" onClick={signOut}>
          <LogOut size={16} /> <span>Sign out</span>
        </button>
      </div>
    </aside>
  );

  return (
    <div className={`app-shell ${collapsed ? "sidebar-collapsed" : ""} ${mobileOpen ? "mobile-nav-open" : ""}`}>
      <header className="app-header">
        <button
          type="button"
          ref={menu} className="icon-button app-mobile-menu"
          aria-label={mobileOpen ? "Close navigation" : "Open navigation"}
          aria-expanded={mobileOpen}
          aria-controls="app-sidebar"
          onClick={() => setMobileOpen((current) => !current)}
        >
          {mobileOpen ? <X size={19} /> : <Menu size={19} />}
        </button>
        <Logo to={adminVariant ? "/admin" : "/dashboard"} wordmark />
        <div className="app-header-context">
          <Link to={adminVariant ? "/admin" : "/dashboard"}>{adminVariant ? "Administration" : "Workspace"}</Link>
          <ChevronRight size={14} aria-hidden="true"/>
          <span>{adminVariant ? (pathname.endsWith("legal-operations") ? "Legal" : "Operations") : section ?? "Create instance"}</span>
        </div>
        <div className="app-header-actions">
          <Link to="/docs" className="app-header-link" aria-label="Docs">
            <BookOpen size={16} /> <span>Docs</span>
          </Link>
          {!adminVariant && billingSummary && (() => {
            const real = billingSummary.real && "balance_usd" in billingSummary.real ? billingSummary.real : null;
            const amount = real
              ? real.available_after_open_usage_usd
              : billingSummary.available_after_open_usage_usd;
            return (
              <Link
                to="/dashboard/billing"
                className={`app-balance-pill ${real?.low_balance ? "is-low" : ""}`}
                aria-label={`Available USD service credit: ${formatUsd(amount, 2)}`}
              >
                <Wallet size={15} />
                <span>{formatUsd(amount, 2)}</span>
                {real?.low_balance && <i aria-hidden="true" />}
              </Link>
            );
          })()}
          <ThemeToggle />
          {!adminVariant && (
            <div className="app-popover-wrap" ref={notificationRef}>
              <button
                type="button"
                className="icon-button app-notification-button"
                aria-label={`Notifications${unreadCount ? `, ${unreadCount} unread` : ""}`}
                aria-expanded={notificationsOpen}
                onClick={() => {
                  setNotificationsOpen((current) => !current);
                  setAccountOpen(false);
                  void refreshNotifications();
                }}
              >
                <Bell size={17} />
                {unreadCount > 0 && <span>{unreadCount > 99 ? "99+" : unreadCount}</span>}
              </button>
              {notificationsOpen && (
                <div className="app-popover app-notifications" role="dialog" aria-label="Notifications">
                  <div className="app-popover-head">
                    <strong>Notifications</strong>
                    {unreadCount > 0 && <Badge tone="blue">{unreadCount} unread</Badge>}
                  </div>
                  {notificationError ? (
                    <p className="app-popover-empty" role="alert">{notificationError}</p>
                  ) : notifications?.items.length ? (
                    <div className="app-notification-list">
                      {notifications.items.map((item) => (
                        <Link key={item.id} to={item.href} className="app-notification-item">
                          <span className="unread-dot" aria-hidden="true" />
                          <span>
                            <strong>{item.subject}</strong>
                            <small>{item.detail ?? `Support replied · ${item.status.replaceAll("_", " ").toLowerCase()}`}</small>
                          </span>
                        </Link>
                      ))}
                    </div>
                  ) : (
                    <p className="app-popover-empty">
                      No unread notifications. Billing notices and support replies appear here.
                    </p>
                  )}
                </div>
              )}
            </div>
          )}
          <div className="app-popover-wrap app-account-wrap" ref={accountRef}>
            <button
              type="button"
              className="app-account-button"
              aria-haspopup="menu"
              aria-expanded={accountOpen}
              onClick={() => {
                setAccountOpen((current) => !current);
                setNotificationsOpen(false);
              }}
            >
              <span className="avatar">{user.display_name.slice(0, 1).toUpperCase()}</span>
              <span className="app-account-copy">
                <strong>{user.display_name}</strong>
                <small>{user.email}</small>
              </span>
              <ChevronDown size={15} />
            </button>
            {accountOpen && (
              <div className="app-popover app-account-menu" role="menu">
                <div className="app-account-summary">
                  <strong>{user.display_name}</strong>
                  <small>{user.email}</small>
                  <Badge tone={user.status === "APPROVED" ? "green" : "amber"}>
                    {user.status.replaceAll("_", " ")}
                  </Badge>
                </div>
                <Link to="/dashboard" role="menuitem">Overview</Link>
                <Link to="/dashboard/billing" role="menuitem">Usage & billing</Link>
                <Link to="/dashboard/security" role="menuitem">Security activity</Link>
                <button type="button" role="menuitem" onClick={signOut}>
                  <LogOut size={15} /> Sign out
                </button>
              </div>
            )}
          </div>
        </div>
      </header>
      {mobileOpen && (
        <button
          type="button"
          className="app-sidebar-scrim"
          aria-label="Close navigation"
          onClick={() => setMobileOpen(false)}
        />
      )}
      {sidebar}
      <div id="main-content" tabIndex={-1} className="app-content"><WalletContext.Provider value={billingSummary}>{children}</WalletContext.Provider></div>
    </div>
  );
}
