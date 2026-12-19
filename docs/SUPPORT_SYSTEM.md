# Coresome Support System

The support system is part of the isolated commercial service and uses the
existing commercial SQLite database. It does not create another scheduler or
application database. Migration `008_support_tickets.sql` adds tickets,
messages, unread counters, and support rate limits.

## Status model

| Status | Meaning | Customer reply | Close |
| --- | --- | --- | --- |
| `OPEN` | Newly created and awaiting triage | Allowed | Not yet |
| `WAITING_FOR_SUPPORT` | Customer replied or reopened the issue | Allowed | Not yet |
| `WAITING_FOR_CUSTOMER` | Support replied and needs a customer response | Allowed | Allowed |
| `RESOLVED` | Support marked the issue resolved | Allowed; reopens to `WAITING_FOR_SUPPORT` | Allowed |
| `CLOSED` | Read-only final state | Rejected with HTTP 409 | Already closed |

An administrator may explicitly change status. A customer reply moves an open,
resolved, or waiting-for-customer ticket to `WAITING_FOR_SUPPORT`. An
administrator reply moves it to `WAITING_FOR_CUSTOMER`. The customer close
action creates a system message and is limited to `RESOLVED` or
`WAITING_FOR_CUSTOMER` tickets.

## Customer API

- `GET /api/v1/support/tickets` lists only the authenticated account's tickets.
- `POST /api/v1/support/tickets` creates a ticket with subject, category,
  description, and an optional owned deployment.
- `GET /api/v1/support/tickets/<id>` returns the conversation and clears the
  customer unread counter.
- `POST /api/v1/support/tickets/<id>/messages` adds a customer reply.
- `POST /api/v1/support/tickets/<id>/close` closes an eligible ticket.
- `GET /api/v1/account/notifications` returns actual unread support replies.

Ticket categories are `technical_issue`, `deployment_issue`, `billing`,
`account_security`, and `general_inquiry`.

## Administrator API

Administrator endpoints remain under `/api/v1/admin/support/tickets` and are
denied at the public Caddy edge. The private Tailscale endpoint requires an
authenticated administrator role.

- The ticket queue filters by status, category, and creation-date range.
- Opening a ticket clears `admin_unread`.
- Administrators can reply, change status, assign a ticket to an administrator,
  or unassign it.
- Every administrative mutation writes an audit event.

## Isolation and content handling

- Every customer query is scoped by the authenticated user ID.
- An associated deployment is accepted only when the deployment belongs to the
  same account. Missing and cross-account resources return 404.
- React renders message bodies as text; no user content is interpreted as HTML.
- Subjects are limited to 140 characters, descriptions and replies to 10,000
  characters, and tickets to 200 messages.
- Obvious PEM private-key blocks are rejected before storage.
- Ticket creation is limited to five per account per hour; messages share a
  forty-per-hour account limit.
- Audit details record category, ownership association, and status metadata,
  not message bodies or credentials.
- Support works for pending and suspended accounts so those users can resolve
  access and billing problems without weakening compute authorization.

## Notifications

Unread support replies appear in the authenticated application bell and on the
Support navigation item. A ticket view marks customer messages read. Email
delivery is not configured and is not represented as active.

## Public support page

`/contact` explains that authenticated customers use the dashboard ticket
system and prospective customers need an invitation. It does not publish an
invented sales phone number or email address.
