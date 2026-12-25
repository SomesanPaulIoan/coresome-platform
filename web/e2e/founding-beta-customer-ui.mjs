import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const base = (process.env.CORESOME_FOUNDING_BETA_UI_URL ?? "http://127.0.0.1:4174").replace(/\/$/, "");
const outputPath = path.join(repoRoot, "docs", "evidence", "founding-beta", "customer-browser.json");
const now = new Date().toISOString();
const inviteCode = "cor_customer_ui_fixture_0000000000000000";
const registeredCode = "cor_register_ui_fixture_0000000000000000";

const evidence = {
  suite: "founding-beta-customer-ui",
  mode: "local-mocked-api",
  credentials_recorded: false,
  passed: false,
  checks: {},
  browser_events: [],
};

const customer = {
  id: "usr-found",
  email: "founder@example.test",
  display_name: "Founding Tester",
  role: "customer",
  status: "APPROVED",
  email_verified: true,
  can_deploy: true,
  theme_preference: "dark",
  created_at: now,
  approved_at: now,
  last_login_at: now,
};

function billingBody(redeemed) {
  return {
    currency: "USD",
    notice: "Paid service credits and active promotional grants are separate funding sources.",
    paid_balance_usd: 25,
    promotional_balance_usd: redeemed ? 10 : 0,
    balance_usd: redeemed ? 35 : 25,
    available_after_open_usage_usd: redeemed ? 35 : 25,
    open_usage_usd: 0,
    current_spending_rate_usd: 0,
    current_spending_totals: { per_minute_usd: 0, per_hour_usd: 0, per_24h_usd: 0, per_30d_usd: 0 },
    billable_reservation_count: 0,
    estimated_remaining_seconds: null,
    estimated_remaining_hours: null,
    additional_storage_rates: {
      per_gib_month_usd: 0.03, per_gib_30d_usd: 0.03, per_gib_720h_usd: 0.03,
      per_gib_24h_usd: 0.001, per_gib_hour_usd: 0.00004167, per_gib_minute_usd: 0.00000069,
      hours_per_month: 720, days_per_month: 30,
    },
    real: {
      checkout_allowed: false,
      balance_usd: 25,
      balance_exact_usd: "25.00000000",
      promotional_balance_usd: redeemed ? 10 : 0,
      promotional_balance_exact_usd: redeemed ? "10.00000000" : "0.00000000",
      spendable_balance_usd: redeemed ? 35 : 25,
      spendable_balance_exact_usd: redeemed ? "35.00000000" : "25.00000000",
      pending_usage_usd: 0,
      available_after_open_usage_usd: redeemed ? 35 : 25,
      available_exact_usd: redeemed ? "35.00000000" : "25.00000000",
      paid_available_after_open_usage_usd: 25,
      current_spending_rate_usd: 0,
      estimated_remaining_seconds: null,
      low_balance: false,
      low_balance_threshold_usd: 5,
      gpu_spending_30d_usd: 0,
      storage_spending_30d_usd: 0,
      usage_chart: [],
      transactions: [
        { id: "paid-1", entry_type: "CREDIT_PURCHASE", amount_usd: 25, amount_exact: "25.00000000", balance_after_usd: 25, balance_after_exact: "25.00000000", reference_type: "payment_order", reference_id: "order-1", description: "Purchased service credit", created_at: now },
      ],
      promotional_transactions: redeemed ? [
        { id: "promo-1", grant_id: "grant-ui", entry_type: "GRANT", amount_usd: 10, amount_exact_usd: "10.00000000", balance_after_usd: 10, balance_after_exact_usd: "10.00000000", reference_type: "invitation", reference_id: "hash-ui", description: "Founding Beta promotional grant", created_at: now },
      ] : [],
      promotional_grants: redeemed ? [
        { id: "grant-ui", campaign_id: "founding-beta-001", campaign_name: "Coresome Founding Beta", initial_credit_usd: 10, remaining_credit_usd: 10, status: "ACTIVE", created_at: now, expires_at: new Date(Date.now() + 30 * 86400_000).toISOString() },
      ] : [],
      payment_orders: [], invoices: [], refunds: [], disputes: [], billing_profiles: [],
    },
    usage: [],
  };
}

const billingOptions = {
  payments_enabled: false,
  checkout_enabled: false,
  checkout_scope: "all_approved_accounts",
  provider: "revolut",
  api_version: "2025-12-04",
  currency: "USD",
  minimum_credit_usd: "5.00",
  maximum_credit_usd: "10000.00",
  suggested_credit_usd: ["10.00", "25.00", "50.00"],
  low_balance_threshold_usd: "5.00",
  terms_version: "approved",
  privacy_version: "approved",
  invoicing_enabled: false,
  fiscal_review_pending: false,
  countries: [],
  romanian_counties: [],
  legal_company: { legal_name: "ZECE LA GRILE S.R.L.", tax_id: "53193948", trade_registry_number: "J2025100876005", registered_address: "Bistrița, România", country_code: "RO" },
};

const browser = await chromium.launch({
  executablePath: process.env.CORESOME_CHROME ?? "/usr/bin/google-chrome",
  headless: true,
  args: ["--no-sandbox", "--no-proxy-server"],
});

try {
  const signedIn = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  const signedInPage = await signedIn.newPage();
  signedInPage.on("pageerror", (error) => evidence.browser_events.push(String(error).slice(0, 300)));
  let redeemed = false;
  const redemptionPayloads = [];
  await signedIn.route("**/api/v1/**", async (route) => {
    const request = route.request();
    const pathname = new URL(request.url()).pathname;
    const json = (body, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (pathname === "/api/v1/auth/session") return json({ authenticated: true, user: customer });
    if (pathname === "/api/v1/account/notifications") return json({ unread_count: 0, items: [] });
    if (pathname === "/api/v1/account/preferences") return json({ ok: true });
    if (pathname === "/api/v1/promotions/redeem" && request.method() === "POST") {
      const payload = request.postDataJSON();
      redemptionPayloads.push(payload);
      if (!request.url().includes(inviteCode)) {
        evidence.checks.raw_code_absent_from_request_url = true;
      }
      redeemed = true;
      return json({ redeemed: true, granted: true, credit_usd: 10, credit_exact_usd: "10.00000000", expires_at: now, message: "Your $10.00 Founding Beta promotional credit is now available. It is separate from purchased credit and expires on the date shown." });
    }
    if (pathname === "/api/v1/billing/summary") return json(billingBody(redeemed));
    if (pathname === "/api/v1/billing/options") return json(billingOptions);
    if (pathname === "/api/v1/billing/profiles") return json({ profiles: [] });
    return json({});
  });

  await signedInPage.goto(`${base}/register#invite=${inviteCode}`, { waitUntil: "domcontentloaded", timeout: 30_000 });
  await signedInPage.getByLabel("Invitation code").waitFor();
  assert.equal(await signedInPage.getByLabel("Invitation code").inputValue(), inviteCode);
  assert.equal(await signedInPage.evaluate(() => window.location.hash), "");
  assert.match(await signedInPage.locator("body").innerText(), /Your invitation includes \$10 in complimentary GPU compute credits/);
  await signedInPage.getByRole("button", { name: "Redeem invitation" }).click();
  await signedInPage.getByRole("heading", { name: "Invitation redeemed", exact: true }).waitFor();
  assert.equal(redemptionPayloads.length, 1);
  assert.equal(redemptionPayloads[0].invite_code, inviteCode);
  evidence.checks.signed_in_direct_link_redemption = true;

  await signedInPage.getByRole("button", { name: "View promotional balance" }).click();
  await signedInPage.getByRole("heading", { name: "Usage & billing", exact: true }).waitFor();
  const billingText = await signedInPage.locator("body").innerText();
  assert.match(billingText, /25\.00 paid/);
  assert.match(billingText, /10\.00 promotional/);
  assert.match(billingText, /Coresome Founding Beta grant/);
  assert.match(billingText, /Expires/);
  assert.match(billingText, /Redeem an invitation/);
  evidence.checks.promotional_balance_expiry_and_manual_redemption_visible = true;

  await signedInPage.setViewportSize({ width: 390, height: 844 });
  assert.equal(await signedInPage.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1), false);
  assert.equal(await signedInPage.getByLabel("Invitation code").isVisible(), true);
  evidence.checks.mobile_billing_redemption = true;
  await signedIn.close();

  const registration = await browser.newContext({ viewport: { width: 390, height: 844 } });
  const registrationPage = await registration.newPage();
  registrationPage.on("pageerror", (error) => evidence.browser_events.push(String(error).slice(0, 300)));
  let registrationPayload = null;
  let verificationPayload = null;
  let loginPayload = null;
  let verified = false;
  let authenticated = false;
  const deployOffer = {
    id: "off-1",
    model: "NVIDIA GeForce RTX 5080",
    vram_per_gpu_gb: 16,
    location: "Bistrița, Romania",
    available_count: 1,
    max_gpu_count: 1,
    supported_gpu_counts: [1],
    deployable: true,
    availability_reasons: [],
    price: { gpu_hour_usd: 0.27 },
    standard_package: {
      vcpus_per_gpu: 8,
      nominal_vram_gib_per_gpu: 16,
      ram_gib_per_gpu: 16,
      included_storage_gib_per_gpu: 20,
      additional_storage_gib_month_usd: 0.03,
      min_vcpus_per_gpu: 2,
      min_memory_gib_per_gpu: 8,
      max_gpus_per_allocation: 5,
      included_in_gpu_price: true,
    },
  };
  await registration.route("**/api/v1/**", async (route) => {
    const request = route.request();
    const url = request.url();
    const pathname = new URL(url).pathname;
    const json = (body, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (pathname === "/api/v1/auth/session") {
      return json({ authenticated, user: authenticated ? customer : null });
    }
    if (pathname === "/api/v1/public/legal-documents") {
      return json({
        registration_requirements: [
          { slug: "terms", title: "Terms and Conditions", version: "legal-2026-12-25", language: "en", public_path: "/legal/en/terms" },
          { slug: "privacy", title: "Privacy Policy", version: "legal-2026-12-25", language: "en", public_path: "/legal/en/privacy" },
        ],
      });
    }
    if (pathname === "/api/v1/auth/register" && request.method() === "POST") {
      registrationPayload = request.postDataJSON();
      assert.equal(url.includes(registeredCode), false);
      return json({
        accepted: true,
        message: "Account activated. Check your email to verify your address, then sign in to access your dashboard, promotional credit and eligible GPU deployment.",
      }, 202);
    }
    if (pathname === "/api/v1/auth/verify-email" && request.method() === "POST") {
      verificationPayload = request.postDataJSON();
      verified = true;
      return json({ verified: true });
    }
    if (pathname === "/api/v1/auth/login" && request.method() === "POST") {
      loginPayload = request.postDataJSON();
      authenticated = verified;
      return json(
        authenticated
          ? { user: customer, expires_at: now }
          : { error: "EMAIL_VERIFICATION_REQUIRED", message: "Verify your email first." },
        authenticated ? 200 : 403,
      );
    }
    if (pathname === "/api/v1/account/notifications") return json({ unread_count: 0, items: [] });
    if (pathname === "/api/v1/account/preferences") return json({ ok: true });
    if (pathname === "/api/v1/account/ssh-keys") return json({ ssh_keys: [] });
    if (pathname === "/api/v1/billing/summary") return json(billingBody(true));
    if (pathname === "/api/v1/billing/options") return json(billingOptions);
    if (pathname === "/api/v1/billing/profiles") return json({ profiles: [] });
    if (pathname === "/api/v1/public/offers") {
      return json({
        offers: [deployOffer],
        count: 1,
        fleet: {
          qualified_gpu_count: 1,
          available_gpu_count: 1,
          hosts_with_offers: 1,
        },
        filters: {
          models: [deployOffer.model],
          locations: [deployOffer.location],
          sort: ["recommended", "price", "vram", "capacity"],
        },
        access: "private-internal-testing",
        generated_at: now,
      });
    }
    if (pathname === "/api/v1/public/templates") {
      return json({
        offer_id: "off-1",
        gpu_count: 1,
        generated_at: now,
        templates: [],
        custom_images_enabled: false,
      });
    }
    return json({});
  });

  await registrationPage.goto(`${base}/register#invite=${registeredCode}`, { waitUntil: "domcontentloaded", timeout: 30_000 });
  await registrationPage.getByLabel("Invitation code").waitFor();
  assert.equal(await registrationPage.getByLabel("Invitation code").inputValue(), registeredCode);
  assert.equal(await registrationPage.evaluate(() => window.location.hash), "");
  assert.match(await registrationPage.locator("body").innerText(), /Coresome Founding Beta/);
  assert.match(await registrationPage.locator("body").innerText(), /Your invitation includes \$10 in complimentary GPU compute credits/);
  assert.doesNotMatch(await registrationPage.locator("body").innerText(), /requires administrator approval|email verification and approval/i);
  evidence.checks.mobile_dark_no_overflow = await registrationPage.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1);
  await registrationPage.evaluate(() => localStorage.setItem("coresome-theme-preference", "light"));
  await registrationPage.reload({ waitUntil: "domcontentloaded" });
  await registrationPage.getByRole("heading", { name: "Accept your invitation", exact: true }).waitFor();
  assert.equal(await registrationPage.evaluate(() => document.documentElement.dataset.theme), "light");
  evidence.checks.mobile_light_no_overflow = await registrationPage.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1);
  await registrationPage.evaluate(() => localStorage.setItem("coresome-theme-preference", "dark"));
  await registrationPage.reload({ waitUntil: "domcontentloaded" });
  await registrationPage.getByRole("heading", { name: "Accept your invitation", exact: true }).waitFor();
  await registrationPage.getByLabel("Email address").fill("new.founder@example.test");
  await registrationPage.getByLabel("Display name").fill("New Founder");
  await registrationPage.getByLabel("Invitation code").fill(registeredCode);
  const passwordInput = registrationPage.locator("#auth-password");
  const confirmationInput = registrationPage.locator("#auth-confirm-password");
  await registrationPage.getByLabel("Password", { exact: true }).fill("New-Founder-Password-42!");
  await registrationPage.getByLabel("Confirm password", { exact: true }).fill("Different-Password-42!");
  await registrationPage.getByText("Passwords do not match.", { exact: true }).waitFor();
  assert.equal(await passwordInput.getAttribute("type"), "password");
  assert.equal(await confirmationInput.getAttribute("type"), "password");
  await registrationPage.getByRole("button", { name: "Show password", exact: true }).click();
  assert.equal(await passwordInput.getAttribute("type"), "text");
  assert.equal(await confirmationInput.getAttribute("type"), "password");
  await registrationPage.getByRole("button", { name: "Show confirm password", exact: true }).click();
  assert.equal(await confirmationInput.getAttribute("type"), "text");
  await registrationPage.getByRole("button", { name: "Hide password", exact: true }).click();
  assert.equal(await passwordInput.getAttribute("type"), "password");
  assert.equal(await confirmationInput.getAttribute("type"), "text");
  await registrationPage.getByRole("button", { name: "Hide confirm password", exact: true }).press("Enter");
  assert.equal(await confirmationInput.getAttribute("type"), "password");
  evidence.checks.password_confirmation_mismatch = true;
  evidence.checks.independent_password_visibility_and_keyboard = true;
  const consent = registrationPage.locator(".auth-legal-consent input[type=checkbox]");
  await consent.nth(0).check();
  await consent.nth(1).check();
  assert.equal(await registrationPage.getByRole("button", { name: "Create account" }).isDisabled(), true);
  await registrationPage.getByLabel("Confirm password", { exact: true }).fill("New-Founder-Password-42!");
  assert.equal(await registrationPage.getByText("Passwords do not match.", { exact: true }).count(), 0);
  assert.equal(await registrationPage.getByRole("button", { name: "Create account" }).isDisabled(), false);
  await registrationPage.getByRole("button", { name: "Create account" }).click();
  await registrationPage.getByRole("heading", { name: "Account activated", exact: true }).waitFor();
  assert.equal(registrationPayload.invite_code, registeredCode);
  assert.equal(registrationPayload.confirm_password, "New-Founder-Password-42!");
  assert.equal(registrationPage.url().includes("New-Founder-Password-42!"), false);
  assert.equal(registrationPayload.terms_version, "legal-2026-12-25");
  assert.equal(registrationPayload.privacy_version, "legal-2026-12-25");
  assert.equal(registrationPayload.accept_terms, true);
  assert.equal(registrationPayload.acknowledge_privacy, true);
  assert.doesNotMatch(await registrationPage.locator("body").innerText(), /administrator must approve|pending approval/i);
  evidence.checks.registration_from_fragment_and_legal_acceptance = true;
  evidence.checks.invited_account_activated_without_manual_approval = true;
  evidence.checks.raw_code_absent_from_request_url = true;

  await registrationPage.goto(`${base}/verify-email?token=verification-token`, { waitUntil: "domcontentloaded" });
  await registrationPage.getByLabel("One-time token").waitFor();
  await registrationPage.getByRole("button", { name: "Verify email" }).click();
  await registrationPage.getByRole("heading", { name: "Email verified", exact: true }).waitFor();
  assert.equal(verificationPayload.token, "verification-token");

  await registrationPage.goto(`${base}/reset-password?token=reset-token`, { waitUntil: "domcontentloaded" });
  await registrationPage.getByRole("heading", { name: "Choose a new password", exact: true }).waitFor();
  const resetPasswordInput = registrationPage.locator("#auth-new-password");
  assert.equal(await resetPasswordInput.getAttribute("type"), "password");
  await registrationPage.getByRole("button", { name: "Show new password", exact: true }).click();
  assert.equal(await resetPasswordInput.getAttribute("type"), "text");
  await registrationPage.getByRole("button", { name: "Hide new password", exact: true }).click();
  assert.equal(await resetPasswordInput.getAttribute("type"), "password");
  evidence.checks.reset_password_visibility = true;

  await registrationPage.goto(`${base}/login?next=%2Fdashboard%2Fbilling`, { waitUntil: "domcontentloaded" });
  await registrationPage.getByLabel("Email address").fill("new.founder@example.test");
  const loginPassword = registrationPage.locator("#auth-password");
  await registrationPage.getByLabel("Password", { exact: true }).fill("New-Founder-Password-42!");
  assert.equal(await loginPassword.getAttribute("type"), "password");
  await registrationPage.getByRole("button", { name: "Show password", exact: true }).click();
  assert.equal(await loginPassword.getAttribute("type"), "text");
  await registrationPage.getByRole("button", { name: "Hide password", exact: true }).click();
  assert.equal(await loginPassword.getAttribute("type"), "password");
  evidence.checks.login_password_visibility = true;
  await registrationPage.getByRole("button", { name: "Sign in", exact: true }).click();
  await registrationPage.getByRole("heading", { name: "Usage & billing", exact: true }).waitFor();
  assert.equal(loginPayload.email, "new.founder@example.test");
  assert.match(await registrationPage.locator("body").innerText(), /10\.00 promotional/);
  assert.doesNotMatch(await registrationPage.locator("body").innerText(), /Approval required before deployment|Administrator approval required/i);
  evidence.checks.verified_account_dashboard_with_promotional_credit = true;

  await registrationPage.goto(`${base}/deploy?offer=off-1`, { waitUntil: "domcontentloaded" });
  await registrationPage.getByRole("heading", { name: "Create instance", exact: true }).waitFor();
  await registrationPage.getByText("1 available", { exact: true }).waitFor();
  const deployText = await registrationPage.locator("body").innerText();
  assert.doesNotMatch(deployText, /Account approval required|Email verification required|Verify your email to deploy/);
  evidence.checks.eligible_gpu_deployment_available = true;
  await registration.close();

  evidence.checks.zero_page_errors = evidence.browser_events.length === 0;
  evidence.passed = Object.values(evidence.checks).every(Boolean);
} finally {
  await browser.close();
  fs.mkdirSync(path.dirname(outputPath), { recursive: true, mode: 0o700 });
  fs.writeFileSync(outputPath, JSON.stringify(evidence, null, 2) + "\n", { mode: 0o600 });
}

assert.equal(evidence.passed, true, JSON.stringify(evidence));
console.log(JSON.stringify({ passed: true, checks: evidence.checks }));
