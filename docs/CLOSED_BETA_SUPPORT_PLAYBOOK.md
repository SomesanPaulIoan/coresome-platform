# Closed Beta Support Playbook

Internal operating guide for the trusted first cohort. Do not publish this
document or include customer data in it.

## Service boundary

The beta supports only the explicitly approved cohort, hosts, templates and
workload sensitivity documented by the owner. Public registration and
unrestricted hostile multi-tenancy remain disabled. Coresome Compute remains
trusted-internal until the independent review and owner risk decision are
recorded. Sanitization-sensitive workloads are not supported.

## Channels and ownership

Primary on-call owner: **Paul Somesan**. Operational notifications and customer
escalations use `paul.somesan02@gmail.com` and the official Coresome mailboxes
below. There is no independent pager or secondary rotation; a full Rig 2 or
email outage is therefore an explicit coverage limitation.

- `support@coresome.eu`: registered-customer tickets and replies.
- `contact@coresome.eu`: public enquiries and cohort onboarding questions.
- `billing@coresome.eu`: payment and invoice delivery only.
- `alerts@coresome.eu`: infrastructure alerts sent to the configured owner
  mailbox.
- `noreply@coresome.eu`: transactional account and lifecycle notices; replies
  are not customer support.

The owner resolves identity, billing and residual-risk decisions. The service
operator may run read-only diagnostics and audited lifecycle recovery. A
support reply does not authorize a refund, payment, credit adjustment, account
restoration, GPU reset, host reboot or security-policy change.

## Triage order

1. **Security or exposed data:** suspend affected account or browser session
   using the existing control, preserve audit evidence, notify the owner and
   follow `INCIDENT_RESPONSE_RUNBOOK.md`. Do not copy customer files or logs.
2. **Fleet or control-plane outage:** verify service health, host heartbeats,
   PostgreSQL and independent monitoring before changing anything. Preserve
   active GPU fences and local claims.
3. **Instance unavailable:** confirm ownership and deployment ID, inspect the
   authoritative lifecycle status and status reason, then use the idempotent
   supported Stop/Restart/Terminate operation only for that deployment.
4. **Billing, payment or invoice:** compare the immutable quote snapshot,
   usage snapshot, paid ledger, promotional ledger and provider record. Never
   edit a ledger directly.
5. **Application or documentation:** reproduce on a synthetic workload and
   retain the smallest non-sensitive evidence needed.

## Required checks before acting

- Verify the authenticated account owns the instance or ticket.
- Never ask for a password, TOTP code, recovery code, private SSH key or
  invitation link. Ask the customer to rotate an exposed credential.
- Never record terminal input/output, pasted content, Jupyter traffic or file
  contents. Use only lifecycle metadata, status codes and sanitized metrics.
- Confirm the exact deployment or GPU UUID. Do not use a host-wide Docker
  restart, prune, driver reload or power change.
- Stop only the selected customer deployment. Unrelated containers and miners
  must retain their original IDs and 320 W limits.
- Do not reset or quarantine a GPU from a support ticket without a separately
  approved isolation plan.

## Recovery actions

- **Stuck provisioning:** poll the idempotent status. Reissue a Start or Stop
  only when the state contract allows it. An uncertain claim stays fenced
  until the agent acknowledges cleanup.
- **Browser tool failure:** revoke the deployment-scoped browser grant and
  request a fresh tool grant. A tab close must not stop or rebill the
  deployment.
- **SSH failure:** verify the account key, route and active deployment. Public
  forwarding remains disabled; do not enable a generic proxy.
- **Storage pressure:** stop acceptance work and use the storage accounting
  view. Never prune Docker globally or delete an unidentified path.
- **Payment or invoice discrepancy:** preserve provider IDs and move the case
  to billing investigation. Production payments, invoices and reconciliations
  remain authoritative in the existing services.

## Customer communication

Use plain language and give one next action. Do not expose internal phase
names, host addresses, Tailscale, container IDs, implementation details or
other customers. State what is confirmed, what is still being checked and
when the customer will hear next. Do not promise a refund, recovery time,
sanitization or certification without recorded owner authority.

## Closeout

Record the ticket outcome and sanitized incident reference. Confirm no
temporary grant, test file, reservation or browser session remains. Recheck
account ownership, active instance count, GPU claims and mining restoration
when a lifecycle action was required. Escalate missing paging or on-call
coverage as an operational gap rather than reporting it as configured.
