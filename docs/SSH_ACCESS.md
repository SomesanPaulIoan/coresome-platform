# Customer SSH Access

Validated in the 2026-12-18 Phase 2B.2 acceptance run: each new deployment
received a unique ED25519 host key, its dashboard fingerprint matched an
independent `ssh-keyscan`, and the identity stayed unchanged across
Stop/Start and Restart while interactive SSH, non-interactive commands, SCP
and SFTP all succeeded.

## Identity per deployment

The host agent generates an ED25519 SSH host key inside the deployment's
private runtime directory on first provisioning. The key is reused for every
Stop, Start and Restart of that deployment and is never shared with another
allocation.

The agent computes the OpenSSH SHA-256 fingerprint from the public host key and
returns it through the authenticated control-plane response. The commercial
service exposes that value only to the owning customer. The dashboard is the
authoritative place to verify it.

On permanent termination, the agent removes the container, unmounts and closes
the encrypted workspace, overwrites and unlinks the deployment host private
key with `shred -u -z`, and removes only that deployment directory. The
underlying LUKS workspace key is also destroyed.

## Connection commands

The public Coresome website does not expose conventional SSH/SCP/SFTP. An
approved Internet customer uses Web Terminal and File Manager without
Tailscale. The commands below remain on the private infrastructure path for
rollback and future public-SSH qualification:

The dashboard renders commands with the current port and Tailscale endpoint:

```bash
ssh -p PORT -i ~/.ssh/KEY root@HOST
scp -P PORT -i ~/.ssh/KEY ./file.bin root@HOST:/workspace/
sftp -P PORT -i ~/.ssh/KEY root@HOST
```

SCP and SFTP remain enabled. TCP, stream-local, agent, X11 and tunnel
forwarding are disabled. SSH forwarding does not expose Jupyter or
model-serving ports. Approved private customers reach the JupyterLab template
only through the separate authenticated Coresome gateway; vLLM remains
shell/local-only.

## Known-host verification

1. Connect normally with host-key checking enabled.
2. OpenSSH displays the host's `SHA256:...` fingerprint before first trust.
3. Compare it exactly with **SSH connection → Host key fingerprint**.
4. Accept only when both values match.

Do not use `StrictHostKeyChecking=no` and do not blindly remove a warning.

A reused Tailscale IP and port can legitimately belong to a new deployment
after the old deployment is terminated. That deployment has a new host key,
so a known-hosts collision is expected. Verify the new fingerprint through the
dashboard, confirm the old deployment is terminated, then remove only the
obsolete `[HOST]:PORT` entry before connecting. Never change known hosts
first.

## Hardened server profile

SSH runtime profile v3 keeps:

- public-key-only authentication for `root`;
- read-only root and host-owned runtime files;
- no `CAP_AUDIT_WRITE`;
- the checksum-pinned OpenSSH audit compatibility shim;
- forced session wrapper that removes `LD_PRELOAD`;
- `DisableForwarding=yes` and explicit forwarding denials;
- authenticated PTY marker validation before `READY`.

The Linux audit shim intentionally makes OpenSSH treat kernel audit support
as unavailable so it can open a session without `CAP_AUDIT_WRITE`. It skips
host-global audit login records inside the container. Application and
lifecycle actions remain in Coresome's audit trail.

This workaround preserves the capability boundary but still requires
independent security review before public multi-tenant launch.
It does not add `CAP_AUDIT_WRITE`, weaken seccomp/AppArmor, or alter host
audit state.

## Host certificates

The recommended future design is:

1. a Coresome-held Ed25519 SSH CA whose private key never leaves the control
   plane's protected signing boundary;
2. each deployment host public key signed as a short-lived host certificate
   with the deployment ID as a principal;
3. `HostCertificate` pinned by the client's managed configuration for the
   Tailscale endpoint;
4. a published CA trust anchor and rotation overlap;
5. revocation/expiry that never depends on an IP or port.

This is not enabled yet. Customers must continue to verify the displayed
SHA-256 fingerprint manually.
