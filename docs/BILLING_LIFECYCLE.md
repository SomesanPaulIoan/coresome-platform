# Billing Lifecycle

## Overview

Billing follows authoritative infrastructure state and accepted pricing. The browser, client clock and live price table do not determine a charge.

~~~mermaid
flowchart LR
    quote["Versioned quote"] --> deploy["Accepted deployment snapshot"]
    deploy --> ready["Verified READY interval"]
    ready --> usage["Exact usage snapshot"]
    usage --> ledger["Append-only credit movement"]
    purchase["Verified payment"] --> credit["Paid-credit entry"]
    credit --> ledger
    promotion["Valid invitation redemption"] --> grant["Expiring promotional grant"]
    grant --> ledger
~~~

## Deployment quote

A quote captures:

- exact offer, template/model and GPU count;
- vCPU, RAM and included storage;
- total and additional SSD;
- running and stopped component rates;
- standard/minimum package policy;
- pricing engine and policy versions;
- opaque quote identity and expiry.

The deploy transaction rechecks the account, live capacity, qualification, pricing version and quote. A change returns a conflict and refreshed quote for explicit confirmation. Accepted deployments store the snapshot.

## Running usage

Provisioning is not charged. Running usage begins only after the host confirms READY through exact devices, runtime profile and authenticated session readiness.

For actual lifecycle intervals, Coresome records GPU count/models, CPU, RAM, reserved SSD, exact start/end and a billable reason. The commercial reconciliation converts those intervals using the deployment's immutable pricing snapshot.

Usage is accrued idempotently. Retried reconciliation can add only the difference from previously recorded consumption. Corrections are appended separately.

## Stop and Start

Stop confirms workload shutdown before releasing compute. GPU-hour usage closes. The entire reserved SSD remains on the original host and is billed at the published storage-only rate.

Start reacquires compute on that host and begins a new running interval. A failed Start does not create a fictional running interval. The workspace never moves hosts implicitly.

## Termination and interruption

Termination closes all open usage at the acknowledged cleanup boundary, releases reserved storage and ends instance billing. Interrupted or failed provisioning remains non-billable until a valid ready interval exists.

If a control-plane or provider outage prevents immediate reconciliation, an interval may remain pending. It is closed from authoritative records later rather than inferred from a browser timer.

## Credits

Paid credit and promotional credit are separate.

- Paid credit is spendable after provider verification.
- Promotional credit expires, has policy priority and cannot become paid credit.
- Pending usage appears separately from finalized movements.
- Available credit accounts for eligible sources, expiry and pending usage.
- An idle purchase alone does not trigger a low-balance warning.
- Exhaustion can stop running compute while retained storage follows its policy.

## Invoicing

A verified completed purchase creates an immutable billing snapshot and one eligible SmartBill `CORE` invoice. Issuance, original PDF retrieval, email delivery, collection and any separate tax-authority state move independently.

Refund and dispute outcomes use provider identity and reconciliation. They do not rewrite the original order, invoice or ledger chain; corrections are appended.

## Evidence

- [billing reconciliation](evidence/phase14/billing-reconciliation.json)
- [lifecycle acceptance](evidence/phase14/lifecycle-acceptance.json)
- [PAYMENT_ARCHITECTURE.md](PAYMENT_ARCHITECTURE.md)
- [FINANCIAL_LEDGER.md](FINANCIAL_LEDGER.md)
- [PRICING.md](PRICING.md)
