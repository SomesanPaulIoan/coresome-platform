// Test-owned, already verified accounts only. No trace, credentials, or account IDs in evidence.
import {chromium, expect} from "@playwright/test";
import {readFileSync, statSync} from "node:fs";
import {join} from "node:path";
import assert from "node:assert/strict";
const root = process.env.CORESOME_QA_DIR;
const site = "https://coresome.eu";
export function identity(letter) {
  assert(["a", "b"].includes(letter));
  const file = join(root, letter + ".json");
  assert.equal((statSync(file).mode | statSync(root).mode) & 0o077, 0);
  const account = JSON.parse(readFileSync(file, "utf8"));
  assert.equal(account.name, "Coresome QA 243 " + letter.toUpperCase());
  assert(account.registered && account.verified && account.email.includes("+coresome-qa243-" + letter + "-"));
  return account;
}

export async function customer(page, letter) {
  const account = identity(letter);
  await page.goto(site + "/login");
  await page.fill("#auth-email", account.email);
  await page.fill("#auth-password", account.password);
  await page.locator("form:has(#auth-email) button[type=submit]").click();
  await page.waitForURL(site + "/dashboard**");
  const session = await get(page, "auth/session");
  assert(session.authenticated && session.user.email === account.email && session.user.role === "customer" &&
         session.user.email_verified && session.user.status === "APPROVED" && session.user.can_deploy);
  return session.user.id;
}

export async function get(page, route) {
  const response = await page.request.get(site + "/api/v1/" + route, {maxRedirects:0});
  assert(response.ok());
  return response.json();
}

export async function logout(page) {
  assert.equal(new URL(page.url()).origin,site);
  const closed = await page.evaluate(async () => {
    const csrf = document.cookie.split("; ").find(item => item.startsWith("coresome_csrf="))?.split("=")[1];
    const response = await fetch("/api/v1/auth/logout", {method:"POST",
      headers:{"X-CSRF-Token":decodeURIComponent(csrf),"Content-Type":"application/json"},body:"{}"});
    return response.ok;
  });
  assert(closed && !(await get(page,"auth/session")).authenticated);
}

async function accounts() {
  const browser = await chromium.launch({channel:"chrome",args:["--disable-gpu"]});
  const pages = [];
  let phase = "sign-in";
  try {
    const results = [];
    const identities = new Set();
    for (const [letter,width] of [["a",1440],["b",390]]) {
      const context = await browser.newContext({viewport:{width,height:900}});
      const page = await context.newPage();
      page.setDefaultTimeout(18000);
      pages.push(page);
      phase = "sign-in";
      identities.add(await customer(page,letter));
      phase = "billing";
      await page.goto(site+"/dashboard/billing");
      await expect(page.getByRole("heading",{name:"Usage & billing"})).toBeVisible();
      const billing = await get(page,"billing/summary");
      const invoices = await get(page,"billing/invoices");
      assert(!billing.billable_reservation_count && billing.open_usage_usd === 0);
      phase = "SSH keys";
      await page.goto(site+"/dashboard/ssh-keys");
      const name = "Acceptance " + letter.toUpperCase();
      const before = (await get(page,"account/ssh-keys")).ssh_keys;
      if (!before.length) {
        await page.fill("#key-name", name);
        await page.fill("#key-value",readFileSync(join(root,"ssh-"+letter+".pub"),"utf8").trim());
        await page.getByRole("button",{name:"Save public key"}).click();
      }
      await expect(page.locator(".keys-list").getByText(name,{exact:true})).toBeVisible();
      const keys = (await get(page,"account/ssh-keys")).ssh_keys;
      assert(keys.length===1 && keys[0].name===name);
      const admin = await page.request.get(site+"/api/v1/admin/overview",{maxRedirects:0});
      assert([403,404].includes(admin.status()));
      const widths = [];
      for(const size of [1440,1280,768,390]) {
        await page.setViewportSize({width:size,height:900});
        await page.waitForTimeout(125);
        widths.push({width:size,overflow:await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1)});
      }
      results.push({width,session_verified:true,admin_denied:admin.status(),ssh_key_visible:true,
        open_usage:billing.open_usage_usd,balance_usd:billing.balance_usd,invoices:invoices.invoices?.length,widths});
    }
    assert.equal(identities.size,2);
    phase="isolation";
    const saved=await Promise.all(pages.map(page=>get(page,"account/ssh-keys")));
    assert.notEqual(saved[0].ssh_keys[0].id,saved[1].ssh_keys[0].id);
    const denials = [];
    // Only the two disposable QA keys just verified in their respective accounts.
    for (const [index, page] of pages.entries()) {
      const other = saved[1-index].ssh_keys[0];
      assert(other.id && other.name === (index===0 ? "Acceptance B" : "Acceptance A"));
      const status = await page.evaluate(async id => {
        const csrf = document.cookie.split("; ").find(item=>item.startsWith("coresome_csrf="))?.split("=")[1];
        const response = await fetch("/api/v1/account/ssh-keys/"+encodeURIComponent(id), {
          method:"DELETE", headers:{"X-CSRF-Token":decodeURIComponent(csrf),"Content-Type":"application/json"}, body:"{}",
        });
        return response.status;
      },other.id);
      assert.equal(status,404);
      denials.push(status);
    }
    for (const [index,page] of pages.entries()) {
      assert.equal((await get(page,"account/ssh-keys")).ssh_keys[0].id,saved[index].ssh_keys[0].id);
    }
    while(pages.length)await logout(pages.pop());
    console.log(JSON.stringify({production_https:true,accounts:results,distinct_identities:true,
      separate_key_lists:true,cross_account_revoke_denied:denials,keys_preserved:true,logout_confirmed:true,when:new Date().toISOString()},null,2));
  } catch (error) {
    console.error("Acceptance interrupted",phase,error.name,error.stack?.split("\n").filter(l=>l.includes("phase24-3-customer.mjs:")).map(l=>l.slice(-9)));
    process.exitCode=1;
  } finally {
    for(const page of pages)await logout(page).catch(()=>{});
    await browser.close();
  }
}
if(process.argv.includes("--verify-accounts"))await accounts();
