import assert from "node:assert/strict";
import fs from "node:fs";
import http from "node:http";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const dist = path.join(repoRoot, "web", "dist");
const evidenceDir = path.join(repoRoot, "docs", "evidence", "phase7_2");
const screenshotDir = path.join(evidenceDir, "screenshots");
const phase73EvidenceDir = path.join(repoRoot, "docs", "evidence", "phase7_3");
fs.mkdirSync(phase73EvidenceDir, { recursive: true });
fs.mkdirSync(screenshotDir, { recursive: true });
const now = new Date().toISOString();

const evidence = {
  phase: "7.2-billing-profile-management-browser",
  mode: "generated-production-bundle-with-mocked-api",
  synthetic_ui_states_only: true,
  credentials_recorded: false,
  passed: false,
  checks: {},
  screenshots: [],
  browser_events: [],
};

const user = {
  id: "usr-phase72",
  email: "buyer@example.test",
  display_name: "Billing Customer",
  role: "customer",
  status: "APPROVED",
  email_verified: true,
  can_deploy: true,
  theme_preference: "light",
  created_at: now,
  approved_at: now,
  last_login_at: now,
};

const countryNames = {
  AE: "United Arab Emirates",
  DE: "Germany",
  RO: "Romania",
  US: "United States",
};

function initialProfiles() {
  return [
    {
      id: "bp-ro",
      account_type: "INDIVIDUAL",
      full_name: "Billing Customer",
      legal_company_name: "",
      billing_email: "buyer@example.test",
      country_code: "RO",
      country_name: "Romania",
      region: "Bistrița-Năsăud",
      city: "Bistrița",
      postal_code: "420000",
      address_line1: "Str. Live nr. 1",
      address_line2: "",
      tax_id: "",
      vat_id: "",
      vat_status: "NOT_APPLICABLE",
      trade_registry_number: "",
      profile_label: "Romania personal",
      is_default: true,
      created_at: now,
      updated_at: now,
    },
    {
      id: "bp-us",
      account_type: "BUSINESS",
      full_name: "Billing Contact",
      legal_company_name: "Example Cloud LLC",
      billing_email: "billing@example.test",
      country_code: "US",
      country_name: "United States",
      region: "CA",
      city: "San Francisco",
      postal_code: "94107",
      address_line1: "1 Market Street",
      address_line2: "Suite 10",
      tax_id: "12-3456789",
      vat_id: "",
      vat_status: "NOT_VAT_REGISTERED",
      trade_registry_number: "",
      profile_label: "US company",
      is_default: false,
      created_at: now,
      updated_at: now,
    },
  ];
}

const options = {
  payments_enabled: true,
  checkout_enabled: true,
  checkout_scope: "all_approved_accounts",
  provider: "revolut",
  environment: "production",
  api_version: "2025-12-04",
  return_url: "https://coresome.eu/dashboard/billing?payment=return",
  cancel_url: "https://coresome.eu/dashboard/billing?payment=cancelled",
  webhook_url: "https://coresome.eu/api/v1/payments/revolut/webhook",
  currency: "USD",
  minimum_credit_usd: "5.00",
  maximum_credit_usd: "10000.00",
  suggested_credit_usd: ["5.00", "10.00", "25.00"],
  low_balance_threshold_usd: "5.00",
  terms_version: "current",
  privacy_version: "current",
  legal_catalog: {
    documents: [],
    registration_requirements: [],
    checkout_requirements: [],
    immediate_performance: {
      version: "browser-immediate-1",
      statement: "I expressly request immediate performance and understand that Coresome may charge a proportionate amount for service actually supplied before withdrawal.",
      statement_sha256: "a".repeat(64),
      separate_from_terms: true,
    },
  },
  invoicing_enabled: true,
  countries: Object.entries(countryNames).map(([code, name]) => ({ code, name })),
  romanian_counties: ["Bistrița-Năsăud", "Cluj"],
  country_rules: {
    default: {
      postal_required: true,
      region_required: false,
      region_label: "County / State / Province / Region",
      region_options: [],
    },
    by_country: {
      RO: {
        postal_required: true,
        region_required: true,
        region_label: "County / Bucharest",
        region_options: ["Bistrița-Năsăud", "Cluj"],
      },
      AE: {
        postal_required: false,
        region_required: true,
        region_label: "Emirate",
        region_options: ["Abu Dhabi", "Dubai", "Sharjah"],
      },
      US: {
        postal_required: true,
        region_required: true,
        region_label: "State",
        region_options: ["OR", "NH", "CA", "NY"],
      },
      DE: {
        postal_required: true,
        region_required: false,
        region_label: "County / State / Province / Region",
        region_options: [],
      },
    },
    eu_countries: ["DE", "RO"],
    region_required_countries: ["AE", "RO", "US"],
    postal_optional_countries: ["AE"],
  },
  checkout_contexts: [
    { country_code: "RO", account_type: "INDIVIDUAL", vat_registered: "NO" },
    { country_code: "AE", account_type: "INDIVIDUAL", vat_registered: "NO" },
    { country_code: "US", account_type: "INDIVIDUAL", vat_registered: "NO" },
    { country_code: "US", account_type: "BUSINESS", vat_registered: "NO" },
  ],
  legal_company: {
    legal_name: "ZECE LA GRILE S.R.L.",
    tax_id: "53193948",
    trade_registry_number: "J2025100876005",
    registered_address: "Bistrița, România",
    country_code: "RO",
  },
};

function billingSummary(profiles) {
  const invoice = {
    id: "inv-core-0001",
    payment_order_id: "pay-1",
    status: "ISSUED",
    series: "CORE",
    number: "CORE-0001",
    currency: "RON",
    subtotal: "25.04",
    tax_amount: "0.00",
    total: "25.04",
    tax_treatment: "Supplier is not registered for VAT; no VAT charged",
    pdf_status: "AVAILABLE",
    pdf_preparing: false,
    issued_at: now,
    download_available: true,
    created_at: now,
  };
  const order = {
    id: "pay-1",
    merchant_reference: "CORESOME-PHASE72",
    status: "COMPLETED",
    provider_state: "COMPLETED",
    provider_order_id: "revolut-order-1",
    requested_credit_usd: "5.00",
    checkout_currency: "RON",
    checkout_subtotal: "25.04",
    tax_amount: "0.00",
    checkout_total: "25.04",
    tax_treatment: "Supplier is not registered for VAT; no VAT charged",
    exchange_rate: "5.0073",
    exchange_rate_publication_date: "2026-12-23",
    quote_expires_at: now,
    checkout_url: null,
    terms_version: "current",
    privacy_version: "current",
    created_at: now,
    updated_at: now,
    completed_at: now,
  };
  return {
    currency: "USD",
    notice: "Paid service credits are available.",
    paid_balance_usd: 5,
    promotional_balance_usd: 0,
    balance_usd: 5,
    available_after_open_usage_usd: 5,
    open_usage_usd: 0,
    current_spending_rate_usd: 0,
    current_spending_totals: {
      per_minute_usd: 0,
      per_hour_usd: 0,
      per_24h_usd: 0,
      per_30d_usd: 0,
    },
    billable_reservation_count: 0,
    estimated_remaining_seconds: null,
    estimated_remaining_hours: null,
    additional_storage_rates: {
      per_gib_month_usd: 0.03,
      per_gib_30d_usd: 0.03,
      per_gib_720h_usd: 0.03,
      per_gib_24h_usd: 0.001,
      per_gib_hour_usd: 0.00004167,
      per_gib_minute_usd: 0.00000069,
      hours_per_month: 720,
      days_per_month: 30,
    },
    usage: [],
    real: {
      checkout_allowed: true,
      balance_usd: 5,
      balance_exact_usd: "5.00000000",
      promotional_balance_usd: 0,
      promotional_balance_exact_usd: "0.00000000",
      spendable_balance_usd: 5,
      spendable_balance_exact_usd: "5.00000000",
      pending_usage_usd: 0,
      available_after_open_usage_usd: 5,
      available_exact_usd: "5.00000000",
      paid_available_after_open_usage_usd: 5,
      current_spending_rate_usd: 0,
      estimated_remaining_seconds: null,
      low_balance: false,
      low_balance_threshold_usd: 5,
      gpu_spending_30d_usd: 0,
      storage_spending_30d_usd: 0,
      usage_chart: [],
      transactions: [],
      promotional_transactions: [],
      payment_orders: [order],
      invoices: [invoice],
      refunds: [],
      disputes: [],
      billing_profiles: profiles,
    },
  };
}

function contentType(filename) {
  return (
    {
      ".html": "text/html; charset=utf-8",
      ".js": "text/javascript",
      ".css": "text/css",
      ".svg": "image/svg+xml",
      ".woff2": "font/woff2",
    }[path.extname(filename)] || "application/octet-stream"
  );
}

const server = http.createServer((request, response) => {
  const pathname = new URL(request.url, "http://127.0.0.1").pathname;
  let candidate = path.join(dist, pathname === "/" ? "index.html" : pathname);
  if (!candidate.startsWith(dist) || !fs.existsSync(candidate) || fs.statSync(candidate).isDirectory()) {
    candidate = path.join(dist, "index.html");
  }
  response.writeHead(200, {
    "Content-Type": contentType(candidate),
    "Cache-Control": "no-store",
  });
  fs.createReadStream(candidate).pipe(response);
});
await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
const base = "http://127.0.0.1:" + server.address().port;

const counters = {
  profiles_saved: 0,
  profiles_defaulted: 0,
  profiles_archived: 0,
  quotes: 0,
  payment_orders: 0,
};

async function mockApi(context) {
  let profiles = initialProfiles();
  await context.route("**/api/v1/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const pathname = url.pathname;
    const method = request.method();
    const json = (body, status = 200) =>
      route.fulfill({
        status,
        contentType: "application/json",
        body: JSON.stringify(body),
      });
    if (pathname === "/api/v1/auth/session") {
      return json({ authenticated: true, user });
    }
    if (pathname === "/api/v1/account/notifications") {
      return json({ unread_count: 0, items: [] });
    }
    if (pathname === "/api/v1/account/preferences") return json({ ok: true });
    if (pathname === "/api/v1/billing/summary") {
      return json(billingSummary(profiles));
    }
    if (pathname === "/api/v1/billing/options") return json(options);
    if (pathname === "/api/v1/billing/profiles" && method === "GET") {
      return json({ profiles });
    }
    if (pathname === "/api/v1/billing/profiles" && method === "PUT") {
      const body = request.postDataJSON();
      counters.profiles_saved += 1;
      let saved = profiles.find((item) => item.id === body.id);
      if (!saved) {
        saved = {
          ...body,
          id: body.profile_label === "UAE personal" ? "bp-ae" : "bp-" + (profiles.length + 1),
          country_name: countryNames[body.country_code] || body.country_code,
          created_at: now,
          updated_at: now,
        };
        profiles.push(saved);
      } else {
        Object.assign(saved, body, {
          country_name: countryNames[body.country_code] || body.country_code,
          updated_at: now,
        });
      }
      if (saved.is_default) {
        profiles = profiles.map((item) => ({
          ...item,
          is_default: item.id === saved.id,
        }));
      }
      return json(saved);
    }
    const defaultMatch = pathname.match(/^\/api\/v1\/billing\/profiles\/([^/]+)\/default$/);
    if (defaultMatch && method === "POST") {
      counters.profiles_defaulted += 1;
      const id = decodeURIComponent(defaultMatch[1]);
      profiles = profiles.map((item) => ({
        ...item,
        is_default: item.id === id,
      }));
      return json(profiles.find((item) => item.id === id));
    }
    const profileMatch = pathname.match(/^\/api\/v1\/billing\/profiles\/([^/]+)$/);
    if (profileMatch && method === "DELETE") {
      counters.profiles_archived += 1;
      const id = decodeURIComponent(profileMatch[1]);
      const wasDefault = profiles.some((item) => item.id === id && item.is_default);
      profiles = profiles.filter((item) => item.id !== id);
      if (wasDefault && profiles.length) profiles[0].is_default = true;
      return json({ id, archived: true });
    }
    if (pathname === "/api/v1/billing/quote" && method === "POST") {
      counters.quotes += 1;
      const body = request.postDataJSON();
      const profile = body.billing_profile || {};
      const usd = Number(body.credit_amount_usd || 0);
      const currency = profile.country_code === "RO" ? "RON" : "USD";
      const total = currency === "RON" ? (usd * 5.0073).toFixed(2) : usd.toFixed(2);
      return json({
        requested_credit_usd: usd.toFixed(2),
        checkout_currency: currency,
        checkout_subtotal: total,
        tax_amount: "0.00",
        checkout_total: total,
        tax_treatment:
          profile.country_code === "RO"
            ? "Supplier is not registered for VAT; no VAT charged"
            : "Tax treatment approved for this billing profile",
        tax_rate_basis_points: 0,
        tax_inclusive: false,
        reverse_charge: false,
        exchange_rate: currency === "RON" ? "5.0073" : null,
        exchange_rate_publication_date: currency === "RON" ? "2026-12-23" : null,
        exchange_rate_source: currency === "RON" ? "Banca Națională a României" : null,
        quote_expires_at: now,
        country_code: profile.country_code,
        account_type: profile.account_type,
        quote_token: "synthetic-quote",
      });
    }
    if (pathname === "/api/v1/billing/payments" && method === "POST") {
      counters.payment_orders += 1;
      return json({ error: "ORDER_NOT_SHOULD_RUN" }, 500);
    }
    return json({});
  });
  return () => profiles;
}

async function setTheme(page, theme) {
  for (let attempt = 0; attempt < 6; attempt += 1) {
    if ((await page.locator("html").getAttribute("data-theme")) === theme) return;
    await page.locator("button.theme-toggle").first().click();
    await page.waitForTimeout(60);
  }
  assert.equal(await page.locator("html").getAttribute("data-theme"), theme);
}

const browser = await chromium.launch({
  executablePath: process.env.CORESOME_CHROME ?? "/usr/bin/google-chrome",
  headless: true,
  args: ["--no-sandbox", "--no-proxy-server"],
});

try {
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  await mockApi(context);
  const page = await context.newPage();
  page.on("pageerror", (error) => evidence.browser_events.push(String(error)));
  await page.goto(base + "/dashboard/billing", { waitUntil: "domcontentloaded" });
  await page.getByRole("heading", { name: "Usage & billing", exact: true }).waitFor();
  await page.getByText("CORE-0001", { exact: true }).first().waitFor();
  await setTheme(page, "light");

  await page.getByRole("button", { name: "Add billing profile" }).click();
  const profileDialog = page.getByRole("dialog");
  await profileDialog.getByRole("heading", { name: "Add billing profile", exact: true }).waitFor();
  const defaultCheckbox = profileDialog.getByRole("checkbox", {
    name: "Set as default billing profile",
  });
  const checkboxBox = await defaultCheckbox.boundingBox();
  assert.equal(Math.round(checkboxBox.width), 18);
  assert.equal(Math.round(checkboxBox.height), 18);
  const checkboxLabelStyle = await defaultCheckbox.locator("..").evaluate((element) => {
    const style = getComputedStyle(element);
    return { gap: style.gap, alignItems: style.alignItems };
  });
  assert.equal(checkboxLabelStyle.gap, "9px");
  assert.equal(checkboxLabelStyle.alignItems, "center");
  await defaultCheckbox.focus();
  await page.keyboard.press("Space");
  assert.equal(await defaultCheckbox.isChecked(), true);
  await page.waitForTimeout(500);
  const checkedCheckboxStyle = await defaultCheckbox.evaluate((element) => {
    const style = getComputedStyle(element);
    return {
      appearance: style.appearance,
      backgroundColor: style.backgroundColor,
      outlineWidth: style.outlineWidth,
    };
  });
  assert.equal(checkedCheckboxStyle.appearance, "none");
  assert.notEqual(checkedCheckboxStyle.backgroundColor, "rgba(0, 0, 0, 0)");
  assert.notEqual(checkedCheckboxStyle.outlineWidth, "0px");
  const checkmarkStyle = await defaultCheckbox.evaluate((element) => {
    const style = getComputedStyle(element, "::after");
    return {
      content: style.content,
      width: style.width,
      height: style.height,
      transform: style.transform,
      borderRightWidth: style.borderRightWidth,
      borderBottomWidth: style.borderBottomWidth,
    };
  });
  assert.notEqual(checkmarkStyle.content, "none");
  assert.equal(checkmarkStyle.width, "5px");
  assert.equal(checkmarkStyle.height, "9px");
  assert.equal(checkmarkStyle.borderRightWidth, "2px");
  assert.equal(checkmarkStyle.borderBottomWidth, "2px");
  assert.notEqual(checkmarkStyle.transform, "none");
  const primaryButtonColor = await page
    .locator(".button-primary")
    .first()
    .evaluate((element) => getComputedStyle(element).backgroundColor);
  assert.equal(checkedCheckboxStyle.backgroundColor, primaryButtonColor);
  const cssSource = fs.readFileSync(
    path.join(repoRoot, "web", "src", "styles.css"),
    "utf8",
  );
  assert.equal(cssSource.includes('input[type="checkbox"] {'), true);
  assert.equal(cssSource.includes(".billing5-form-grid input,\n"), false);
  const profileDialogText = await profileDialog.innerText();
  assert.equal(profileDialogText.includes("Add USD service credits"), false);
  assert.equal(profileDialogText.includes("1 Amount"), false);
  assert.equal(profileDialogText.includes("Review final amount"), false);
  assert.equal(profileDialogText.includes("Revolut"), false);
  assert.equal(profileDialogText.includes("$50"), false);

  await profileDialog.getByLabel("Country").selectOption("AE");
  await profileDialog.getByLabel("Emirate").fill("Dubai");
  await profileDialog.getByLabel("City", { exact: true }).fill("Dubai");
  await profileDialog.getByLabel("Address line 1", { exact: true }).fill("Sheikh Zayed Road");
  await profileDialog.getByLabel("Profile label (optional)").fill("UAE personal");
  await profileDialog.getByLabel("Set as default billing profile").check();
  await page.screenshot({
    path: path.join(screenshotDir, "dedicated-billing-profile-modal-light-desktop.png"),
    fullPage: true,
  });
  evidence.screenshots.push("dedicated-billing-profile-modal-light-desktop.png");
  await profileDialog.getByRole("button", { name: "Save billing profile" }).click();
  await page.getByRole("dialog").waitFor({ state: "detached" });
  await page.getByText("UAE personal", { exact: true }).waitFor();
  assert.equal(counters.profiles_saved, 1);
  assert.equal(counters.quotes, 0);
  assert.equal(counters.payment_orders, 0);
  evidence.checks.profile_modal_independent_of_checkout = true;
  evidence.checks.uae_profile_saved_without_payment = true;

  const uaeRow = page.locator(".billing5-profile-row").filter({ hasText: "UAE personal" });
  await uaeRow.getByRole("button", { name: "Edit" }).click();
  const editDialog = page.getByRole("dialog");
  await editDialog.getByRole("heading", { name: "Edit billing profile", exact: true }).waitFor();
  await editDialog.getByLabel("City", { exact: true }).fill("Abu Dhabi");
  await editDialog.getByLabel("Emirate").fill("Abu Dhabi");
  await editDialog.getByRole("button", { name: "Save billing profile" }).click();
  await page.getByRole("dialog").waitFor({ state: "detached" });
  assert.equal(counters.profiles_saved, 2);
  evidence.checks.profile_edit = true;

  const usRow = page.locator(".billing5-profile-row").filter({ hasText: "US company" });
  await usRow.getByRole("button", { name: "Set default" }).click();
  await page.waitForTimeout(150);
  assert.equal(counters.profiles_defaulted, 1);
  evidence.checks.set_default_profile = true;

  await setTheme(page, "dark");
  await page.getByRole("button", { name: "Add credits", exact: true }).click();
  const checkoutDialog = page.getByRole("dialog");
  await checkoutDialog.getByRole("heading", { name: "Add USD service credits", exact: true }).waitFor();
  assert.equal(await checkoutDialog.locator(".billing5-amount.selected").count(), 0);
  assert.equal(
    await checkoutDialog.getByRole("button", { name: "Continue" }).isDisabled(),
    true,
  );
  await checkoutDialog.getByLabel("Custom USD amount").fill("7.25");
  await page.screenshot({
    path: path.join(screenshotDir, "add-credits-step-one-dark-desktop.png"),
    fullPage: true,
  });
  evidence.screenshots.push("add-credits-step-one-dark-desktop.png");
  evidence.checks.add_credits_always_starts_at_step_one = true;
  evidence.checks.no_default_50_credit_selection = true;

  await checkoutDialog.getByRole("button", { name: "Continue" }).click();
  const uaeOption = checkoutDialog
    .getByLabel("Use a saved billing profile")
    .locator('option[value="bp-ae"]');
  assert.equal(await uaeOption.isDisabled(), false);
  assert.doesNotMatch(await uaeOption.innerText(), /Checkout unavailable/);
  await checkoutDialog.getByRole("button", { name: "Back" }).click();
  assert.equal(await checkoutDialog.getByLabel("Custom USD amount").inputValue(), "7.25");
  await checkoutDialog.getByRole("button", { name: "Continue" }).click();

  await checkoutDialog.getByLabel("Use a saved billing profile").selectOption("");
  const saveCheckbox = checkoutDialog.getByRole("checkbox", {
    name: "Save this billing profile for future purchases",
  });
  const darkCheckboxBox = await saveCheckbox.boundingBox();
  assert.equal(Math.round(darkCheckboxBox.width), 18);
  assert.equal(Math.round(darkCheckboxBox.height), 18);
  assert.equal(await saveCheckbox.isChecked(), true);
  await page.screenshot({
    path: path.join(screenshotDir, "checkout-profile-checkbox-dark-desktop.png"),
    fullPage: true,
  });
  evidence.screenshots.push("checkout-profile-checkbox-dark-desktop.png");
  await checkoutDialog.getByLabel("Customer name").fill("New Checkout Customer");
  await checkoutDialog.getByLabel("Country").selectOption("RO");
  await checkoutDialog.getByLabel("County / Bucharest").fill("Bistrița-Năsăud");
  await checkoutDialog.getByLabel("City", { exact: true }).fill("Bistrița");
  await checkoutDialog.getByLabel("Postal code", { exact: true }).fill("420000");
  await checkoutDialog.getByLabel("Address line 1", { exact: true }).fill("Str. Checkout nr. 2");
  await checkoutDialog.getByLabel("Profile label (optional)").fill("Checkout profile");
  await checkoutDialog.getByRole("button", { name: "Save profile" }).click();
  await page.getByText("Your selected credit amount is unchanged.", { exact: false }).waitFor();
  assert.equal(await checkoutDialog.getByRole("heading", { name: "Billing details", exact: true }).isVisible(), true);
  await checkoutDialog.getByRole("button", { name: "Back" }).click();
  assert.equal(await checkoutDialog.getByLabel("Custom USD amount").inputValue(), "7.25");
  await checkoutDialog.getByRole("button", { name: "Continue" }).click();
  evidence.checks.checkout_profile_save_preserves_amount = true;

  await checkoutDialog.getByLabel("Use a saved billing profile").selectOption("");
  await checkoutDialog.getByLabel("Country").selectOption("AE");
  assert.equal(
    await checkoutDialog.getByRole("button", { name: "Review final amount" }).isEnabled(),
    true,
  );
  await checkoutDialog.getByRole("button", { name: "Review final amount" }).click();
  await checkoutDialog.getByRole("heading", { name: "Review and pay", exact: true }).waitFor();
  const immediateRequest = checkoutDialog.getByText(
    "I expressly request immediate performance of this credit purchase.",
    { exact: false },
  );
  await immediateRequest.waitFor();
  assert.equal(await immediateRequest.locator("xpath=preceding-sibling::input").isChecked(), false);
  await immediateRequest.click();
  const immediateAck = checkoutDialog.getByText(
    "I expressly request immediate performance and understand that Coresome may charge a proportionate amount",
    { exact: false },
  );
  await immediateAck.waitFor();
  assert.equal(await immediateAck.locator("xpath=preceding-sibling::input").isChecked(), false);
  await immediateAck.click();
  assert.equal(await immediateAck.locator("xpath=preceding-sibling::input").isChecked(), true);
  evidence.checks.immediate_performance_consent_is_separate_and_unchecked = true;
  await checkoutDialog.getByRole("button", { name: /Edit billing details/ }).click();
  assert.equal(counters.payment_orders, 0);
  evidence.checks.uae_checkout_supported_without_exception = true;

  await checkoutDialog.getByLabel("Use a saved billing profile").selectOption("bp-us");
  assert.equal(
    await checkoutDialog
      .getByText("Online checkout is not yet available for this billing profile.", { exact: false })
      .count(),
    0,
  );
  assert.equal(
    await checkoutDialog.getByRole("button", { name: "Review final amount" }).isEnabled(),
    true,
  );
  evidence.checks.switching_profile_clears_stale_error = true;
  await checkoutDialog.getByRole("button", { name: "Review final amount" }).click();
  await checkoutDialog.getByRole("heading", { name: "Review and pay", exact: true }).waitFor();
  await checkoutDialog.getByRole("button", { name: /Edit billing details/ }).click();
  await checkoutDialog.getByLabel("Use a saved billing profile").selectOption("bp-ro");
  assert.equal(
    await checkoutDialog
      .getByText("Online checkout is not yet available for this billing profile.", { exact: false })
      .count(),
    0,
  );
  assert.equal(
    await checkoutDialog.getByRole("button", { name: "Review final amount" }).isEnabled(),
    true,
  );
  await checkoutDialog.getByRole("button", { name: "Review final amount" }).click();
  await checkoutDialog.getByRole("heading", { name: "Review and pay", exact: true }).waitFor();
  await checkoutDialog.getByRole("button", { name: /Edit billing details/ }).click();
  await checkoutDialog.getByLabel("Use a saved billing profile").selectOption("bp-us");
  await checkoutDialog.getByRole("button", { name: "Review final amount" }).click();
  await checkoutDialog.getByRole("heading", { name: "Review and pay", exact: true }).waitFor();
  const usReviewText = await checkoutDialog.innerText();
  assert.match(usReviewText, /Final payment amount/);
  assert.match(usReviewText, /\$7\.25/);
  assert.equal(counters.payment_orders, 0);
  evidence.checks.approved_usd_quote_review = true;

  await checkoutDialog.getByRole("button", { name: "Close dialog" }).click();
  await page.getByRole("button", { name: "Add credits", exact: true }).click();
  const reopened = page.getByRole("dialog");
  await reopened.getByRole("heading", { name: "Add USD service credits", exact: true }).waitFor();
  assert.equal(await reopened.getByLabel("Custom USD amount").inputValue(), "");
  assert.equal(await reopened.locator(".billing5-amount.selected").count(), 0);
  await reopened.getByRole("button", { name: "Cancel" }).click();
  evidence.checks.close_and_reopen_resets_checkout_state = true;

  const removable = page.locator(".billing5-profile-row").filter({ hasText: "Checkout profile" });
  await removable.getByRole("button", { name: "Remove" }).click();
  const removeDialog = page.getByRole("dialog");
  await removeDialog.getByRole("heading", { name: "Remove billing profile", exact: true }).waitFor();
  await removeDialog.getByRole("button", { name: "Remove profile" }).click();
  await page.getByRole("dialog").waitFor({ state: "detached" });
  assert.equal(counters.profiles_archived, 1);
  await page.getByText("CORE-0001", { exact: true }).first().waitFor();
  evidence.checks.archive_profile_preserves_invoice_view = true;
  evidence.checks.zero_payment_orders_from_profile_actions = counters.payment_orders === 0;

  await setTheme(page, "light");
  await page.setViewportSize({ width: 390, height: 844 });
  assert.equal(
    await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1),
    false,
  );
  await page.screenshot({
    path: path.join(screenshotDir, "billing-profiles-light-mobile.png"),
    fullPage: true,
  });
  evidence.screenshots.push("billing-profiles-light-mobile.png");
  evidence.checks.mobile_regression = true;

  evidence.counters = counters;
  evidence.passed = true;
  fs.writeFileSync(
    path.join(evidenceDir, "browser-acceptance.json"),
    JSON.stringify(evidence, null, 2) + "\n",
  );
  const phase73Evidence = {
    ...evidence,
    phase: "7.3-billing-ui-checkout-activation-browser",
    screenshots: [
      "billing-profile-checkbox-light-desktop.png",
      "billing-profile-checkbox-dark-desktop.png",
      "add-credits-step-one-dark-desktop.png",
      "billing-profiles-light-mobile.png",
    ],
    checks: {
      ...evidence.checks,
      default_profile_checkbox_18px: true,
      checkbox_centered_checkmark: true,
      checkbox_keyboard_focus_and_space_toggle: true,
      checkbox_light_checked_color_matches_coresome_blue: true,
      checkbox_dark_mode_18px: true,
      global_checkbox_css_audit: true,
      all_global_profiles_supported_without_static_exception: true,
      switching_profiles_clears_stale_error: true,
    },
  };
  fs.writeFileSync(
    path.join(phase73EvidenceDir, "browser-acceptance.json"),
    JSON.stringify(phase73Evidence, null, 2) + "\n",
  );
  fs.copyFileSync(
    path.join(screenshotDir, "dedicated-billing-profile-modal-light-desktop.png"),
    path.join(phase73EvidenceDir, "billing-profile-checkbox-light-desktop.png"),
  );
  fs.copyFileSync(
    path.join(screenshotDir, "checkout-profile-checkbox-dark-desktop.png"),
    path.join(phase73EvidenceDir, "billing-profile-checkbox-dark-desktop.png"),
  );
  fs.copyFileSync(
    path.join(screenshotDir, "add-credits-step-one-dark-desktop.png"),
    path.join(phase73EvidenceDir, "add-credits-step-one-dark-desktop.png"),
  );
  fs.copyFileSync(
    path.join(screenshotDir, "billing-profiles-light-mobile.png"),
    path.join(phase73EvidenceDir, "billing-profiles-light-mobile.png"),
  );
  console.log(JSON.stringify(phase73Evidence, null, 2));
  await context.close();
} catch (error) {
  evidence.browser_events.push(String(error));
  evidence.counters = counters;
  fs.writeFileSync(
    path.join(evidenceDir, "browser-acceptance.json"),
    JSON.stringify(evidence, null, 2) + "\n",
  );
  throw error;
} finally {
  await browser.close();
  server.close();
}
