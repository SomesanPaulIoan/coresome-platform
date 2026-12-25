# Account access and security

Coresome separates public browsing from compute access. A valid invitation is the account approval decision; registration activates the new account, and email verification is required before compute can be launched.

## Invitation and registration

An invitation may be bound to a specific email address, have an expiration date and carry a defined promotional grant. Open the invitation link directly and register with the invited address. General public registration remains closed, so the registration form is not a route for requesting anonymous compute capacity.

Invitation codes are high-entropy secrets. Do not repost them in public channels. Coresome stores a hash of the invitation token and records redemption once. A redeemed invitation cannot be reused by another account.

Invitation redemption, automatic account activation and any associated promotional-credit grant happen in one database transaction. A code that is invalid, expired, revoked, bound to a different email address or already redeemed cannot authorize registration. Historical pending accounts are never approved automatically.

After registration, follow the verification email and sign in. Email verification is the final account gate for launching compute; no additional administrator approval is needed for a validly invited account. If an older account remains pending, contact Coresome with the registered address and do not create duplicate accounts.

## Passwords and sessions

Use a unique password of 12–128 characters containing at least three of: lowercase letters, uppercase letters, numbers and symbols. Registration requires the password to be entered twice, and the server verifies that both entries match. Password fields include an independent show/hide control that is compatible with password managers and keyboard navigation. Coresome never stores or logs the confirmation entry and never asks you to disclose your password to support. Password-reset links expire and can be used once; request a new link if the old one has expired.

Signed-in accounts use an HttpOnly, SameSite session cookie. Mutating requests also require a matching CSRF token held by the browser. If you sign out on a shared computer, close the browser afterward. Review active sessions under **Security** and revoke anything you do not recognize.

Administrator accounts use time-based one-time password (TOTP) MFA in addition to normal sign-in. Recovery codes are shown only during enrollment and should be stored offline in a secure password manager or printed safe. Customer support cannot read a TOTP secret or recovery code.

## Personal SSH keys

Customer SSH uses public-key authentication. Generate an Ed25519 key locally:

~~~bash
ssh-keygen -t ed25519 -a 32 -f ~/.ssh/coresome_customer -C "coresome-customer"
chmod 600 ~/.ssh/coresome_customer
~~~

Add only the **public** file, `~/.ssh/coresome_customer.pub`, to the dashboard. Never upload, email or paste the private file. Keep one key for Coresome use rather than sharing a personal master key across services.

Adding a key does not create a GPU reservation. A key becomes usable for future connections to READY deployments and can be revoked without changing your browser session. Revoking a key closes active SSH grants associated with it.

## Verify host keys

The public SSH service at `coresome.eu:2222` has a stable service host key. Each deployment also has a unique workload host key shown on its instance page. Verify the fingerprint before accepting a new key:

~~~bash
ssh-keygen -lf ~/.ssh/known_hosts -F "[coresome.eu]:2222"
~~~

If a displayed fingerprint differs from a previously verified value, stop and contact support. Do not bypass verification with `StrictHostKeyChecking=no`, do not disable known-host checking, and do not blindly delete a conflicting entry. The full verification procedure appears in [Public SSH access](/docs/public-ssh).

## Safe operating habits

- Lock or sign out of unattended sessions and use full-disk encryption on your own computer.
- Treat model tokens, dataset credentials and Hugging Face tokens as workload secrets; store them only where your task needs them and remove them when finished.
- Do not place credentials in notebooks committed to source control, shell history or public model repositories.
- Remember that anyone who can authenticate as you can spend your available credit and reach your instances.
- Report suspected unauthorized access immediately through [Responsible vulnerability disclosure](/docs/responsible-disclosure) or the support page without including secrets in the first message.

Coresome can revoke sessions, keys and deployment access during an incident. A revoked access method must be recreated or reauthorized; suspending an account also stops infrastructure access.
