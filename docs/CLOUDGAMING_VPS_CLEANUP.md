# CloudGaming VPS Cleanup

Date: 2026-12-18 UTC

## Reason

The retired CloudGaming mail monitor was still running on the Hostinger VPS
and sending SMTP notifications when the old backend failed. The owner requested
removal of all CloudGaming runtime components from the VPS while preserving
`zecelaexamene.ro` and the Coresome production services.

## Safety and backup

Before deletion, the legacy configuration, code, state, credentials, GPG
material, qualification workspace, firewall scripts, unit files, and original
Caddyfile were streamed off the VPS and encrypted on Rig 2 with the existing
Coresome backup key.

Encrypted archive:

```text
/var/backups/cloudgaming-cleanup/cloudgaming-vps-20261218T080702Z.tar.gz.gpg
```

- mode: `0600 root:root`;
- SHA-256:
  `2cd7c3e63bdeb2fbc3963439c25b74b2ce24245684517cc1b6e4e9e841474007`;
- decryption and archive listing succeeded before deletion;
- no decrypted archive was written to persistent storage;
- no backup key or credential was copied into Git or documentation.

## Mail source

`cloudgaming-external-health-monitor.timer` ran repeatedly and invoked
`/opt/cloudgaming-external/external-health-monitor.py`. Its configuration used
SMTP credentials and `PCG_ALERT_NOTIFICATION_TO`.

Actions:

- stopped and disabled the timer and service;
- removed both unit files;
- removed `/opt/cloudgaming-external`;
- removed `/etc/cloudgaming-external-monitor`,
  `/etc/cloudgaming-external-monitor.env`, and
  `/var/lib/cloudgaming-external-monitor`;
- removed the private monitor state directory.

## Retired runtime

Stopped and removed:

- `cloudgaming-turn.service`;
- `cloudgaming-public-stun-allowlist.service`;
- `cloudgaming-domain-caddy-relay.service`;
- transient CloudGaming Caddy relay units;
- transient `pcg` private/Windows-catalog STUN units;
- CloudGaming and `pcg` containers;
- the pinned coturn image;
- old CloudGaming tail/frontend/qualification process groups, including stale
  sessions that had remained running for more than eleven days.

Removed firewall state:

- `inet cloudgaming_turn_guard`;
- `inet pcg_gta_pilot_stun`;
- exact `cloudgaming-turn-firewall` and STUN allowlist scripts.

No global nftables/iptables reset and no global Docker prune was used.

## Caddy

The production Caddy file was backed up before modification.

Removed only:

- the `cloudgaming.ro` site block;
- the `www.cloudgaming.ro` redirect block;
- the `31.97.46.227` legacy site block used by CloudGaming WebRTC and relay
  endpoints;
- the old `/api/windows-ipv4/prove` relay route.

The `zecelaexamene.ro, www.zecelaexamene.ro` block remained unchanged. The new
configuration was validated inside the existing Caddy container, written in
place, and loaded with `caddy reload`; the Caddy container was not restarted.

CloudGaming/`pcg` certificate cache directories were removed. Only
`zecelaexamene.ro` and `www.zecelaexamene.ro` certificate caches remain.

## CloudGaming files removed

- `/etc/cloudgaming*` runtime/config/backup/provider directories;
- `/opt/cloudgaming-external`;
- `/opt/cloudgaming-payments` and its dated code backup;
- `/opt/cloudgaming-sms`;
- `/opt/cloudgaming-tailscale/control-relay.py`;
- `/var/lib/cloudgaming-backup`;
- `/var/lib/pcg-payments` and `/var/lib/pcg-sms`;
- `/root/cloudgaming-*` and `/root/pcg-*`;
- `/var/tmp/pcg-*` and `/tmp/pcg-*`;
- static legacy users/groups `pcg-payments` and `pcg-sms`;
- removed systemd unit files and timer stamp;
- Caddy `/tmp` legacy provider/config files.

## Deliberately preserved

`cloudgaming-hostinger-tailscaled.service` and its binaries/state paths were
not removed. Despite the historical name, this userspace Tailscale node is the
active private uplink used by:

- the Coresome controller agent ingress on Tailscale port 9443;
- the Coresome private commercial web application on Tailscale port 8443.

Removing or renaming it requires a separate reviewed Tailscale cutover and is
not part of this cleanup.

## Final verification

- no CloudGaming/`pcg` service or timer other than the preserved Tailscale
  uplink;
- no CloudGaming/`pcg` processes;
- no retired STUN/TURN/relay listeners;
- no CloudGaming containers or coturn image;
- no active Caddy config reference to CloudGaming/`pcg`;
- no retired nftables tables;
- public `cloudgaming.ro` and `www.cloudgaming.ro` no longer reach a VPS
  backend;
- Coresome control plane, commercial service, and Tailscale remain active;
- `zecelaexamene.ro` remains HTTP 200;
- `zle-prod-app-1`, `zle-prod-caddy-1`, and `zle-prod-postgres-1` retained
  their existing two-month uptime.

## External DNS note

`cloudgaming.ro` and `www.cloudgaming.ro` are still proxied through Cloudflare,
which points origin requests at this VPS. After backend removal, Cloudflare
returned origin error `525`.

Cloudflare can generate its own origin-health notifications outside the VPS.
Those DNS records, proxy routes, and Cloudflare health notifications must be
removed or disabled in the owner's Cloudflare account. The VPS cleanup cannot
modify or guarantee the behavior of Cloudflare's external notification system.
