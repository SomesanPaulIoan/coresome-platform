import assert from "node:assert/strict";
import { chromium } from "@playwright/test";

const baseUrl = (
  process.env.CORESOME_ADMIN_NAV_LOCAL_URL ?? "http://127.0.0.1:4173"
).replace(/\/$/, "");
const browser = await chromium.launch({
  executablePath: process.env.CORESOME_CHROME ?? "/usr/bin/google-chrome",
  headless: true,
  args: ["--no-sandbox", "--no-proxy-server"],
});

const now = "2026-12-20T09:00:00Z";
const ticket = {
  id: "sup-navigation-test",
  subject: "Navigation regression ticket",
  status: "OPEN",
  category: "technical_issue",
  category_label: "Technical issue",
  updated_at: now,
  created_at: now,
  unread: false,
  customer: {
    id: "usr-customer",
    display_name: "Customer Tester",
    email: "customer@coresome.test",
  },
  assigned_to: null,
};

function session(role, adminOrigin) {
  const admin = role === "admin";
  return {
    authenticated: true,
    user: {
      id: admin ? "usr-admin" : "usr-customer",
      email: admin ? "owner@coresome.test" : "customer@coresome.test",
      display_name: admin ? "Owner" : "Customer Tester",
      role,
      status: "APPROVED",
      email_verified: true,
      can_deploy: true,
      credit_balance_usd: admin ? 500 : 125,
      admin_origin: adminOrigin ?? null,
      created_at: now,
      approved_at: now,
      last_login_at: now,
    },
  };
}

const adminOverview = {
  generated_at: now,
  infrastructure: {
    summary: { hosts_online: 4, hosts_total: 4 },
    standard_package: {
      hardware_qualified_gpus: 20,
      rentable_gpus: 20,
      currently_available_gpus: 20,
      capacity_shortfall: 0,
    },
    operations: {},
    locations: [
      {
        id: "loc_bistrita",
        name: "Bistrița, Romania",
        country_code: "RO",
        status: "OPERATIONAL",
        hosts_total: 3,
        hosts_online: 3,
        gpus_installed: 15,
        hardware_qualified_gpus: 15,
        standard_package_rentable_gpus: 15,
        currently_available_gpus: 15,
        reserved_or_rented_gpus: 0,
        physical_storage_available_bytes: 4 * 1024 ** 4,
        hosts: [{ host_id: "rig1", name: "Rig 1", status: "ONLINE" }],
      },
    ],
    hosts: [],
    gpus: [],
    standard_capacity: [],
    model_cache: [],
  },
  customers: [],
  instances: [],
  pricing: [],
  standard_package_policy: {
    vcpus_per_gpu: 8,
    ram_ratio_to_nominal_vram: 1,
    included_storage_gib_per_gpu: 20,
    additional_storage_gib_month_usd: 0.03,
    policy_version: 1,
    updated_at: now,
  },
  templates: [],
  security_events: [],
  support: { total_tickets: 1, active_tickets: 1, unread_tickets: 0 },
  launch_state: {
    public_access: false,
    public_launch_blocked: true,
    blockers: ["test launch gate"],
  },
};

async function installRoutes(context, role, adminOrigin = null) {
  await context.route("**/api/v1/**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const ok = (body) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(body),
      });
    if (path === "/api/v1/auth/session") return ok(session(role, adminOrigin));
    if (path === "/api/v1/account/notifications") {
      return ok({ unread_count: 0, items: [] });
    }
    if (path === "/api/v1/account/preferences") return ok({ ok: true });
    if (path === "/api/v1/dashboard") {
      return ok({
        generated_at: now,
        summary: {
          account_status: "APPROVED",
          can_deploy: true,
          running_instances: 0,
          active_instances: 0,
          reserved_gpus: 0,
          balance_usd: 125,
          open_usage_usd: 0,
          available_after_open_usage_usd: 125,
          current_spending_rate_usd: 0,
          estimated_remaining_seconds: null,
          support_unread_count: 0,
        },
        recent_instances: [],
        recent_activity: [],
        notifications: [],
      });
    }
    if (path === "/api/v1/admin/overview") {
      if (role !== "admin") {
        return route.fulfill({
          status: 403,
          contentType: "application/json",
          body: JSON.stringify({ error: "ADMIN_REQUIRED" }),
        });
      }
      return ok(adminOverview);
    }
    if (path === "/api/v1/admin/support/tickets") {
      return ok({
        tickets: [ticket],
        total: 1,
        limit: 25,
        offset: 0,
        has_more: false,
        categories: {},
        statuses: {},
      });
    }
    if (path === `/api/v1/admin/support/tickets/${ticket.id}`) {
      return ok({
        ...ticket,
        description: "Queue navigation test",
        messages: [],
        can_reply: true,
        deployment: null,
      });
    }
    return route.fulfill({
      status: 404,
      contentType: "application/json",
      body: JSON.stringify({ error: "NOT_FOUND", path }),
    });
  });
}

try {
  // The public-origin administrator link uses the private origin in the same
  // tab and no longer renders an external-window affordance.
  const linkContext = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  await installRoutes(linkContext, "admin", "http://localhost:4173");
  const linkPage = await linkContext.newPage();
  await linkPage.goto(`${baseUrl}/dashboard`, { waitUntil: "domcontentloaded" });
  await linkPage.locator(".overview-page").waitFor({ timeout: 30_000 });
  const externalDestination = linkPage
    .locator(".app-admin-nav")
    .getByRole("link", { name: "Operations", exact: true });
  assert.equal(await externalDestination.getAttribute("href"), "http://localhost:4173/admin");
  assert.equal(await externalDestination.getAttribute("target"), null);
  assert.equal(await externalDestination.locator(".app-nav-external").count(), 0);
  await linkContext.close();

  // The URL query is the source of truth for admin sections, including reload
  // and browser back/forward traversal.
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  await installRoutes(context, "admin", baseUrl);
  const page = await context.newPage();
  const pageErrors = [];
  page.on("pageerror", (error) => pageErrors.push(error.name));
  await page.goto(`${baseUrl}/dashboard`, { waitUntil: "domcontentloaded" });
  await page.locator(".overview-page").waitFor({ timeout: 30_000 });
  const operationsLink = page.getByRole("link", { name: "Operations", exact: true });
  assert.equal(await operationsLink.getAttribute("target"), null);
  await operationsLink.click();
  await page.waitForURL(`${baseUrl}/admin`);
  await page.getByRole("heading", { name: "Operations", exact: true }).waitFor();
  await page.getByRole("heading", { name: "Infrastructure locations" }).waitFor();
  assert.equal(await page.locator(".admin-support").count(), 0);
  assert.equal(
    await page.getByRole("link", { name: "Operations", exact: true }).getAttribute("aria-current"),
    "page",
  );

  await page.getByRole("link", { name: "Support queue", exact: true }).click();
  await page.waitForURL(`${baseUrl}/admin?tab=support`);
  await page.getByRole("heading", { name: "Support queue", exact: true }).waitFor();
  await page.getByRole("heading", { name: "Ticket queue" }).waitFor();
  await page.locator(".admin-support-queue").getByText(ticket.subject, { exact: true }).waitFor();
  assert.equal(
    await page.getByRole("link", { name: "Support queue", exact: true }).getAttribute("aria-current"),
    "page",
  );

  await page.reload({ waitUntil: "domcontentloaded" });
  await page.getByRole("heading", { name: "Support queue", exact: true }).waitFor();
  await page.locator(".admin-support-queue").getByText(ticket.subject, { exact: true }).waitFor();
  await page.getByRole("link", { name: "Operations", exact: true }).click();
  await page.waitForURL(`${baseUrl}/admin`);
  await page.getByRole("heading", { name: "Operations", exact: true }).waitFor();
  await page.goBack();
  await page.waitForURL(`${baseUrl}/admin?tab=support`);
  await page.getByRole("heading", { name: "Support queue", exact: true }).waitFor();
  await page.goForward();
  await page.waitForURL(`${baseUrl}/admin`);
  await page.getByRole("heading", { name: "Operations", exact: true }).waitFor();

  await page.getByRole("link", { name: "Customer workspace", exact: true }).click();
  await page.waitForURL(`${baseUrl}/dashboard`);
  await page.locator(".overview-page").waitFor({ timeout: 30_000 });
  assert.equal(await page.locator(".app-admin-nav").count(), 1);
  assert.deepEqual(pageErrors, []);
  await context.close();

  const deniedContext = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  await installRoutes(deniedContext, "customer");
  const deniedPage = await deniedContext.newPage();
  await deniedPage.goto(`${baseUrl}/admin?tab=support`, { waitUntil: "domcontentloaded" });
  await deniedPage.getByText("Administrator access required", { exact: true }).waitFor({ timeout: 30_000 });
  await deniedContext.close();

  console.log("ADMIN_NAVIGATION_LOCAL_OK operations=true support=true history=true same_tab=true unauthorized=true");
} finally {
  await browser.close();
}
