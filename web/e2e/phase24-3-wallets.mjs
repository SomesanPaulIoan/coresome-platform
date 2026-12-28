// Read-only reconciliation before any paid QA deployment. Never emit account or receipt IDs.
import {chromium, expect} from "@playwright/test";
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFileSync} from "node:fs";
import {customer, get, logout} from "./phase24-3-customer.mjs";

const audit = JSON.parse(readFileSync(process.argv[2], "utf8"));
assert.deepEqual(audit.customers.map(row => row.account), ["A", "B"]);
const browser = await chromium.launch({channel:"chrome", args:["--disable-gpu"]});
const users = new Set(), receipts = new Set(), results = [];
let step = "sign in";
try {
  for (const row of audit.customers) {
    const width = row.account === "A" ? 1440 : 390;
    const context = await browser.newContext({viewport:{width,height:900}});
    const page = await context.newPage();
    page.setDefaultTimeout(18000);
    try {
      step = "sign in";
      users.add(await customer(page,row.account.toLowerCase()));
      step = "billing summary";
      await page.goto("https://coresome.eu/dashboard/billing");
      await expect(page.getByRole("heading",{name:"Usage & billing"})).toBeVisible();
      const summary = await get(page,"billing/summary");
      const wallet = summary.real;
      assert(row.verified_approved_unique && row.promotional_entries === 0);
      assert(summary.billable_reservation_count === 0 && summary.open_usage_usd === 0);
      assert(wallet.promotional_balance_usd === 0 && wallet.pending_usage_usd === 0);
      assert(!wallet.payment_orders.length && !wallet.invoices.length && !wallet.promotional_transactions.length);
      const usd = row.balance_units / 100000000;
      assert(usd === 0 || usd === 10);
      assert([summary.balance_usd, wallet.balance_usd, wallet.spendable_balance_usd,
        wallet.available_after_open_usage_usd].every(value => value === usd));
      for (const label of ["Spendable USD credit", "Available after pending"]) {
        await expect(page.locator(".billing5-stats .stat").filter({hasText:label}).locator("strong"))
          .toHaveText("$" + usd.toFixed(2));
      }
      step = "ledger and receipt";
      assert.equal(wallet.transactions.length, row.ledger_entries);
      if (usd === 0) {
        assert(!row.ledger_entries && !row.adjustment_events && !row.exact_authorized_receipts);
        await expect(page.getByText("No account activity yet",{exact:true})).toBeVisible();
      } else {
        assert(row.audit_matches && row.exact_authorized_receipts === 1 && row.ledger_entries === 1);
        const [entry] = wallet.transactions;
        assert(entry.entry_type === "ADMIN_ADJUSTMENT" && entry.reference_type === "admin_adjustment");
        assert(entry.amount_usd === usd && entry.balance_after_usd === usd && entry.id);
        assert(entry.description === "Admin Adjustment: Phase 24.3 internal acceptance — no real payment.");
        assert(createHash("sha256").update(entry.id).digest("hex") === row.receipt_sha256);
        assert(!receipts.has(entry.id));
        receipts.add(entry.id);
        const activity = page.getByRole("row").filter({hasText:entry.description});
        await expect(activity.locator("td").nth(3)).toHaveText("+$10.00");
        await expect(activity.locator("td").nth(4)).toHaveText("$10.00");
      }
      results.push({account:row.account,width,spendable_usd:usd,available_usd:usd,usage_usd:0,
        entries:wallet.transactions.length,verified_receipts:usd === 10 ? 1 : 0,payment_orders:0,invoices:0});
    } finally {
      try { await logout(page); } finally { await context.close(); }
    }
  }
  assert.equal(users.size,2);
  console.log(JSON.stringify({checked:new Date().toISOString(),production_https:true,distinct_customers:true,
    compared_to_audit:audit.checked,logout_confirmed:true,customers:results},null,2));
} catch (error) {
  console.error("Wallet verification stopped",step,error.name,
    error.stack?.split("\n").filter(line=>line.includes("phase24-3-wallets.mjs:")).map(line=>line.slice(-9)));
  process.exitCode = 1;
} finally {
  await browser.close();
}
