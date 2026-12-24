# SSH troubleshooting

Most SSH failures come from the deployment state, the selected key, an old command or a host-key mismatch. Check the instance page first, then work through the symptoms below.

## Connection refused or timed out

**Symptoms:** `Connection refused`, a connection timeout, or the connection closes immediately after opening.

**Likely causes:** the instance is not READY; Stop, Restart or Terminate is in progress; the network path is temporarily unavailable; or the command uses an old port or username after the deployment was recreated.

**Safe diagnostics:**

1. Refresh the instance page and confirm the state is **READY**.
2. Copy the complete SSH command from the current page and compare the username, `coresome.eu` host and port `2222`.
3. Try the browser Web Terminal to distinguish an account/session problem from a conventional SSH problem.
4. Confirm that personal SSH was enabled when the instance was created.

**Resolution:** wait for READY and retry with the current command. Do not keep submitting Start or Terminate while a state change is pending. If Web Terminal works but SSH still refuses, contact support with the error text and timestamp.

## Permission denied (publickey)

**Symptoms:** `Permission denied (publickey)` after the host key is known.

**Likely causes:** the wrong private key is used, the public half was not added to Coresome, the key was revoked, the username is stale or the instance does not have SSH enabled.

**Safe diagnostics:**

~~~bash
ssh -v -p 2222 \
  -i ~/.ssh/coresome_customer \
  -o IdentitiesOnly=yes \
  cs-0123456789abcdef0123@coresome.eu
~~~

Check that the public-key fingerprint shown on the dashboard matches:

~~~bash
ssh-keygen -y -f ~/.ssh/coresome_customer | ssh-keygen -lf -
~~~

**Resolution:** add the correct `.pub` file, wait for the dashboard to acknowledge the key, and reconnect. If a key was compromised, revoke it immediately and create a replacement. Do not send the private key to support.

## Private key permissions

**Symptoms:** OpenSSH refuses the key with “permissions are too open.”

**Resolution:** set restrictive local permissions:

~~~bash
chmod 700 ~/.ssh
chmod 600 ~/.ssh/coresome_customer
chmod 644 ~/.ssh/coresome_customer.pub ~/.ssh/config
~~~

On Windows, inspect the file's security properties and restrict access to your user account. Do not copy the key into `/workspace`, a notebook or a chat message to make a test pass.

## Host key changed

**Symptoms:** `REMOTE HOST IDENTIFICATION HAS CHANGED` or `Host key verification failed`.

Treat this as a security event until you can explain it. A deployment can legitimately receive a new workload host key only when it is recreated or the platform performs a controlled rotation; the dashboard must show the corresponding new fingerprint. A network or browser error is not evidence that an unexplained change is safe.

1. Stop the connection.
2. Compare the `SHA256:` value offered by OpenSSH with the value displayed on the instance page and the stable ingress fingerprint in [Public SSH access](/docs/public-ssh).
3. If the values differ without an explained lifecycle event, contact `support@coresome.eu` and include the host key fingerprint, not your private key.
4. If support confirms a legitimate replacement, update only the exact `[coresome.eu]:2222` entry after verifying the new displayed value.

Never use `StrictHostKeyChecking=no` as a permanent workaround.

## SCP, SFTP or VS Code fails

SCP and SFTP use the same host, port, user and key. Confirm that you used uppercase `-P` for SCP and escaped or quoted the exact username and path. For VS Code, connect to `/workspace` and check that your Remote SSH host entry matches the current deployment.

Port forwarding, reverse tunnels, agent forwarding and X11 are disabled. VS Code extensions that require a forwarded port will fail by design. Use Web Terminal, File Manager, SCP/SFTP or the approved browser JupyterLab/application route instead.

## Permission denied on workspace files

Only `/workspace` is customer-writable. Writing to `/usr`, `/opt`, `/root` or `/etc` fails by design. Check `pwd`, the ownership of the target directory and the quota shown in File Manager. Do not use privilege escalation; the base image is intentionally read-only.

## When to contact support

Contact `support@coresome.eu` if READY is confirmed, the key is registered and matches, the current command is used and authentication still fails. Include the instance ID, UTC timestamp, exact error, whether Web Terminal works and whether a key was recently added or revoked. Never include a private key, session cookie, password or payment authentication code.
