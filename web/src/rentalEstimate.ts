import type { RealBillingSummary } from "./types";

// The API has already deducted open usage. Project the remaining balance at
// today's combined rate, spending eligible grants in ledger expiry order.
export function rentalMinutes(wallet: RealBillingSummary, hourly: number, now: number) {
  const rate = hourly + wallet.current_spending_rate_usd;
  const available = wallet.available_after_open_usage_usd;
  if (!Number.isFinite(rate) || rate <= 0 || !Number.isFinite(available)) return null;
  let pending = Math.max(0, wallet.pending_usage_usd);
  let usable = 0;
  let eligible = wallet.promotional_balance_usd;
  const grants = (wallet.promotional_grants ?? []).filter(g => g.status === "ACTIVE")
    .sort((a,b) => Date.parse(a.expires_at) - Date.parse(b.expires_at));
  for (const grant of grants) {
    const until = (Date.parse(grant.expires_at) - now) / 3600000;
    if (!Number.isFinite(until) || until <= 0) continue;
    const credit = Math.min(eligible, grant.remaining_credit_usd);
    eligible -= credit;
    const reserved = Math.min(credit, pending);
    pending -= reserved;
    usable += Math.max(0, Math.min(credit - reserved, until * rate - usable));
  }
  const estimate = Math.min(available, usable + wallet.balance_usd - pending);
  return Number.isFinite(estimate) ? Math.max(0, Math.floor(60 * estimate / rate)) : null;
}
