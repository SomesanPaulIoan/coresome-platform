/// <reference types="vite/client" />
import { Measurement } from "./home/Measurement";
import { Operations } from "./Activity";
import React, { useCallback, useEffect, useRef, useState } from "react";
import { api } from "./api";
import { AdminMfaStepUpDialog } from "./AdminMfaStepUpDialog";

import { LandingPage } from "./home/LandingPage";
import { AppShell } from "./AppShell";
const AppDeployPage = React.lazy(async () => ({default: (await import("./AppsPages")).AppDeployPage}));
const AppsCatalogPage = React.lazy(async () => ({default: (await import("./AppsPages")).AppsCatalogPage}));
const EarlyAccess = React.lazy(() => import("./home/EarlyAccess"));
const Gallery = React.lazy(() => import("./home/Gallery"));
const ComputePage = React.lazy(async () => ({default:(await import("./home/Compute")).ComputePage}));
const Showcase = React.lazy(() => import("./Showcase"));
import {
  LoadingBlock,
  SiteFooter,
  SiteHeader
} from "./components";
import {
  AccountLegalPanel,
  PublicWithdrawalPage,
} from "./LegalOperationsPages";
import {
  AboutPage,
  ContactPage,
  FaqPage,
  GpuCloudPage,
  NotFoundPage,
  PricingPage,
  StatusPage,
} from "./MarketingPages";
import { RouterProvider, useRouter } from "./router";
import { SupportTicketPage } from "./SupportPages";
import { setThemePreference, THEME_EVENT } from "./theme";
import type { ThemePreference } from "./theme";

import type { SessionResponse, User } from "./types";

const WorkspacePage = React.lazy(async () => ({
  default: (await import("./WorkspacePage")).WorkspacePage
}));
const AdminPage = React.lazy(async () => ({
  default: (await import("./AdminPage")).AdminPage
}));
const AdminLegalOperationsPanel = React.lazy(async () => ({
  default: (await import("./AdminLegalOperationsPanel")).AdminLegalOperationsPanel
}));
const DashboardPage = React.lazy(async () => ({
  default: (await import("./DashboardPages")).DashboardPage
}));
const DeployPage = React.lazy(async () => ({
  default: (await import("./DeployPage")).DeployPage
}));
const InstancePage = React.lazy(async () => ({
  default: (await import("./InstancePage")).InstancePage
}));
const DocsPortal = React.lazy(async () => ({
  default: (await import("./docs/DocsPortal")).DocsPortal
}));
const AuthPage = React.lazy(async () => ({
  default: (await import("./AuthPages")).AuthPage
}));
const LegalPage = React.lazy(async () => ({
  default: (await import("./LegalPages")).LegalPage
}));

const legalPaths = new Set([
  "/privacy", "/terms", "/acceptable-use", "/payment-credit-policy", "/refund-policy",
  "/storage-retention-policy", "/security-shared-responsibility", "/legal-center", "/legal",
]);

export function App() {
  if (window.location.pathname.startsWith("/w/")) {
    return (
      <RouterProvider>
        <React.Suspense fallback={<LoadingBlock />}><WorkspacePage /></React.Suspense>
      </RouterProvider>
    );
  }
  return (
    <RouterProvider>
      <AppFrame />
    </RouterProvider>
  );
}

function AppFrame() {
  const { pathname, query, navigate } = useRouter();
  useEffect(()=>{
    const titles:Record<string,string> = {
      "/":"European GPU Cloud & AI Applications","/gpu-cloud":"European GPU cloud for developers",
      "/gpus":"Dedicated GPU rental in Europe","/early-access":"Founding Beta · Your first $10 are on us.","/about":"About our European infrastructure",
      "/apps":"AI applications","/apps/image":"Image Studio","/apps/video":"Creator Studio","/showcase":"Made on Coresome",
      "/pricing":"GPU Cloud pricing","/apps/llm":"LLM inference hosting","/apps/training":"AI training infrastructure",
      "/apps/development":"PyTorch GPU cloud and CUDA development",
    };
    if (titles[pathname]) document.title = "Coresome — "+titles[pathname];
    else if (!pathname.startsWith("/docs")) document.title = "Coresome";
    if (titles[pathname] || pathname.startsWith("/showcase/")) {
      document.querySelector('link[rel="canonical"]')?.setAttribute("href","https://coresome.eu"+pathname);
    }
    if ((pathname === "/" || pathname === "/about") && location.hash) {
      const target = document.getElementById(location.hash.slice(1));
      if (target?.closest("main.home")) target.scrollIntoView({ behavior: "instant" });
    }
  },[pathname]);
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const sessionUser = useRef<User | null>(null);
  const lastThemeChange = useRef<{ manual: boolean; preference: ThemePreference } | null>(null);
  const themeWrites = useRef(Promise.resolve());

  const saveTheme = useCallback((accountId: string, theme: ThemePreference) => {
    themeWrites.current = themeWrites.current.then(async () => {
      if (sessionUser.current?.id === accountId) {
        await api("/api/v1/account/preferences", { method: "PUT", body: { theme } });
      }
    }).catch(() => undefined);
  }, []);

  const refreshSession = useCallback(async () => {
    const themeAtStart = lastThemeChange.current;
    try {
      const session = await api<SessionResponse>("/api/v1/auth/session");
      const previous = sessionUser.current;
      const current = session.authenticated ? session.user : null;
      sessionUser.current = current;
      if (current && previous?.id !== current.id) {
        const change = lastThemeChange.current;
        if (previous === null && change && change !== themeAtStart) {
          // A different tab saves its own choice. Ignore this older session snapshot.
          if (change.manual) saveTheme(current.id, change.preference);
        } else if (current.theme_preference) {
          setThemePreference(current.theme_preference, false);
          window.dispatchEvent(new Event(THEME_EVENT));
        }
      }
      setUser(current);
    } catch {
      sessionUser.current = null;
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, [saveTheme]);

  useEffect(() => {
    function themeChanged(event: Event) {
      const detail = (event as CustomEvent<typeof lastThemeChange.current>).detail;
      if (!detail) return;
      lastThemeChange.current = detail;
      if (detail.manual && sessionUser.current) saveTheme(sessionUser.current.id, detail.preference);
    }
    window.addEventListener(THEME_EVENT, themeChanged);
    void refreshSession();
    return () => window.removeEventListener(THEME_EVENT, themeChanged);
  }, [refreshSession, saveTheme]);

  const authRoute = [
    "/login",
    "/register",
    "/forgot-password",
    "/reset-password",
    "/verify-email"
  ].includes(pathname);
  const registrationRoute = pathname === "/register";
  const protectedRoute =
    pathname === "/dashboard" ||
    pathname.startsWith("/dashboard/") ||
    pathname === "/deploy" ||
    pathname === "/admin" ||
    pathname.startsWith("/admin/");
  const docsRoute = pathname === "/docs" || pathname.startsWith("/docs/");
  const appsRoute = pathname === "/apps" || pathname.startsWith("/apps/");
  const shellRoute =
    protectedRoute ||
    (Boolean(user) &&
      (pathname === "/gpus" || appsRoute));

  useEffect(() => {
    if (!loading && protectedRoute && !user) {
      navigate(`/login?next=${encodeURIComponent(pathname + window.location.search)}`, {
        replace: true
      });
    } else if (registrationRoute && user) {
      navigate("/dashboard", { replace: true });
    }
  }, [loading, protectedRoute, registrationRoute, user, pathname, navigate]);

  let page: React.ReactNode;
  const legalDocumentRoute = pathname.match(/^\/legal\/(en|ro)\/([a-z0-9-]+)$/);
  if ((protectedRoute && (loading || !user)) || (registrationRoute && (loading || user))) {
    page = (
      <main className="page">
        <div className="container">
          <LoadingBlock label="Checking your session" />
        </div>
      </main>
    );
  } else if (import.meta.env.DEV && pathname === "/design-system") {
    page = <Showcase />;
  } else if (authRoute) {
    const mode =
      pathname === "/register"
        ? "register"
        : pathname === "/forgot-password"
          ? "forgot"
          : pathname === "/reset-password"
            ? "reset"
            : pathname === "/verify-email"
              ? "verify"
              : "login";
    page = <AuthPage mode={mode} refreshSession={refreshSession} />;
  } else if (pathname === "/") {
    page = <LandingPage />;
  } else if (pathname === "/early-access") {
    page = <EarlyAccess />;
  } else if (pathname === "/showcase" || pathname.startsWith("/showcase/")) {
    page = <Gallery key={pathname} slug={pathname.slice(10)}/>;
  } else if (pathname === "/gpu-cloud") {
    page = <ComputePage/>;
  } else if (pathname === "/gpus") {
    page = <GpuCloudPage />;
  } else if (pathname === "/apps/deploy") {
    page = <AppDeployPage key={query.toString()} user={user} />;
  } else if (appsRoute) {
    page = <AppsCatalogPage user={user} />;
  } else if (pathname === "/pricing") {
    page = <PricingPage />;
  } else if (docsRoute) {
    page = <DocsPortal pathname={pathname} />;
  } else if (pathname === "/about") {
    page = <AboutPage />;
  } else if (pathname === "/faq") {
    page = <FaqPage />;
  } else if (pathname === "/contact") {
    page = <ContactPage />;
  } else if (pathname === "/status") {
    page = <StatusPage />;
  } else if (legalDocumentRoute || legalPaths.has(pathname)) {
    page = <LegalPage
      pathname={pathname}
      language={(legalDocumentRoute?.[1] ?? query.get("lang")) === "ro" ? "ro" : "en"}
      slug={legalDocumentRoute?.[2]}
    />;
  } else if (pathname === "/withdraw") {
    page = <PublicWithdrawalPage />;
  } else if (pathname === "/dashboard") {
    page = <DashboardPage user={user!} section="overview" />;
  } else if (pathname === "/dashboard/instances") {
    page = <DashboardPage user={user!} section="instances" />;
  } else if (pathname === "/dashboard/billing") {
    page = <DashboardPage user={user!} section="billing" />;
  } else if (pathname === "/dashboard/ssh-keys") {
    page = <DashboardPage user={user!} section="ssh-keys" />;
  } else if (pathname === "/dashboard/security") {
    page = <DashboardPage user={user!} section="security" />;
  } else if (pathname === "/dashboard/legal") {
    page = <AccountLegalPanel />;
  } else if (pathname === "/dashboard/support") {
    page = <DashboardPage user={user!} section="support" />;
  } else if (pathname.startsWith("/dashboard/support/")) {
    page = (
      <SupportTicketPage
        ticketId={decodeURIComponent(pathname.split("/")[3] ?? "")}
      />
    );
  } else if (pathname.startsWith("/dashboard/instances/")) {
    page = (
      <InstancePage key={pathname}
        deploymentId={decodeURIComponent(pathname.split("/")[3] ?? "")}
      />
    );
  } else if (pathname === "/deploy") {
    page = <DeployPage user={user!} />;
  } else if (pathname === "/admin") {
    page = <AdminPage user={user!} />;
  } else if (pathname === "/admin/legal-operations") {
    page = <AdminLegalOperationsPanel />;
  } else {
    page = <NotFoundPage />;
  }

  const showMarketingFooter =
    !authRoute &&
    !shellRoute &&
    pathname !== "/";
  const useAppShell = shellRoute && !loading && Boolean(user);

  return (
    <>
      <a className="skip-link" href="#main-content">Skip to main content</a>
      {!authRoute && !shellRoute && !docsRoute && <SiteHeader authenticated={Boolean(user)} />}
      {useAppShell ? (
        <AppShell
          user={user!}
          adminVariant={
            (pathname === "/admin" || pathname.startsWith("/admin/")) &&
            user!.role === "admin"
          }
        >
          <React.Suspense fallback={<LoadingBlock />}>{page}</React.Suspense>
        </AppShell>
      ) : (
        <div id="main-content" className={showMarketingFooter ? "public-content" : undefined} tabIndex={-1}><React.Suspense fallback={<LoadingBlock />}>{page}</React.Suspense></div>
      )}
      <Measurement />
      {showMarketingFooter && <SiteFooter />}
      {pathname === "/" && !authRoute && <SiteFooter />}
      <Operations />
      <AdminMfaStepUpDialog />
    </>
  );
}
