# Phase 7.1 Operations Runbook

## Service scope

Operate only coresome-commercial.service. Never restart the VPS Docker daemon,
zle-prod-*, PostgreSQL, Caddy, Tailscale, a GPU rig or the full VPS for a
Phase 7.1 deployment.

Release root: /opt/coresome-commercial/releases/  
Active link: /opt/coresome-commercial/current/  
Config: /etc/coresome-commercial/config.json

## Background processing

The commercial worker advances these durable queues:

1. Verified payment reconciliation and invoice issuance.
2. Original SmartBill PDF fetch/cache with bounded backoff.
3. Invoice email through transactional_email_outbox.
4. Optional SmartBill collection reconciliation when explicitly enabled.
5. Promotional expiry and usage-aware balance notification episodes.
6. Prerequisite provider reconciliation.

The PDF cache and email outbox are rebuilt from PostgreSQL state after a
restart. Do not delete a FAILED or DELIVERY_UNCERTAIN row to fix a queue;
inspect its sanitized error and provider state first.

## Invoice PDF recovery

Check the invoice without selecting or printing external_pdf_url:

    SELECT id, external_number, status, pdf_status, pdf_attempt_count,
           length(pdf_bytes), pdf_sha256, pdf_last_error, pdf_next_attempt_at
    FROM invoice_records
    ORDER BY created_at DESC;

ISSUED with PDF PENDING/FAILED is valid. AVAILABLE is set only after a bounded,
%PDF-/%%EOF-validated provider response is stored. The customer API never
triggers a provider download and never returns external_pdf_url.

## Invoice email status

    SELECT id, status, attempt_count, sent_at, message_id, last_error
    FROM transactional_email_outbox
    WHERE template = 'invoice_delivery'
    ORDER BY created_at DESC;

Interpretation:

- QUEUED/PENDING_CREDENTIALS: durable retry state.
- SENT: SMTP accepted the message.
- FAILED: automatic retry remains scheduled unless next_attempt_at is null.
- DELIVERY_UNCERTAIN: SMTP may have accepted before disconnect; automatic
  retry is deliberately suppressed. Verify before an audited manual resend.

Use Administration -> Financial -> Invoice management for PDF download and
explicit confirmed resend. Customer resend has a 15-minute per-invoice limit.

## Balance notification settings

Administrators with MFA can manage defaults at:

Administration -> Financial -> Usage-aware balance notifications

Defaults:

- low threshold: $5.00
- early warning: 3 hours
- critical warning: 1 hour

Idle balances never generate a warning. Promotional forecasts include expiry.
BALANCE_EXHAUSTED occurs only after the actual exhaustion stop action.

## Live verification

1. Fetch https://coresome.eu/api/v1/public/status; require 4/4 hosts and 20/20
   commercially qualified GPUs.
2. Check untrusted/account-scoped invoice access: unauthenticated returns 401;
   an authenticated customer can retrieve only their own PDF; a cross-account
   request is indistinguishable from not found.
3. For an existing invoice, verify one sender row, SMTP ACCEPTED, one paid
   credit entry, one invoice, unchanged totals and no duplicate events.
4. Verify zero GPU claims and zero active instances before maintenance.
5. Verify coresome.eu, zecelaexamene.ro and zecelainfo.ro.

## Collection/e-Factura boundary

Do not enable invoicing.record_collection solely to make a status green.
SmartBill /payment changes accounting records. The workflow checks
/invoice/paymentstatus and never reposts an uncertain collection. Record the
accountant's decision first.

The downloaded official SmartBill OpenAPI specification has no e-Factura
submission endpoint. Check SmartBill/SPV manually and record the actual
submission status. Never infer e-Factura completion from PDF delivery.
