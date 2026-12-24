# Responsible vulnerability disclosure

If you believe you have found a security problem in Coresome, report it privately to `support@coresome.eu` with enough detail for us to reproduce the issue safely. Please do not publish exploit details, access another account, disrupt another customer workload or include secrets in the first message.

## What to include

- A short description of the affected feature and the potential impact.
- The date and time, including timezone, when you observed the behavior.
- The URL or API path, without session cookies, private keys or access tokens.
- The minimum reproduction steps and the result you expected.
- Whether you accessed or modified data, and whether another person could be affected.
- A safe contact method for follow-up.

If the issue could expose payment details, a private SSH key, a session token, customer files or an administrative control, say so at the top of the message and stop the test. Do not paste the secret itself; a redacted prefix or description is enough.

## Safe research boundaries

Good-faith research should:

- use only accounts and data you are authorized to access;
- avoid tests that degrade availability, consume another customer's resources or generate unauthorized charges;
- avoid social engineering, credential theft, spam, malware and destructive persistence;
- avoid testing a third-party provider directly; report a Coresome integration issue to Coresome;
- stop as soon as you confirm a potentially harmful exposure.

Public documentation, the public catalog and your own approved workspace are appropriate places to begin. You do not need to probe unrelated websites, physical host management interfaces, another customer's deployment or infrastructure that is not part of your authorized account.

## What happens next

Coresome reviews reports in good faith, triages the technical impact and may request a safer reproduction or a redacted log. We may coordinate a fix before public disclosure when doing so protects customers. This page describes a responsible reporting process; it does not create a promise about response time, public acknowledgement or legal safe-harbor terms. Keep any personal data and confidential business information out of initial reports.

For non-security account, billing or usage problems, use the appropriate mailbox and process in [Contacting support](/docs/support).
