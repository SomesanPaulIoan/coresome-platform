# Customer SSH Access

Validated in the 2026-12-19 Phase 3D acceptance runs: each new deployment
received a unique ED25519 workload host key, while the public ingress presents
a stable separate host key and routes only to the owning account's READY
instance. Interactive SSH, SCP, SFTP, public-key revocation, two-account
isolation and Stop/Start/Restart lifecycle behavior passed through the direct
public Internet endpoint.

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

Conventional public SSH is available at `31.97.46.227:2222` without Tailscale
or a VPN. Register only your public key in **Account → SSH Keys**, then copy
the exact command from the READY instance page. It has the form:

```bash
ssh -p 2222 -i ~/.ssh/coresome_customer cs-0123456789abcdef0123@31.97.46.227
scp -P 2222 -i ~/.ssh/coresome_customer ./file.bin cs-0123456789abcdef0123@31.97.46.227:/workspace/
sftp -P 2222 -i ~/.ssh/coresome_customer cs-0123456789abcdef0123@31.97.46.227
```

The actual `cs-...` route is unique to the deployment and is selected
server-side from the deployment record. The port and route are consistent
across authorized Stop/Start and Restart operations; they are never reused
for another deployment.

SCP and SFTP remain enabled. TCP, stream-local, agent, X11 and tunnel
forwarding are disabled. SSH forwarding does not expose Jupyter or
model-serving ports. Approved private customers reach the JupyterLab template
only through the separate authenticated Coresome gateway; vLLM remains
shell/local-only.

## Known-host verification

The public ingress presents this stable Ed25519 host key:

```text
SHA256:Vbg88RcVOIZkrmitYPiandl5J81QOfz4J90aIQZdtUs
```

1. Connect normally with host-key checking enabled.
2. OpenSSH displays the `SHA256:...` fingerprint before first trust.
3. Compare it exactly with **SSH connect → Coresome ingress host key** on the instance page.
4. Accept only when both values match.

Do not use `StrictHostKeyChecking=no` and do not blindly remove a warning.

The ingress separately verifies the deployment's workload host key before it
opens a backend session. The workload key is shown under the ingress key on
the instance page and remains unchanged across Stop/Start and Restart. It is
destroyed on permanent termination. A terminated route cannot be reassigned to
another workload, so a stale endpoint never becomes authorization for a new
customer.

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
independent security review before an unrestricted hostile multi-tenant claim.
It does not add `CAP_AUDIT_WRITE`, weaken seccomp/AppArmor, or alter host
audit state.

## Host certificates

The recommended future host-certificate design is:

1. a Coresome-held Ed25519 SSH CA whose private key never leaves the control
   plane's protected signing boundary;
2. each deployment host public key signed as a short-lived host certificate
   with the deployment ID as a principal;
3. `HostCertificate` pinned by the client's managed configuration for the
   public ingress;
4. a published CA trust anchor and rotation overlap;
5. revocation/expiry that never depends on an IP or port.

This is not enabled yet. Customers must continue to verify the displayed
SHA-256 fingerprint manually.
