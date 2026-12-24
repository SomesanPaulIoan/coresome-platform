# SSH tools on Linux, macOS and Windows

You can use OpenSSH, SCP, SFTP and VS Code Remote SSH with a READY Coresome instance. Use the exact host, port, username and fingerprints shown on the instance page; the values below illustrate the required syntax.

## OpenSSH configuration

Add a host entry to `~/.ssh/config` on Linux or macOS, or to `%USERPROFILE%\.ssh\config` on Windows. Replace the illustrative username and key path with the values from your dashboard.

~~~sshconfig
Host coresome-work
  HostName coresome.eu
  Port 2222
  User cs-0123456789abcdef0123
  IdentityFile ~/.ssh/coresome_customer
  IdentitiesOnly yes
  StrictHostKeyChecking ask
  ServerAliveInterval 30
  ServerAliveCountMax 3
~~~

Then connect with:

~~~bash
ssh coresome-work
~~~

Keep one host entry per deployment until you are familiar with per-deployment host keys. Reusing a generic host alias for many deployments can make host-key verification ambiguous.

## Linux and macOS

Linux and macOS normally include OpenSSH. Check the client version:

~~~bash
ssh -V
~~~

Copy files with SCP:

~~~bash
scp -P 2222 -i ~/.ssh/coresome_customer \
  ./train.py coresome-work:/workspace/train.py

scp -P 2222 -i ~/.ssh/coresome_customer \
  coresome-work:/workspace/checkpoints/final.pt ./final.pt
~~~

Open an SFTP prompt for browsing and transfers:

~~~bash
sftp coresome-work
~~~

On macOS, protect the private key with file permissions and avoid storing it in Downloads or a shared folder:

~~~bash
chmod 600 ~/.ssh/coresome_customer
~~~

## Windows

Use Windows Terminal or PowerShell with the built-in OpenSSH client. Check availability with `ssh -V`. If OpenSSH is not installed and you cannot add it through Windows Optional Features, use a current version of Git for Windows or another maintained OpenSSH client.

In PowerShell, the key path is normally under the user profile:

~~~powershell
ssh-keygen -t ed25519 -a 32 -f "$HOME\.ssh\coresome_customer" -C "coresome-customer"
Get-Content "$HOME\.ssh\coresome_customer.pub"
~~~

Paste only the printed public key into the Coresome dashboard. Connect using the generated command:

~~~powershell
ssh -p 2222 -i "$HOME\.ssh\coresome_customer" `
  -o IdentitiesOnly=yes `
  cs-0123456789abcdef0123@coresome.eu
~~~

SCP and SFTP work from PowerShell with the same values. Keep the private key readable only by your Windows account and avoid syncing it through an untrusted cloud folder.

## VS Code Remote SSH

Install the Microsoft **Remote - SSH** extension and choose **Remote-SSH: Connect to Host**. You can point it at the host alias from `~/.ssh/config`. The remote folder should be `/workspace`.

The Coresome session permits the shell transport needed by Remote SSH, while SCP and SFTP remain separately supported file-transfer channels. TCP forwarding, SOCKS proxies, agent forwarding and X11 forwarding are disabled. Extensions or workflows that require a tunneled port will not work. Port-forwarded previews are not a supported route to JupyterLab or model servers. Use the Coresome browser workspace for those services and test API endpoints inside the instance from Web Terminal or SSH.

Do not accept a changed host key to make Remote SSH connect. Clear a stale entry only after verifying that the deployment was legitimately recreated, and use exact host-key replacement guidance from [SSH troubleshooting](/docs/ssh-troubleshooting).

## Common permission problems

If OpenSSH says the private key is too open, fix the permissions rather than copying it elsewhere:

~~~bash
chmod 700 ~/.ssh
chmod 600 ~/.ssh/coresome_customer
chmod 644 ~/.ssh/coresome_customer.pub ~/.ssh/config
~~~

If more than one key is offered, `IdentitiesOnly yes` restricts the client to the configured Coresome key. Confirm that the public-key fingerprint in the dashboard matches the private key you are using:

~~~bash
ssh-keygen -y -f ~/.ssh/coresome_customer | ssh-keygen -lf -
~~~

If authentication still fails, check that the account is approved, the key is not revoked, the deployment is READY and the username matches the instance page. Continue with [SSH troubleshooting](/docs/ssh-troubleshooting).

## Unsupported client features

Coresome does not support SSH port maps, reverse proxies, VNC, X11 desktop forwarding, SSH agent forwarding or arbitrary listeners. A client feature that depends on one of those channels fails by design. Use the documented browser tools or run a service inside the instance and interact with it from the shell.
