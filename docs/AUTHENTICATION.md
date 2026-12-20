# Authentication and Account Security

## Account states

Every customer account is in one of:

- `PENDING`: registered but not approved for infrastructure;
- `APPROVED`: explicit operator approval and verified operator/email identity;
- `SUSPENDED`: access blocked and sessions revoked;
- `REJECTED`: denied account.

New registration never grants deployment. It requires a one-time invitation,
creates a pending account, and waits for administrator approval.

## Invitations

Administrators generate an invitation through the protected admin UI or the
operator CLI. The raw code is shown once. The database stores only SHA-256:

- invitation hash;
- optional email restriction;
- creator;
- creation and expiry;
- consuming account and timestamp.

Invitations expire between one hour and seven days and are single-use.

## Passwords

- minimum length: 12 characters;
- maximum accepted length: 128;
- at least three of lowercase, uppercase, digit, symbol;
- hashed with scrypt (`N=32768`, `r=8`, `p=1`, 16-byte salt, 32-byte digest);
- constant-time verification;
- unknown accounts use a dummy scrypt verification to reduce timing
  differences;
- plaintext passwords are never stored, logged, or sent to infrastructure.

## Sessions

Login creates two random values:

- 256-bit session token, stored only as SHA-256 and sent as an HttpOnly,
  SameSite=Strict cookie;
- 192-bit CSRF token, stored as SHA-256 and sent as a readable SameSite=Strict
  cookie.

The VPS Tailscale node is userspace and the private browser transport is
WireGuard-encrypted Tailscale TCP. The Phase 2B deployment therefore leaves the
`Secure` attribute off for the configured HTTP-on-Tailscale origin. A future
HTTPS domain turns `cookie_secure` on in configuration with no code change.

Sessions have:

- absolute expiry (default 8 hours);
- idle expiry (default 2 hours);
- last-seen update at most once per minute;
- revocation on logout, password reset, suspension, or rejection.

Authenticated mutations require both:

1. the CSRF header to match the CSRF cookie;
2. the header hash to match the CSRF hash bound to the session.

Writes also reject an explicitly different `Origin`.

## Login rate limiting

Failed attempts are keyed by a hash of normalized email, not exposed in audit
records. Defaults:

- five attempts;
- 15-minute window;
- 15-minute lockout.

Failed-attempt records and failure audit events commit before the login error
is returned. Successful authentication clears the rate record.

## Email verification and password reset

Tokens are at least 192 bits, stored only as SHA-256, purpose-bound, expiring,
and single-use:

- verification: 24 hours;
- password reset: one hour.

No email provider is configured in the current approved-account release. The operator
CLI can issue a verification/reset token through a secure support channel, and
administrator approval completes operator identity verification.

Forgot-password responses do not reveal whether an email exists. Password reset
revokes every current session for the account.

## SSH keys

- only OpenSSH public keys with allowlisted prefixes are accepted;
- the base64 key blob is decoded and fingerprinted as SHA-256;
- private keys are never accepted by any endpoint;
- keys are owned by one account and unique per account;
- a key used by a non-terminal deployment cannot be deleted.

Generated workload keys and customer private keys never enter the commercial
database, VPS configuration, Git, or logs.

## Administrator MFA and recovery

Administrator TOTP is implemented with RFC 6238 SHA-1, six digits and a
30-second period. The secret is 160-bit random data; ±1 time step is accepted
for clock skew, and a successfully used time step cannot be replayed. Recovery
codes are 128-bit random values stored only as SHA-256 hashes and are single
use.

Enrollment is deliberately two-phase. Beginning setup does not disable the
existing owner login until the operator enters a valid authenticator code:

```bash
# Run as the isolated service user over a private administrative terminal.
sudo -u coresome-commercial env \
  PYTHONPATH=/opt/coresome-commercial/current \
  python3 -m commercial.cli \
  --config /etc/coresome-commercial/config.json \
  mfa-begin --email owner@example.com
```

Add the displayed secret/provisioning URI to the owner's authenticator, then
confirm within the 15-minute enrollment window:

```bash
sudo -u coresome-commercial env \
  PYTHONPATH=/opt/coresome-commercial/current \
  python3 -m commercial.cli \
  --config /etc/coresome-commercial/config.json \
  mfa-confirm --email owner@example.com --code 123456
```

Confirmation enables MFA, revokes existing sessions and prints the recovery
codes once. Store them offline in separate protected locations; never place
them in Git, logs, support tickets or screenshots. A new temporary enrollment
does not replace a currently active MFA secret until confirmation succeeds.

If the authenticator is unavailable, the owner can sign in with one unused
recovery code. If both the authenticator and recovery codes are unavailable,
an operator with VPS root access must perform the audited break-glass reset,
then immediately begin enrollment again:

```bash
sudo -u coresome-commercial env \
  PYTHONPATH=/opt/coresome-commercial/current \
  python3 -m commercial.cli \
  --config /etc/coresome-commercial/config.json \
  mfa-reset --email owner@example.com \
  --reason "owner lost authenticator and recovery codes"
```

The reset clears MFA state and revokes all sessions for that administrator.
The action is appended to the commercial audit log. Existing administrator
access remains usable after this deployment until the owner enrolls MFA;
public launch requires enrollment to be complete.

## Authorization

Roles are `customer` and `admin`.

- deployment requires `APPROVED` plus verified email, or an administrator;
- every customer resource query includes the authenticated account;
- infrastructure actions first resolve the owned deployment;
- unknown and unowned IDs both return `404`;
- admin endpoints require the `admin` role;
- the last approved administrator cannot be suspended/rejected;
- account suspension/rejection revokes active sessions immediately.

## Audit

Authentication, login failure, logout, reset, verification, SSH-key changes,
deployment actions, admin status changes, pricing, template toggles, credit
adjustments, and infrastructure-interrupting actions append commercial audit
events.

Audit events contain hashed client IPs, bounded user agents, action, outcome,
target, and non-secret detail. Passwords, session tokens, CSRF tokens,
invitation/reset values, SSH private keys, and control-plane bearer values are
never recorded.
