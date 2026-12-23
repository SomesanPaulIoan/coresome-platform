# Phase 6 Rollback Runbook

Use this runbook when the Phase 6 commercial release fails health, wallet,
migration, fleet or protected-infrastructure checks. Rollback is deliberately
incremental and preserves all financial history.

## Non-negotiable constraints

- Restart or roll back only `coresome-commercial.service` unless evidence shows
  the control plane or gateway is also affected.
- Never restart Docker, PostgreSQL, Tailscale, Caddy, `zle-prod-*`, public SSH
  or any GPU rig as part of a commercial rollback.
- Never drop `promotion_campaigns`, `invitation_batches`,
  `promotional_credit_grants` or `promotional_credit_ledger`.
- Never delete, rewrite or manually balance `real_credit_ledger` or
  `promotional_credit_ledger`.
- Never overwrite the live database with a backup without first recording
  every post-backup write and completing the database recovery procedure.
- Disable new financial writes before diagnosis, but do not disable durable
  storage of already-signed provider webhooks.

## Immediate commercial release rollback

The deployment tool already rolls back automatically when local health or the
protected-container identity check fails. For a manual rollback after an
accepted deployment:

1. Confirm whether any customer lifecycle or financial write is active. Stop
   new checkouts first if payments were enabled.
2. Preserve the current config and release evidence. The deployment created a
   root-only copy at:

   ```text
   /var/backups/coresome-commercial/config-before-phase6-wallet-4f35d6f-20261223.json
   ```

3. Point `current` to the previous immutable commercial release using an atomic
   symlink replacement; do not remove the Phase 6 release directory:

   ```bash
   cd /opt/coresome-commercial
   ln -s releases/phase5-final-catalog-476ad0b-20261221 current.rollback
   mv -T current.rollback current
   ```

4. Ensure the payment, checkout, invoicing and fiscal flags remain false before
   restart. The previous Phase 5 release understands the additive Phase 6
   schema and ignores the new tables.
5. Restart only the commercial service:

   ```bash
   systemctl restart coresome-commercial.service
   ```

6. Verify `http://127.0.0.3:29480/healthz` returns 200 and confirm the protected
   container IDs and fleet state are unchanged.
7. Keep the PostgreSQL migration and all Phase 6 rows in place. Migration `008`
   is additive and forward-compatible with the Phase 5 service.

## Emergency wallet mode rollback

Do not switch `funding_mode` back to `simulated` as an operational rollback.
That would reintroduce simulated customer funding and hide the real-credit
condition. If the real wallet code is faulty:

1. Keep `funding_mode=real`.
2. Disable new checkout immediately: `checkout_enabled=false`, then
   `payments.enabled=false`.
3. Keep the webhook endpoint and signing secret available if any external
   orders can complete.
4. Stop new deployments at the application/service boundary rather than
   fabricating or converting balances.
5. Roll back the commercial release symlink as above.
6. Reconcile every open payment order and usage interval from the provider and
   authoritative database before restoring service.

Changing funding mode can be considered only under a separately approved
maintenance plan, and must preserve all historical ledgers and customer
consents.

## Payment rollback

For a Revolut problem:

1. Set `payments.checkout_enabled=false`.
2. If necessary, set `payments.enabled=false`, but preserve the webhook endpoint
   and signing secret while external orders may still settle.
3. Do not create a replacement merchant credential or modify the sister-site
   webhooks.
4. List and reconcile every `CREATING`, `PENDING`, refunded, disputed and
   completed order against Revolut.
5. Preserve all `payment_webhook_events`, `payment_order_events`, payment
   orders, refunds and ledger entries.
6. Re-enable checkout only after the discrepancy is resolved and a fresh gate
   check passes.

If the webhook signing secret is compromised, rotate it with the reviewed
webhook workflow and bounded overlap. Confirm fresh delivery before removing
the old signature. Do not delete provider history.

## SmartBill rollback

For an invoicing problem:

1. Set `invoicing.enabled=false` immediately. Preserve
   `fiscal_gate_approved` and every local invoice row for reconciliation.
2. Do not delete or blindly retry a SmartBill document.
3. Inspect every `SUBMITTING` or `AMBIGUOUS` row and search SmartBill Cloud for
   the exact payment reference and CORE series.
4. Reconcile an existing document through the audited administrator workflow
   only after amount and PDF checks pass.
5. Coordinate any storno or credit note with the accountant. Partial fiscal
   corrections are not chosen automatically.

## Invitations and promotions rollback

The safest rollback is to preserve data and close redemption:

1. Use the MFA-gated administration workflow to disable the affected campaign
   and revoke unused invitations.
2. Disabling a campaign immediately blocks redemption and prevents new
   batches. Existing grants and ledger rows remain auditable.
3. If administrator access is unavailable, escalate as an incident. Any direct
   SQL change to campaign state requires owner approval, exact target IDs,
   before/after evidence and an independent audit record; never delete rows.
4. Promotional grants are never converted to paid credit or refunded as cash.
5. Expired or invalid grants remain excluded from spendable balance even if
   the service is briefly unavailable.

## Database migration rollback

Do not reverse migration `postgres:008_phase6_invitations_promotions` in place.
It only adds columns and tables and the Phase 5 code remains compatible with
it. Keeping the schema prevents loss of invitations, grants and audit history.

If the entire database must be recovered:

1. Stop the control authority before the commercial and gateway services.
2. Preserve a consistent snapshot of the current database even if it is
   suspected faulty.
3. Export and reconcile provider events and ledger writes newer than the
   backup.
4. Restore the verified encrypted backup into a separate PostgreSQL instance
   first.
5. Prove row counts, ledger chain, fleet claims and protected data before any
   production cutover.
6. Follow `BACKUP_AND_DISASTER_RECOVERY.md`; never copy decrypted backup data
   into Git or logs.

## Protected-infrastructure tripwire

Stop and roll back immediately if any protected identity changes:

```text
zle-prod-app-1=27f3c9f251b1
zle-prod-caddy-1=66e392389e1f
zle-prod-postgres-1=d9ae6154d8f2
coresome-postgres=331dcc667b24
```

Also stop if the running fleet reports fewer than 4/4 online hosts or 20/20
healthy GPUs, any duplicate claim, any active instance without an owner, any
unexpected stopped miner, or a power-limit drift from 320 W.

## Post-rollback verification

- [ ] Only the intended Coresome service was restarted.
- [ ] Commercial local health is 200.
- [ ] Payment, checkout, invoicing and fiscal activation flags are false.
- [ ] Real and promotional ledgers were not edited or deleted.
- [ ] Open provider orders/invoices are queued for reconciliation.
- [ ] 4/4 hosts online and 20/20 GPUs healthy and accounted for.
- [ ] 20/20 independent miners active at 320 W when no instance is allocated.
- [ ] Zero duplicate claims and zero orphaned claims.
- [ ] Protected container IDs are unchanged.
- [ ] `coresome.eu`, `zecelaexamene.ro` and `zecelainfo.ro` return HTTP 200.
- [ ] Incident evidence and the exact reason for rollback are recorded without
  secrets or customer data.
