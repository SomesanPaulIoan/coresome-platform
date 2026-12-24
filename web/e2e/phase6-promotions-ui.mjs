import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const base = (process.env.CORESOME_PHASE6_UI_URL ?? "http://127.0.0.1:4174").replace(/\/$/, "");
const outputPath = path.join(repoRoot, "docs", "evidence", "phase6", "promotions-browser.json");
const now = new Date().toISOString();
const campaignId = "camp-phase6-ui";

const evidence = {
  phase: "6-promotions-browser",
  mode: "local-mocked-api",
  credentials_recorded: false,
  passed: false,
  checks: {},
  browser_events: [],
};

let campaign = {
  id: campaignId,
  name: "Selected early users",
  notes: "Approved outreach cohort",
  enabled: false,
  status: "DISABLED",
  credit_amount_usd: 10,
  credit_amount_exact_usd: "10.00000000",
  invitation_expires_days: 14,
  credit_expires_days: 60,
  max_invitations: 20,
  max_redemptions: 20,
  max_face_value_usd: 200,
  max_face_value_exact_usd: "200.00000000",
  created_at: now,
  updated_at: now,
  enabled_at: null,
  archived_at: null,
  invitations_total: 0,
  invitations_remaining: 20,
  invitations_unused: 0,
  invitations_expired: 0,
  invitations_revoked: 0,
  invitations_redeemed: 0,
  approved_redemptions: 0,
  conversion_rate: 0,
  grants: 0,
  redemptions_remaining: 20,
  face_value_remaining_usd: 200,
  initial_credit_usd: 0,
  remaining_credit_usd: 0,
  consumed_credit_usd: 0,
  expired_credit_usd: 0,
};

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
    locations: [],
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
  support: { total_tickets: 0, active_tickets: 0, unread_tickets: 0 },
  launch_state: { public_access: false, public_launch_blocked: true, blockers: ["test launch gate"] },
};

const browser = await chromium.launch({
  executablePath: process.env.CORESOME_CHROME ?? "/usr/bin/google-chrome",
  headless: true,
  args: ["--no-sandbox", "--no-proxy-server"],
});

try {
  const context = await browser.newContext({ viewport: { width: 1200, height: 900 } });
  const page = await context.newPage();
  page.on("pageerror", (error) => evidence.browser_events.push(String(error).slice(0, 300)));
  await context.route("**/api/v1/**", async (route) => {
    const request = route.request();
    const pathname = new URL(request.url()).pathname;
    const json = (body, status = 200) => route.fulfill({
      status,
      contentType: "application/json",
      body: JSON.stringify(body),
    });
    if (pathname === "/api/v1/auth/session") {
      return json({
        authenticated: true,
        user: {
          id: "usr-admin",
          email: "owner@coresome.test",
          display_name: "Owner",
          role: "admin",
          status: "APPROVED",
          email_verified: true,
          can_deploy: true,
          credit_balance_usd: 0,
          created_at: now,
          approved_at: now,
          last_login_at: now,
        },
      });
    }
    if (pathname === "/api/v1/account/notifications") return json({ unread_count: 0, items: [] });
    if (pathname === "/api/v1/account/preferences") return json({ ok: true });
    if (pathname === "/api/v1/admin/overview") return json(adminOverview);
    if (pathname === "/api/v1/admin/promotions") {
      return json({
        generated_at: now,
        campaigns: [campaign],
        totals: {
          campaigns: 1,
          enabled_campaigns: campaign.enabled ? 1 : 0,
          invitations: 0,
          maximum_invitations: 20,
          redeemed: 0,
          maximum_redemptions: 20,
          approved_redemptions: 0,
          grants: 0,
          initial_credit_usd: 0,
          maximum_face_value_usd: 200,
          remaining_credit_usd: 0,
          consumed_credit_usd: 0,
          expired_credit_usd: 0,
        },
        policy: {
          initial_campaign_default: "disabled",
          suggested_credit_usd: 10,
          one_initial_grant_per_account: true,
          withdrawable: false,
          transferable: false,
          cash_refundable: false,
          paid_credit_conversion: false,
          use_expiring_credit_first: true,
        },
      });
    }
    if (pathname === `/api/v1/admin/promotions/campaigns/${campaignId}` && request.method() === "PUT") {
      const body = request.postDataJSON();
      campaign = {
        ...campaign,
        enabled: Boolean(body.enabled),
        status: body.archived ? "ARCHIVED" : body.enabled ? "ACTIVE" : "DISABLED",
        enabled_at: body.enabled ? now : campaign.enabled_at,
      };
      return json(campaign);
    }
    if (pathname === "/api/v1/admin/promotions/batches" && request.method() === "POST") {
      campaign = { ...campaign, invitations_total: 1, invitations_unused: 1, invitations_remaining: 19 };
      return json({
        batch_id: "batch-ui-1",
        campaign_id: campaignId,
        label: "Personal outreach",
        count: 1,
        created_at: now,
        invitations: [{
          invitation_id: "hash-fixture-only",
          invite_code: "cor_fixture_only_not_a_production_code",
          share_url: "https://coresome.eu/register#invite=cor_fixture_only_not_a_production_code",
          email: null,
          expires_at: now,
        }],
        notice: "Invitation codes are shown once.",
      }, 201);
    }
    return json({});
  });

  await page.goto(`${base}/admin?tab=promotions`, { waitUntil: "domcontentloaded", timeout: 30_000 });
  await page.getByRole("heading", { name: "Invitations & promotions", exact: true }).waitFor();
  await page.getByRole("heading", { name: "Selected early users", exact: true }).waitFor();
  assert.match(await page.locator("body").innerText(), /DISABLED/);
  evidence.checks.campaign_list_rendered = true;

  await page.getByRole("button", { name: "Enable campaign" }).click();
  const activate = page.getByRole("button", { name: "Activate campaign" });
  assert.equal(await activate.isDisabled(), true);
  await page.getByRole("checkbox").check();
  assert.equal(await activate.isDisabled(), false);
  await activate.click();
  await page.getByRole("button", { name: "Invite batch" }).waitFor();
  assert.match(await page.locator("body").innerText(), /ACTIVE/);
  evidence.checks.explicit_activation_confirmation = true;

  await page.getByRole("button", { name: "Invite batch" }).click();
  await page.getByRole("button", { name: "Generate one-time links" }).click();
  await page.getByText("https://coresome.eu/register#invite=cor_fixture_only_not_a_production_code", { exact: true }).waitFor();
  evidence.checks.shareable_fragment_link_rendered = true;
  await page.getByRole("button", { name: "Done" }).click();

  await page.setViewportSize({ width: 390, height: 844 });
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1), false);
  evidence.checks.mobile_no_overflow = true;
  evidence.checks.zero_page_errors = evidence.browser_events.length === 0;
  evidence.passed = Object.values(evidence.checks).every(Boolean);
  await context.close();
} finally {
  await browser.close();
  fs.mkdirSync(path.dirname(outputPath), { recursive: true, mode: 0o700 });
  fs.writeFileSync(outputPath, JSON.stringify(evidence, null, 2) + "\n", { mode: 0o600 });
}

assert.equal(evidence.passed, true, JSON.stringify(evidence));
console.log(JSON.stringify({ passed: true, checks: evidence.checks }));
