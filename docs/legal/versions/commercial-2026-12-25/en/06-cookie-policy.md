---
document_id: COR-COOK
package_version: commercial-2026-12-25
version: commercial-2026-12-25
language: en
status: ACTIVE
publication_date: 2026-12-25
effective_date: 2026-12-25
public_route: /legal/en/cookie-browser-storage-policy
---

# Coresome Cookie and Browser Storage Policy

## 1. Inspection basis and current scope

This Policy describes the cookies and browser storage technologies actually
used by the Coresome website and authenticated dashboard as verified on
25 December 2026 against the deployed site headers and application source.
The deployed public page serves a restrictive same-origin content-security
policy and the application contains no identified third-party analytics,
advertising, attribution, social-media widget or session-replay integration.

Cookies are small values sent by a site to a browser. Browser storage includes
`localStorage` and `sessionStorage`, which remain on the device and are not
automatically sent with every HTTP request. The rules below cover both.

## 2. Strictly necessary security and session technology

| Name | Type | Purpose | Lifetime / control |
| --- | --- | --- | --- |
| `coresome_session` | First-party cookie | Maintains an authenticated dashboard session; stored server-side as a token hash | HttpOnly, Secure on HTTPS, SameSite=Strict; configured up to 28,800 seconds with an idle timeout of 7,200 seconds |
| `coresome_csrf` | First-party cookie | Paired with an authenticated request header to defend state-changing requests against CSRF | Not HttpOnly because the browser must send the matching header; Secure on HTTPS, SameSite=Strict; session lifetime |
| `coresome_ws_<scope>` | First-party, deployment-and-tool-scoped cookie | Authenticates a short-lived browser workspace connection to one Instance and one approved tool | HttpOnly, Secure, SameSite=Strict; bounded deployment-scoped lifetime and revoked on logout, Stop, Restart, Terminate, suspension, expiry or service failure |
| `coresome_csrf_<scope>` | First-party, deployment-and-tool-scoped cookie | CSRF pairing for a browser-workspace session | Secure, SameSite=Strict; matching session lifetime |
| Jupyter/application session cookies | First-party cookies on the separately isolated application origin | Maintain the required authenticated Jupyter or approved application session | Set only in the deployment-scoped tool flow; not used by Coresome for advertising or cross-site analytics |

These technologies are required to provide an explicitly requested authenticated
service, keep sessions scoped, enforce CSRF protection, protect the gateway and
prevent cross-account or cross-origin access. Disabling them can prevent login
or workspace use.

## 3. Preference storage

| Key | Storage | Purpose | Lifetime / control |
| --- | --- | --- | --- |
| `coresome-theme-preference` | `localStorage` | Remember light/dark preference | Until the customer or browser removes it |
| `coresome-theme` | `localStorage` | Compatibility key for the resolved theme | Until removed |
| `coresome-sidebar-collapsed` | `localStorage` | Remember sidebar layout in the dashboard | Until removed |

Theme and layout storage contains a simple preference and is not linked to an
advertising profile. The deployed site does not use a consent banner because it
does not set identified non-essential analytics, advertising or cross-site
tracking technology. Before adding any such service, Coresome must update this
Policy, deploy an appropriate consent control and block non-essential storage
until consent is valid.

## 4. Workspace upload-resume storage

The File Manager may store a local resume record under
`coresome-app-upload-ids-v1`. The record maps a file's name, size,
last-modified value and media type to a randomly generated upload identifier
so that a bounded large-file transfer can resume and avoid duplicate chunks.
It is used only in the authenticated workspace origin and is removed after a
completed or reset upload. A customer that does not wish to retain such local
metadata can clear site storage after finishing transfers.

## 5. Analytics, marketing and third-party categories

At the inspection date:

- **Analytics cookies:** none identified.
- **Marketing or advertising cookies:** none identified.
- **Social-media or cross-site tracking pixels:** none identified.
- **Session-replay or heat-map tools:** none identified.
- **Third-party fonts or scripts:** none loaded by the public site; the observed
  content-security policy permits `default-src 'self'` and same-origin scripts,
  styles, images, fonts and connections.

Server and reverse-proxy logs may contain ordinary request metadata for
security and reliability, as described in the Privacy Policy. They are not
first-party browser cookies or advertising profiles.

## 6. Managing storage

The customer can delete cookies and site data in browser settings. Clearing
all storage signs the customer out and removes local preferences and upload
resume identifiers. Clearing only a deployment-scoped cookie affects that
tool session and does not cancel the Instance or its billing; use Stop or
Terminate in the dashboard when those lifecycle actions are intended.

Blocking first-party storage may make sign-in, CSRF protection, File Manager
resume, theme selection or browser-workspace tools unavailable. Coresome does
not bypass browser privacy controls to restore deleted storage.

## 7. Changes

If Coresome introduces a new cookie, local-storage use, analytics, advertising
or third-party service, it will classify the technology and update this Policy,
the Privacy Policy and the consent implementation before activation. A new
document version records the inspection date and material change.
