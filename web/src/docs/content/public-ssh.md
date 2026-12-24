# Public SSH access

Coresome supports conventional SSH, SCP and SFTP to a READY workload at `coresome.eu:2222`. Connections terminate inside your instance; public SSH is separate from administrative access to a physical host.

## Requirements

- An approved, verified account.
- At least one personal SSH public key saved in the dashboard.
- A READY instance created with SSH enabled.
- An OpenSSH client and the private key corresponding to the registered public key.

Browser Terminal and File Manager do not require a personal SSH key. Adding or revoking an SSH key does not create, stop or change billing for an instance.

## Generate a customer key

Create a dedicated Ed25519 key on your own computer:

~~~bash
ssh-keygen -t ed25519 -a 32 -f ~/.ssh/coresome_customer -C "coresome-customer"
chmod 600 ~/.ssh/coresome_customer
~~~

Open the dashboard's **SSH keys** page and paste the contents of `~/.ssh/coresome_customer.pub`. The private file remains on your computer. Never upload it to an instance or send it to support.

The dashboard may show a key fingerprint to help identify the key. You can calculate the same public-key fingerprint locally:

~~~bash
ssh-keygen -lf ~/.ssh/coresome_customer.pub
~~~

If a key is lost, revoke it and create a replacement. If a key is compromised, revoke it immediately; active SSH grants based on that key are closed.

## Connect and verify the host key

The dashboard generates a deployment-specific command in a form similar to this example:

~~~bash
ssh -p 2222 \
  -i ~/.ssh/coresome_customer \
  -o IdentitiesOnly=yes \
  -o StrictHostKeyChecking=ask \
  cs-0123456789abcdef0123@coresome.eu
~~~

The username in your dashboard identifies your deployment; it is not the host's administrative account. Use the exact command shown on the instance page.

On a first connection, OpenSSH asks whether to trust the host key. Compare the offered fingerprint with the fingerprints displayed on the instance page before answering. The stable public ingress host key fingerprint is:

~~~text
SHA256:Vbg88RcVOIZkrmitYPiandl5J81QOfz4J90aIQZdtUs
~~~

Each deployment also has its own workload host key, shown in the same place. Verify both when the dashboard presents them. If a value differs from what you previously verified, stop and contact support. Do not disable verification, use `StrictHostKeyChecking=no`, or blindly delete a conflicting `known_hosts` entry.

After the first connection, inspect the stored entry if needed:

~~~bash
ssh-keygen -F '[coresome.eu]:2222' -l
~~~

## Copy files with SCP and use SFTP

SCP uses the same deployment username, port and key:

~~~bash
scp -P 2222 -i ~/.ssh/coresome_customer \
  -o IdentitiesOnly=yes \
  ./dataset.npz cs-0123456789abcdef0123@coresome.eu:/workspace/

scp -P 2222 -i ~/.ssh/coresome_customer \
  -o IdentitiesOnly=yes \
  cs-0123456789abcdef0123@coresome.eu:/workspace/result.zip .
~~~

For an interactive or scripted SFTP session:

~~~bash
sftp -P 2222 -i ~/.ssh/coresome_customer \
  -o IdentitiesOnly=yes \
  cs-0123456789abcdef0123@coresome.eu
~~~

Write durable files under `/workspace`. The container root is read-only, and the workspace quota is enforced for transfers as well as files created by applications.

## What SSH supports

Supported channel types are ordinary interactive shells, command execution, PTY allocation and the SFTP subsystem. Interactive sessions are subject to the deployment state and the approved per-account connection limits.

The following are intentionally disabled:

- local TCP port forwarding and remote TCP forwarding;
- dynamic SOCKS proxies;
- SSH agent forwarding;
- X11 forwarding;
- stream-local and Unix-socket forwarding;
- generic SSH tunnels.

Use File Manager, direct streamed downloads or SCP for file movement. Use [Browser workspace](/docs/browser-workspace) for JupyterLab and supported applications. A browser Jupyter service is not a public port on the rig and must not be reached by constructing a raw port-forward request.

## Lifecycle behavior

- **Stop:** active sessions close and SSH access ends. Start later, wait for READY and reconnect.
- **Restart:** active sessions can be interrupted; reconnect after the instance returns to READY.
- **Terminate:** access ends permanently and the workspace is destroyed.
- **Revoked key or suspended account:** new authentication fails and active grants are revoked.
- **Host key rotation:** verify the new fingerprint from the dashboard before reconnecting. Never accept an unexplained change in a terminal prompt.

For connection failures, use [SSH troubleshooting](/docs/ssh-troubleshooting). For desktop examples, continue to [SSH tools on Linux, macOS and Windows](/docs/desktop-ssh-tools).
