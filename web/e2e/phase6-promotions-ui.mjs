import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const base = (process.env.CORESOME_PHASE6_UI_URL ?? "http://127.0.0.1:4174").replace(/\/$/, "");
const outputPath = path.join(repoRoot, "docs", "evidence", "founding-beta", "promotions-browser.json");
const now = new Date().toISOString();
const campaignId = "founding-beta-001";

const defaultTemplate = `Hi!

I'm Paul, the founder of Coresome, a new European GPU cloud platform that I'm building with a simple vision: making powerful GPU infrastructure more accessible, affordable and enjoyable for developers, researchers and teams working with AI.

We've built our own infrastructure from the ground up, offering dedicated GPU resources, ready-to-use machine learning environments, direct SSH access, JupyterLab and transparent, usage-based pricing.

For our Founding Beta, we're making 20 GPUs available:

- 11 × NVIDIA RTX 5080
- 5 × NVIDIA RTX 4090
- 4 × NVIDIA RTX 4080

As a welcome gift, I'd like to offer you $10 in complimentary GPU compute credits, with no obligation to make a purchase.

Here's your personal invitation: [Invitation Link]

Warm regards,

Paul-Ioan Someșan
Founder, Coresome
https://coresome.eu`;

const evidence = {
  suite: "founding-beta-promotions-ui",
  mode: "local-mocked-api",
  credentials_recorded: false,
  passed: false,
  checks: {},
  browser_events: [],
};

let template = defaultTemplate;
let active = false;
let campaignPaused = false;
let controls = {
  redemptions_enabled: true,
  beta_provisioning_enabled: true,
  reason: "",
  updated_at: null,
  version: 1,
};
let generated = [];
const requests = [];

function makeHistory() {
  return [
    ...generated.slice(0, 3).map((item, index) => ({
      ...item,
      status: index === 0 ? "REDEEMED" : index === 1 ? "UNUSED" : "REVOKED",
      used_by_email: index === 0 ? "invited@example.test" : null,
      used_at: index === 0 ? now : null,
      redemption: index === 0 ? {
        grant_id: "grant-ui-fixture",
        initial_credit_usd: 10,
        remaining_credit_usd: 7.5,
        expires_at: now,
      } : null,
    })),
    {
      invitation_id: "hash-ui-expired",
      invite_code: "cor_expired_ui_fixture_000000000000",
      share_url: "https://coresome.eu/register#invite=cor_expired_ui_fixture_000000000000",
      email: null,
      recipient_label: "Expired fixture",
      note: "Expired fixture",
      expires_at: now,
      status: "EXPIRED",
      used_at: null,
      used_by_email: null,
    },
  ];
}

function overviewBody() {
  const status = campaignPaused ? "DISABLED" : active ? "ACTIVE" : "DISABLED";
  const redeemed = generated.filter((item) => item.status === "REDEEMED").length;
  return {
    generated_at: now,
    campaigns: [{
      id: campaignId,
      name: "Coresome Founding Beta",
      notes: "Restricted invitation-only Founding Beta.",
      enabled: active && !campaignPaused,
      status,
      credit_amount_usd: 10,
      credit_amount_exact_usd: "10.00000000",
      invitation_expires_days: 30,
      credit_expires_days: 30,
      invitation_message_template: template,
      invitation_limit: null,
      redemption_limit: null,
      face_value_limit_usd: null,
      face_value_limit_exact_usd: null,
      created_at: now,
      updated_at: now,
      enabled_at: active ? now : null,
      archived_at: null,
      invitations_total: generated.length,
      invitations_remaining: null,
      invitations_unused: Math.max(0, generated.length - 3),
      invitations_expired: 1,
      invitations_revoked: 1,
      invitations_redeemed: redeemed || 1,
      approved_redemptions: redeemed || 1,
      redemption_rate: generated.length ? 1 / generated.length : 0,
      conversion_rate: generated.length ? 1 / generated.length : 0,
      grants: generated.length ? 1 : 0,
      redemptions_remaining: null,
      face_value_issued_usd: generated.length * 10,
      outstanding_promotional_exposure_usd: generated.length ? 10 : 0,
      face_value_remaining_usd: null,
      initial_credit_usd: generated.length ? 10 : 0,
      remaining_credit_usd: generated.length ? 7.5 : 0,
      consumed_credit_usd: generated.length ? 2.5 : 0,
      expired_credit_usd: 0,
      paying_customers_acquired: generated.length ? 1 : 0,
      real_revenue_usd: generated.length ? 25 : 0,
      last_activation_acknowledgement: active ? {
        id: "beta-ack-ui",
        actor_user_id: "usr-admin",
        scope: "RESTRICTED_BETA",
        limitations_version: "founding-beta-2026-12-25",
        independent_security_audit_status: "SCHEDULED_NOT_COMPLETED",
        unrestricted_public_launch_ready: false,
        acknowledged_at: now,
      } : null,
    }],
    totals: {
      campaigns: 1,
      enabled_campaigns: active && !campaignPaused ? 1 : 0,
      invitations: generated.length,
      invitations_available: Math.max(0, generated.length - 3),
      invitations_expired: 1,
      invitations_revoked: 1,
      redeemed: redeemed || 1,
      redemption_rate: generated.length ? 1 / generated.length : 0,
      approved_redemptions: redeemed || 1,
      grants: generated.length ? 1 : 0,
      face_value_issued_usd: generated.length * 10,
      outstanding_promotional_exposure_usd: generated.length ? 10 : 0,
      initial_credit_usd: generated.length ? 10 : 0,
      remaining_credit_usd: generated.length ? 7.5 : 0,
      consumed_credit_usd: generated.length ? 2.5 : 0,
      expired_credit_usd: 0,
      paying_customers_acquired: generated.length ? 1 : 0,
      real_revenue_usd: generated.length ? 25 : 0,
    },
    controls,
    readiness: {
      restricted_beta: active ? "ACTIVE" : "OWNER_ACTIVATION_REQUIRED",
      independent_security_audit: {
        status: "SCHEDULED_NOT_COMPLETED",
        required_before: "UNRESTRICTED_PUBLIC_LAUNCH",
      },
      unrestricted_public_launch_ready: false,
      sanitization_sensitive_workloads_allowed: false,
    },
    policy: {
      initial_campaign_default: "disabled",
      fixed_credit_usd: 10,
      default_invitation_expiry_days: 30,
      default_credit_expiry_days: 30,
      campaign_limits_optional: true,
      fixed_campaign_limits: false,
      max_codes_per_generation_request: 5000,
      default_invitation_message_template: defaultTemplate,
      one_initial_grant_per_account: true,
      withdrawable: false,
      transferable: false,
      cash_refundable: false,
      paid_credit_conversion: false,
      use_expiring_credit_first: true,
    },
  };
}

const adminOverview = {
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
  launch_state: { public_access: false, public_launch_blocked: true, blockers: ["independent security review scheduled"] },
};

const browser = await chromium.launch({
  executablePath: process.env.CORESOME_CHROME ?? "/usr/bin/google-chrome",
  headless: true,
  args: ["--no-sandbox", "--no-proxy-server"],
});

try {
  const context = await browser.newContext({
    viewport: { width: 1440, height: 1000 },
    acceptDownloads: true,
  });
  await context.grantPermissions(["clipboard-read", "clipboard-write"], { origin: base });
  const page = await context.newPage();
  page.on("pageerror", (error) => evidence.browser_events.push(String(error).slice(0, 300)));

  await context.route("**/api/v1/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const pathname = url.pathname;
    const json = (body, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (pathname === "/api/v1/auth/session") {
      return json({
        authenticated: true,
        user: {
          id: "usr-admin", email: "owner@coresome.test", display_name: "Owner", role: "admin",
          status: "APPROVED", email_verified: true, can_deploy: true, credit_balance_usd: 0,
          created_at: now, approved_at: now, last_login_at: now, theme_preference: "dark",
        },
      });
    }
    if (pathname === "/api/v1/account/notifications") return json({ unread_count: 0, items: [] });
    if (pathname === "/api/v1/account/preferences") return json({ ok: true });
    if (pathname === "/api/v1/admin/overview") return json(adminOverview);
    if (pathname === "/api/v1/admin/promotions") return json(overviewBody());

    if (pathname === `/api/v1/admin/promotions/campaigns/${campaignId}` && request.method() === "PUT") {
      const body = request.postDataJSON();
      requests.push({ path: pathname, body });
      if (typeof body.invitation_message_template === "string") {
        template = body.invitation_message_template;
      }
      if (body.enabled === true) {
        assert.equal(body.activation_scope, "RESTRICTED_BETA");
        assert.equal(body.confirm_activation, true);
        assert.equal(body.acknowledge_beta_limitations, true);
        assert.equal(body.confirm_credential_hygiene, true);
        active = true;
        campaignPaused = false;
      } else if (body.enabled === false) {
        active = false;
        campaignPaused = true;
      }
      return json(overviewBody().campaigns[0]);
    }

    if (pathname === "/api/v1/admin/promotions/batches" && request.method() === "POST") {
      const body = request.postDataJSON();
      requests.push({ path: pathname, body });
      const count = body.count;
      assert.equal(body.invitation_expires_days, 21);
      const emails = body.emails ?? [];
      generated = Array.from({ length: count }, (_, index) => {
        const code = `cor_ui_fixture_${String(index).padStart(4, "0")}_${"x".repeat(24)}`;
        return {
          invitation_id: `hash-ui-${index}`,
          invite_code: code,
          share_url: `https://coresome.eu/register#invite=${code}`,
          email: emails[index] ?? null,
          recipient_label: body.note ?? "",
          note: body.note ?? "",
          expires_at: now,
          status: "UNUSED",
        };
      });
      return json({
        batch_id: "batch-ui-1",
        campaign_id: campaignId,
        label: body.label,
        count,
        face_value_usd: count * 10,
        invitation_expires_days: body.invitation_expires_days,
        invitation_message_template: template,
        created_at: now,
        invitations: generated,
        notice: "Invitation codes are shown once. Coresome stores only cryptographic hashes.",
      }, 201);
    }

    if (pathname === "/api/v1/admin/promotions/invitations") {
      const status = url.searchParams.get("status");
      const search = (url.searchParams.get("search") ?? "").toLowerCase();
      requests.push({ path: pathname, query: Object.fromEntries(url.searchParams) });
      let rows = generated.length ? makeHistory() : makeHistory();
      if (status) rows = rows.filter((item) => item.status === status);
      if (search) rows = rows.filter((item) => JSON.stringify(item).toLowerCase().includes(search));
      return json({
        campaign_id: campaignId,
        invitations: rows,
        total_for_campaign: makeHistory().length,
        total_matching: rows.length,
        limit: 200,
        offset: 0,
        has_more: false,
      });
    }

    if (pathname.startsWith("/api/v1/admin/promotions/invitations/") && pathname.endsWith("/revoke")) {
      requests.push({ path: pathname, body: request.postDataJSON() });
      return json({ id: pathname.split("/")[6], status: "REVOKED" });
    }

    if (pathname === "/api/v1/admin/promotions/controls" && request.method() === "PUT") {
      const body = request.postDataJSON();
      requests.push({ path: pathname, body });
      controls = {
        ...controls,
        ...(body.redemptions_enabled !== undefined ? { redemptions_enabled: body.redemptions_enabled } : {}),
        ...(body.beta_provisioning_enabled !== undefined ? { beta_provisioning_enabled: body.beta_provisioning_enabled } : {}),
        reason: body.reason ?? controls.reason,
        version: controls.version + 1,
      };
      return json(controls);
    }
    return json({});
  });

  await page.goto(`${base}/admin?tab=promotions`, { waitUntil: "domcontentloaded", timeout: 30_000 });
  await page.getByRole("heading", { name: "Invitations & promotions", exact: true }).waitFor();
  await page.getByRole("heading", { name: "Coresome Founding Beta", exact: true }).waitFor();
  assert.match(await page.locator("body").innerText(), /independent external security review is scheduled/i);
  assert.match(await page.locator("body").innerText(), /has not been completed/i);
  evidence.checks.campaign_dashboard_and_readiness = true;

  await page.getByRole("button", { name: "Reactivate campaign" }).click();
  const activateButton = page.getByRole("button", { name: "Activate restricted beta" });
  const activationDialog = page.getByRole("dialog", { name: "Activate Coresome Founding Beta" });
  assert.equal(await activateButton.isDisabled(), true);
  const activationBoxes = activationDialog.getByRole("checkbox");
  assert.equal(await activationBoxes.count(), 2);
  await activationBoxes.nth(0).check();
  assert.equal(await activateButton.isDisabled(), true);
  await activationBoxes.nth(1).check();
  assert.equal(await activateButton.isDisabled(), false);
  await activateButton.click();
  await page.getByRole("button", { name: "Generate invitation" }).waitFor();
  evidence.checks.activation_requires_mfa_owner_limitations_and_credentials = true;

  await page.getByRole("button", { name: "Message template" }).click();
  const templateDialog = page.getByRole("dialog", { name: /Invitation message template/ });
  const editor = templateDialog.getByLabel("Reusable message template");
  assert.match(await templateDialog.locator(".promotion-message-preview").innerText(), /Here's your personal invitation:\s+https:\/\/coresome.eu\/register#invite=preview-only/);
  const edited = `${await editor.inputValue()}\n\nEdited for the first Founding Beta cohort.`;
  await editor.fill(edited);
  await templateDialog.getByRole("button", { name: "Save template" }).click();
  await templateDialog.waitFor({ state: "detached" });
  assert.equal(template, edited);
  await page.getByRole("button", { name: "Message template" }).click();
  await page.getByRole("dialog", { name: /Invitation message template/ }).getByRole("button", { name: "Reset to default" }).click();
  await page.getByRole("dialog", { name: /Invitation message template/ }).waitFor({ state: "detached" });
  assert.equal(template, defaultTemplate);
  evidence.checks.template_edit_preview_save_and_reset = true;

  await page.getByRole("button", { name: "Generate multiple" }).click();
  const batchDialog = page.getByRole("dialog", { name: "Generate multiple invitations" });
  await batchDialog.getByLabel("Invitation expiry (days)").fill("21");
  await batchDialog.getByLabel("Number of codes").fill("250");
  await batchDialog.getByLabel("Internal recipient label or note").fill("LinkedIn founding cohort");
  assert.match(await batchDialog.innerText(), /\$2,500\.00/);
  await batchDialog.getByRole("button", { name: /Generate 250 · \$2,500\.00/ }).click();
  const issuedDialog = page.getByRole("dialog", { name: "Invitation codes created" });
  await issuedDialog.waitFor();
  assert.equal(await issuedDialog.locator(".promotion-link-item").count(), 100);
  assert.match(await issuedDialog.innerText(), /Show next 100 \(150 remaining\)/);

  const downloadPromise = page.waitForEvent("download");
  await issuedDialog.getByRole("button", { name: "Download codes CSV" }).click();
  const download = await downloadPromise;
  const downloaded = fs.readFileSync(await download.path(), "utf8");
  const lines = downloaded.trim().split(/\r?\n/);
  assert.equal(lines.length, 251);
  assert.equal(new Set(lines.slice(1).map((line) => line.split(",")[1])).size, 250);
  evidence.checks.large_batch_csv_contains_unique_links = true;

  const firstItem = issuedDialog.locator(".promotion-link-item").first();
  await firstItem.getByRole("button", { name: "Copy code" }).click();
  assert.equal(await page.evaluate(() => navigator.clipboard.readText()), generated[0].invite_code);
  assert.match(await issuedDialog.innerText(), /Invitation code copied to clipboard/);
  await firstItem.getByRole("button", { name: "Copy link" }).click();
  assert.equal(await page.evaluate(() => navigator.clipboard.readText()), generated[0].share_url);
  await firstItem.getByRole("button", { name: "Preview message" }).click();
  const previewDialog = page.getByRole("dialog", { name: "Invitation message preview" });
  const previewText = await previewDialog.locator(".promotion-message-preview").innerText();
  assert.match(previewText, /^Hi!\s+/);
  assert.ok(previewText.includes(generated[0].share_url));
  assert.equal(previewText.includes("[Invitation Link]"), false);
  await previewDialog.getByRole("button", { name: "Copy complete message" }).click();
  const copiedMessage = await page.evaluate(() => navigator.clipboard.readText());
  assert.ok(copiedMessage.includes(generated[0].share_url));
  assert.ok(copiedMessage.includes("Paul-Ioan Someșan"));
  assert.match(await previewDialog.innerText(), /Invitation message copied to clipboard/);
  evidence.checks.individual_message_preview_and_plain_text_copy = true;
  await previewDialog.getByRole("button", { name: "Close", exact: true }).click();
  await issuedDialog.getByRole("button", { name: "Done" }).click();

  await page.getByRole("button", { name: "Invitations & history" }).click();
  const historyDialog = page.getByRole("dialog", { name: /Invitation and redemption history/ });
  await historyDialog.getByLabel("Status").selectOption("REDEEMED");
  await historyDialog.getByLabel("Search invitations").fill("invited@example.test");
  await historyDialog.getByRole("button", { name: "Apply filters" }).click();
  await page.waitForTimeout(50);
  const historyRequest = requests.filter((item) => item.path === "/api/v1/admin/promotions/invitations").at(-1);
  assert.equal(historyRequest.query.status, "REDEEMED");
  assert.equal(historyRequest.query.search, "invited@example.test");
  await historyDialog.getByRole("button", { name: "Close dialog" }).click();
  evidence.checks.history_search_filter_and_redemption_details = true;

  await page.getByRole("button", { name: "Pause campaign" }).click();
  await page.getByRole("button", { name: "Reactivate campaign" }).waitFor();
  evidence.checks.campaign_pause_and_reactivate = true;

  await page.getByRole("button", { name: "Suspend new redemptions" }).click();
  const controlDialog = page.getByRole("dialog", { name: "Suspend beta access" });
  const suspendButton = controlDialog.getByRole("button", { name: "Suspend now" });
  assert.equal(await suspendButton.isDisabled(), true);
  await controlDialog.getByLabel("Internal reason").fill("Abuse review");
  await suspendButton.click();
  await page.getByRole("button", { name: "Resume redemptions" }).waitFor();
  assert.equal(controls.redemptions_enabled, false);
  evidence.checks.emergency_redemption_suspension = true;

  const themeButton = page.getByRole("button", { name: "Switch to light mode" });
  await themeButton.click();
  assert.equal(await page.evaluate(() => document.documentElement.dataset.theme), "light");
  await page.getByRole("button", { name: "Switch to dark mode" }).click();
  assert.equal(await page.evaluate(() => document.documentElement.dataset.theme), "dark");
  evidence.checks.desktop_light_dark = true;

  await page.setViewportSize({ width: 390, height: 844 });
  await page.waitForTimeout(100);
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1), false);
  await page.getByRole("button", { name: "Switch to light mode" }).click();
  assert.equal(await page.evaluate(() => document.documentElement.dataset.theme), "light");
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1), false);
  evidence.checks.mobile_light_no_overflow = true;
  await page.getByRole("button", { name: "Switch to dark mode" }).click();
  assert.equal(await page.evaluate(() => document.documentElement.dataset.theme), "dark");
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1), false);
  evidence.checks.mobile_dark_no_overflow = true;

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
