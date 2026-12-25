# Authentication and Account Security

## Account states

A customer account is one of:

- `PENDING`: registered but not approved for infrastructure;
- `APPROVED`: email/operator identity verified and explicitly approved;
- `SUSPENDED`: access and sessions revoked;
- `REJECTED`: denied.

Registration requires a valid invitation and creates only a pending, unverified account. Neither an invitation nor email verification grants compute access.

## Invitations

Administrators issue a campaign invitation through the MFA-protected administration interface. The raw token is displayed once and the database stores only its hash.

An invitation records:

- token hash;
- optional email restriction;
- campaign, creator and creation time;
- invitation and credit expiry;
- single-use redemption account and timestamp.

Promotional campaign row locks and triggers enforce maximum invitations, maximum redemptions and cumulative face value. Campaigns start disabled and issue no token until activated.

## Passwords

- minimum 12 characters and maximum 128;
- at least three character classes;
- hashed with scrypt using a distinct 16-byte salt and 32-byte digest;
- constant-time verification;
- unknown accounts use a dummy verification to reduce timing difference;
- plaintext passwords never enter logs, reports, infrastructure requests or browser bundles.

Password reset revokes current sessions. Recovery responses are generic and do not reveal whether an account exists.

## Sessions

A successful HTTPS sign-in creates:

- a 256-bit session token, stored as a SHA-256 hash and sent in an HttpOnly, Secure, SameSite=Strict cookie;
- a CSRF value stored as a hash and bound to the session.

Authenticated mutations require:

1. the header to match the CSRF cookie;
2. the header hash to match the session-bound hash;
3. exact origin validation against the configured public origin.

Sessions have absolute and idle expiry, update last-seen no more frequently than once per minute and are revoked on logout, password reset, suspension or rejection.

## Login protection

Failed attempts are keyed by a hash of normalized email and rate-limited. Failed attempts and security events commit before a generic error is returned. Successful authentication clears the active failure record.

The application server also enforces bounded request bodies, request slots, timeouts and safe error responses. Rate limits are not represented as a contractual API quota.

## Email verification and recovery

Verification and reset tokens are at least 192 bits, purpose-bound, stored only as hashes, expiring and single-use.

- email verification has a bounded validity period;
- password reset has a shorter validity period;
- delivery uses the configured transactional email identity;
- delivery failure does not make a token reusable;
- support cannot read the raw token after issuance.

The contact, support, billing, no-reply and alert identities are separate from infrastructure and payment credentials.

## Personal SSH keys

- Only OpenSSH public-key formats are accepted.
- The decoded key is fingerprinted as SHA-256.
- Private-key material is rejected.
- A key belongs to one account.
- Removing a key revokes active public SSH grants based on it.
- A key referenced by an active deployment cannot be deleted without resolving that association.
- Generated workload session keys and customer private keys remain outside the commercial database, Git, logs and reports.

## Administrator MFA

Administrator access requires TOTP multi-factor authentication in addition to a normal signed-in session.

- Secret material is generated locally and is not sent to a third-party QR service.
- Enrollment requires proof of a valid code before activation.
- A used time step cannot be replayed.
- Recovery codes are random, stored only as hashes and consumed once.
- Recovery codes are displayed once for offline storage.
- An administrator session cannot read other administrators' secrets or codes.
- Final review suspended two dormant test administrators without MFA; the remaining approved administrator has MFA.

Browser administration uses the same `https://coresome.eu` origin and session as the customer application. The backend resolves the administrator from immutable user identity and stored role; client-supplied email or frontend visibility never grants access.

Login cookies are HttpOnly, SameSite=Strict and Secure on the public origin. A signed, scoped MFA-proof cookie records the login challenge and any later step-up. Ordinary administrator navigation reuses the session without another challenge. State-changing administrator requests require proof newer than `admin_sensitive_mfa_ttl_s` (default 10 minutes); a stale or missing proof returns `MFA_STEP_UP_REQUIRED` and the browser confirms once in the current session.

Failed login and step-up MFA attempts share a per-administrator rate limit. Invalid codes are audited, and repeated failures feed the external security-alert observation path. Successful step-up events are audited without recording codes. Administrator writes are separately rate-limited per account.

An administrator account without enrolled MFA cannot access the public
administration API. Initial enrollment, recovery after TOTP loss and break-glass
rotation use the protected private operations/CLI path. The public interface
fails closed until enrollment and login MFA are complete.

## Authorization

Every account, deployment, SSH key, workspace grant, metric, log, support thread, usage record, payment order and invoice is authorized against the authenticated account on the server.

Roles are enforced separately:

- customers access only their own resources;
- support/admin roles require explicit assignment;
- financial and sensitive administrative actions additionally require MFA;
- cross-account resources return not-found rather than confirming existence.

UI visibility is not an authorization control.

## Audit and privacy

Authentication, key, lifecycle, administrative and financial audit events record bounded metadata such as actor, object, operation, request identifier and UTC timestamp. They do not store passwords, session tokens, private keys, MFA secrets, customer file content or terminal streams.

Website access pages explain data use without exposing internal access procedures. Secrets and decrypted backups remain outside Git and public bundles.

## Verification

Automated tests cover password hashing, recovery disclosure, CSRF, cross-origin rejection, session expiry, SSH key ownership, administrator MFA/recovery, role separation, cross-account access, public-origin administration, fresh-MFA step-up and administrator-write rate limiting. Live validation covers unauthenticated denial, customer denial and direct access to the authenticated public administration interface.

See [SECURITY_ARCHITECTURE.md](SECURITY_ARCHITECTURE.md), [CUSTOMER_API.md](CUSTOMER_API.md) and [PRODUCTION_ACCEPTANCE.md](PRODUCTION_ACCEPTANCE.md).
