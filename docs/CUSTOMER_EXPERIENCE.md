# Coresome Customer Experience

## Public information architecture

The public website presents Coresome as an owner-operated GPU cloud. It is organized around:

- a concise product overview and live capacity;
- the live GPU marketplace;
- qualified applications and models;
- published GPU and storage pricing;
- versioned documentation;
- public service status;
- legal, privacy, acceptable-use, retention and security pages.

Availability, pricing, models and templates come from public backend endpoints. The website does not embed a second hard-coded price list or invent deployability when an exact qualification rule is absent.

## Physical locations

Customer-facing offers expose a public location label and country, not private host identities or GPU UUIDs. Placement remains a scheduler decision after the customer selects an offer, count and qualified environment.

Capacity is shown as a live snapshot. The deployment quote revalidates it.

## Authentication shell

The public header changes with session state. Approved accounts can reach the dashboard, deployments, usage, SSH keys, security, support and administration when their role permits it.

Sign-in, invitation registration, email verification, password recovery and account security are separate flows. Registration remains invitation-only and cannot approve itself.

## Dashboard

The dashboard shows only account-owned resources:

- current and recent instances;
- running, stopped and retained-storage state;
- account balance and pending usage;
- SSH public keys;
- active sessions and security events;
- support tickets;
- notifications.

The UI communicates confirmed backend state. Loading skeletons, stale tags and retry states do not imply that an action succeeded.

## Instances

An instance page shows:

- accepted template, GPU count, package and immutable pricing snapshot;
- lifecycle state and event timeline;
- approved Web Terminal, File Manager, Jupyter or application actions;
- monitoring and bounded, redacted logs;
- public SSH connection details when READY and SSH was enabled;
- Stop, Start, Restart and Terminate controls with state-aware confirmation.

A hidden or forged browser button cannot bypass backend ownership and lifecycle checks.

## GPU Cloud and deployment

The marketplace shows public offers, supported GPU counts, per-GPU VRAM, included resources and live availability. The deployment workflow then validates the exact selected offer and count against template or model qualification.

The review step shows:

- itemized GPU and additional-storage components;
- included CPU, RAM and SSD;
- hourly, daily and monthly projections;
- storage-only stopped rate;
- pricing and policy versions;
- qualification and compatibility checks.

If capacity, pricing or qualification changes, the backend returns a refreshed quote for explicit confirmation. Accepted deployments store their immutable snapshot.

## Applications and models

The model and application catalogs expose exact revisions, licenses, precision, VRAM, parallelism and cache state. Guided applications reuse the existing instance contract and scheduler; they do not create another allocation path.

Unavailable entries explain why they cannot be used. The wizard never selects a configuration that the quote or scheduler will reject.

## Billing

The Usage & Billing area shows:

- paid and promotional credit separately;
- pending usage;
- available credit and current hourly spending;
- estimated remaining runtime only when spending is active;
- payment and invoice history;
- billing profiles and immutable invoice snapshots;
- refunds, disputes and provider reconciliation state.

Credits and rates are real service values. A browser return or purchase size does not create a low-balance warning. Notifications depend on actual running or retained charges.

## SSH and security

Customers add only public SSH keys. The dashboard displays exact connection data and host-key fingerprints after readiness. Activity and security events are account-scoped. MFA enrollment is limited to administrators.

## Support

Support tickets and replies are tied to the authenticated account. Customer messages are rendered as text and are never treated as executable Markdown or HTML. Support views expose only necessary account and deployment context and never customer file content, terminal streams or secrets.

## Responsive behavior and accessibility

The product supports desktop and mobile layouts, light and dark themes, keyboard navigation, focus trapping in dialogs, reduced motion and horizontally scrollable technical tables. The documentation adds search, table of contents, anchored headings, code copying and language tabs.

Browser acceptance covers desktop and 390 px mobile layouts, light/dark themes, keyboard focus, deployment confirmation, lifecycle controls, billing, tickets, documentation, Jupyter isolation and console/network failures.

## Current limitations

- No customer deployment API, API key, SDK, CLI or webhook product.
- No custom image upload interface.
- Public registration and unrestricted onboarding remain disabled.
- Browser and SSH transfer sessions share the current service-host data path.
- Jupyter is accessed only through the approved isolated origin; port forwarding is disabled.

The public experience should remain consistent with the backend even when this removes a convenient shortcut. See [CUSTOMER_API.md](CUSTOMER_API.md), [FRONTEND_ARCHITECTURE.md](FRONTEND_ARCHITECTURE.md) and [PUBLIC_LAUNCH_CHECKLIST.md](PUBLIC_LAUNCH_CHECKLIST.md).
