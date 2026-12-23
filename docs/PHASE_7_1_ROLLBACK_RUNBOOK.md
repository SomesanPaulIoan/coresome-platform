# Phase 7.1 Rollback Runbook

## When to roll back

Roll back the commercial release if any of the following occurs after a
deployment:

- /healthz does not become healthy;
- protected container IDs change;
- real balances, ledger rows or invoice records change unexpectedly;
- the migration fails or schema validation fails;
- a public site becomes unavailable because of the commercial release;
- invoice downloads return invalid content or expose another account.

The migration is additive and does not delete financial records. Existing
invoice PDF bytes, delivery rows and balance states remain valid under the
previous release.

## Application rollback

1. Confirm active instances and GPU claims are zero.
2. Record protected container IDs.
3. Stop only coresome-commercial.service.
4. Point /opt/coresome-commercial/current back to
   /opt/coresome-commercial/releases/owner-payment-prep-4ce6085-20261223.
5. Start only coresome-commercial.service.
6. Verify local health and public sites.
7. Verify protected container IDs are unchanged.

Do not drop tables or columns, delete invoice rows, delete email attempts,
delete ledger entries, reverse invoices or issue a refund as part of an
application rollback. Do not restart Docker, PostgreSQL, Caddy, Tailscale,
unrelated services or any rig.

The deployment script performs this symlink rollback automatically when its
health checks fail.

## Financial safety

If payment or credit behavior is suspect, separately disable checkout through
an audited configuration change. Preserve the allowlist, Revolut webhook,
SmartBill credentials, invoices and ledger history for investigation.

Never reverse a credit or create a duplicate provider action based on an
uncertain response. Reconcile Revolut and SmartBill first.

## Database backup

The pre-deployment backup is:

control-plane-20261223T194036Z.tar.gz.gpg

SHA-256:

36a831a3f74d2e7874093b9634ca8c094020cf691d95d345bba407c58ee73537

The backup is encrypted, restore-verified, stored off-site with two replicas,
and contains the control, commercial and gateway databases. Never place the
decryption key in the VPS, Git or reports.
