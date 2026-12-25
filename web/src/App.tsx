import React, { useCallback, useEffect, useState } from "react";
import { api } from "./api";
import { AdminMfaStepUpDialog } from "./AdminMfaStepUpDialog";
import { AdminPage } from "./AdminPage";
import { AppShell } from "./AppShell";
import { AppDeployPage, AppsCatalogPage } from "./AppsPages";
import { AuthPage } from "./AuthPages";
import {
  LoadingBlock,
  SiteFooter,
  SiteHeader
} from "./components";
import { DashboardPage } from "./DashboardPages";
import { DeployPage } from "./DeployPage";
import { InstancePage } from "./InstancePage";
import {
  AcceptableUsePolicyPage,
  LegalDocumentPage,
  LegalCompanyPage,
  LegalCenterPage,
  PaymentCreditPolicyPage,
  PrivacyPage,
  RefundPolicyPage,
  SecuritySharedResponsibilityPage,
  StorageRetentionPolicyPage,
  TermsPage,
} from "./LegalPages";
import {
  AccountLegalPanel,
  PublicWithdrawalPage,
} from "./LegalOperationsPages";
import { AdminLegalOperationsPanel } from "./AdminLegalOperationsPanel";
import {
  AboutPage,
  ContactPage,
  FaqPage,
  GpuCloudPage,
  LandingPage,
  NotFoundPage,
  PricingPage,
  StatusPage,
} from "./MarketingPages";
import { DocsPortal } from "./docs/DocsPortal";
import { RouterProvider, useRouter } from "./router";
import { SupportTicketPage } from "./SupportPages";
import { setThemePreference } from "./theme";

import type { SessionResponse, User } from "./types";

const WorkspacePage = React.lazy(async () => ({
  default: (await import("./WorkspacePage")).WorkspacePage
}));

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
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  const refreshSession = useCallback(async () => {
    try {
      const session = await api<SessionResponse>("/api/v1/auth/session");
      setUser(session.authenticated ? session.user : null);
    } catch {
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshSession();
  }, [refreshSession]);

  useEffect(() => {
    if (user?.theme_preference) {
      setThemePreference(user.theme_preference, false);
    }
  }, [user?.id, user?.theme_preference]);

  const authRoute = [
    "/login",
    "/register",
    "/forgot-password",
    "/reset-password",
    "/verify-email"
  ].includes(pathname);
  const protectedRoute =
    pathname === "/dashboard" ||
    pathname.startsWith("/dashboard/") ||
    pathname === "/deploy" ||
    pathname === "/apps/deploy" ||
    pathname === "/admin" ||
    pathname.startsWith("/admin/");
  const docsRoute = pathname === "/docs" || pathname.startsWith("/docs/");
  const shellRoute =
    protectedRoute ||
    (Boolean(user) &&
      (pathname === "/gpus" || pathname === "/apps"));

  useEffect(() => {
    if (!loading && protectedRoute && !user) {
      navigate(`/login?next=${encodeURIComponent(pathname + window.location.search)}`, {
        replace: true
      });
    }
  }, [loading, protectedRoute, user, pathname, navigate]);

  let page: React.ReactNode;
  const legalDocumentRoute = pathname.match(/^\/legal\/(en|ro)\/([a-z0-9-]+)$/);
  if (authRoute) {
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
    page = <AuthPage mode={mode} refreshSession={refreshSession} user={user} />;
  } else if (protectedRoute && (loading || !user)) {
    page = (
      <main className="page">
        <div className="container">
          <LoadingBlock label="Checking your session" />
        </div>
      </main>
    );
  } else if (pathname === "/") {
    page = <LandingPage />;
  } else if (pathname === "/gpus") {
    page = <GpuCloudPage />;
  } else if (pathname === "/apps") {
    page = <AppsCatalogPage />;
  } else if (pathname === "/apps/deploy") {
    page = <AppDeployPage user={user!} />;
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
  } else if (pathname === "/privacy") {
    page = <PrivacyPage />;
  } else if (pathname === "/terms") {
    page = <TermsPage />;
  } else if (pathname === "/acceptable-use") {
    page = <AcceptableUsePolicyPage />;
  } else if (pathname === "/payment-credit-policy") {
    page = <PaymentCreditPolicyPage />;
  } else if (pathname === "/refund-policy") {
    page = <RefundPolicyPage />;
  } else if (pathname === "/storage-retention-policy") {
    page = <StorageRetentionPolicyPage />;
  } else if (pathname === "/security-shared-responsibility") {
    page = <SecuritySharedResponsibilityPage />;
  } else if (legalDocumentRoute) {
    page = (
      <LegalDocumentPage
        language={legalDocumentRoute[1] as "en" | "ro"}
        slug={legalDocumentRoute[2]}
      />
    );
  } else if (pathname === "/withdraw") {
    page = <PublicWithdrawalPage />;
  } else if (pathname === "/legal-center") {
    page = <LegalCenterPage language={query.get("lang") === "ro" ? "ro" : "en"} />;
  } else if (pathname === "/legal") {
    page = <LegalCompanyPage />;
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
      <InstancePage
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
          {page}
        </AppShell>
      ) : (
        <div id="main-content">{page}</div>
      )}
      {showMarketingFooter && <SiteFooter />}
      {pathname === "/" && !authRoute && <SiteFooter />}
      <AdminMfaStepUpDialog />
    </>
  );
}
